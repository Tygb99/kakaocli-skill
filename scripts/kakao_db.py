#!/usr/bin/env python3
"""카톡 DB 읽기 — 처음 설정부터 방 목록·검색·읽기까지 이 파일 하나로 한다. DB는 읽기 전용으로 연다.

  /usr/bin/python3 kakao_db.py setup                      처음 한 번: DB와 내 계정을 찾아 열쇠를 만들고 설정 파일에 적는다
  /usr/bin/python3 kakao_db.py status                     무엇이 되어 있고 무엇이 빠졌는지
  /usr/bin/python3 kakao_db.py rooms [말]                 방 목록(최근 순). 말을 주면 이름에 그 말이 든 방만
  /usr/bin/python3 kakao_db.py search <말> [--room 방]    글 검색
  /usr/bin/python3 kakao_db.py read <방 이름 또는 chat id> [--since 24h]
  /usr/bin/python3 kakao_db.py "SELECT count(*) FROM NTChatMessage"     SQL 그대로. 결과 JSON 한 줄을 stdout에, 걸린 시간을 stderr에
  rooms·search·read에는 --limit N·--json을 쓸 수 있다. --since는 24h·7d 또는 「2026-01-31」·「2026-01-31 09:00」(KST).

열쇠·user ID·기기 UUID는 어디에도 출력하지 않고, 다른 프로그램의 인자로도 넘기지 않는다.

값마다 찾는 순서:
  1. 환경변수 KAKAO_DB_KEY / KAKAO_DB_PATH / KAKAO_USER_ID
  2. KAKAO_ENV_FILE이 가리키는 파일(없으면 ~/.config/kakaocli-skill/secrets.env)의 `이름=값` 줄. setup이 만든다(권한 600)
열쇠가 없고 user ID만 있으면 그때마다 만든다. DB 경로가 없으면 카톡 자료 폴더에서 찾는다(kakao_account.py).

여는 순서는 kakaocli의 DatabaseReader.open과 같다(읽기 전용 열기 → cipher_default_compatibility 3, 안 되면 4 → PRAGMA KEY).
SQLCipher(파이썬 묶음 sqlcipher3, 또는 Homebrew sqlcipher)를 이 프로세스 안에서 불러 하므로 열쇠가 명령줄에 실리지 않는다. SQL 결과는 값만 담긴 2차원 배열이고 NULL·BLOB은 ""다.

모듈로: sys.path에 이 폴더를 넣고  from kakao_db import derive_key, q   (다른 DB는 query_db(경로, 열쇠, sql))
"""
import argparse
import calendar
import ctypes
import ctypes.util
import importlib.util
import json
import os
import plistlib
import re
import sys
import sysconfig
import tempfile
import time

import kakao_account

DEFAULT_ENV_FILE = '~/.config/kakaocli-skill/secrets.env'
SYSTEM_PYTHON = '/usr/bin/python3'   # 문서의 설치 명령이 쓰는 파이썬. 묶음은 깐 파이썬에서만 불린다
SQLCIPHER3 = 'sqlcipher3==0.7.0'
SENDING = 9223372036854775807   # 보내는 중인 글의 임시 logId


def env_file() -> str:
    return os.path.expanduser(os.environ.get('KAKAO_ENV_FILE') or DEFAULT_ENV_FILE)


def env_val(name: str) -> str:
    v = os.environ.get(name, '')
    if v:
        return v
    try:
        with open(env_file(), encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if line.startswith('export '):
                    line = line[len('export '):]
                if line.startswith(name + '='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ''


def derive_key(user_id: object = None) -> str:
    k = env_val('KAKAO_DB_KEY')
    if k:
        return k
    uid = user_id or env_val('KAKAO_USER_ID')
    if not uid:
        raise RuntimeError(f'열쇠가 없다 — `{SYSTEM_PYTHON} scripts/kakao_db.py setup`을 먼저 한다')
    return kakao_account.secure_key(kakao_account.device_uuid(), int(str(uid)))


SQLITE_OK, SQLITE_ROW, SQLITE_DONE = 0, 100, 101
SQLITE_INTEGER, SQLITE_FLOAT, SQLITE_TEXT = 1, 2, 3
OPEN_FLAGS = 0x00000001 | 0x00008000  # SQLITE_OPEN_READONLY | SQLITE_OPEN_NOMUTEX (kakaocli와 같다)
_lib = None
_compat: dict = {}  # DB 경로 → 열린 cipher 호환 모드(다음엔 그것부터)


def _libraries() -> list:
    """SQLCipher가 든 라이브러리 후보. 직접 준 경로 → 이 파이썬에 깔린 sqlcipher3 묶음 → Homebrew sqlcipher."""
    cands = [os.environ.get('KAKAO_SQLCIPHER_LIB', '')]
    package = importlib.util.find_spec('sqlcipher3')   # 묶음을 불러오지는 않고 자리만 찾는다. 안의 확장 파일에 SQLCipher가 통째로 들어 있다
    if package:
        cands += [os.path.join(d, '_sqlite3' + sysconfig.get_config_var('EXT_SUFFIX')) for d in package.submodule_search_locations or []]
    cands += ['/opt/homebrew/opt/sqlcipher/lib/libsqlcipher.dylib', '/usr/local/opt/sqlcipher/lib/libsqlcipher.dylib',
              ctypes.util.find_library('sqlcipher') or '']
    return [p for p in cands if p and os.path.exists(p)]


def _sqlcipher():
    global _lib
    if _lib is not None:
        return _lib
    lib, errors = None, []
    for path in _libraries():
        try:
            lib = ctypes.CDLL(path)
            break
        except OSError as e:   # 다른 파이썬 판이나 다른 칩용 파일이다
            errors.append(str(e))
    if lib is None:
        raise RuntimeError(f'sqlcipher3를 못 찾았다 — `{SYSTEM_PYTHON} -m pip install --user {SQLCIPHER3}`을 한 뒤 '
                           f'{SYSTEM_PYTHON}로 돌린다(지금 파이썬: {sys.executable})' + ''.join(f'\n  {e}' for e in errors))
    vp, cp, i = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    for name, args, res in (
            ('sqlite3_open_v2', [cp, ctypes.POINTER(vp), i, cp], i),
            ('sqlite3_close', [vp], i),
            ('sqlite3_busy_timeout', [vp, i], i),
            ('sqlite3_exec', [vp, cp, vp, vp, vp], i),
            ('sqlite3_errmsg', [vp], cp),
            ('sqlite3_prepare_v2', [vp, cp, i, ctypes.POINTER(vp), vp], i),
            ('sqlite3_step', [vp], i),
            ('sqlite3_finalize', [vp], i),
            ('sqlite3_column_count', [vp], i),
            ('sqlite3_column_type', [vp, i], i),
            ('sqlite3_column_int64', [vp, i], ctypes.c_int64),
            ('sqlite3_column_double', [vp, i], ctypes.c_double),
            ('sqlite3_column_text', [vp, i], vp)):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, res
    _lib = lib
    return lib


def _errmsg(lib, h) -> str:
    m = lib.sqlite3_errmsg(h) if h else None
    return m.decode('utf-8', 'replace') if m else 'unknown'


def _open(lib, db: str, key: str):
    pragma_key = ("PRAGMA KEY='" + key.replace("'", "''") + "'").encode()
    for compat in sorted((3, 4), key=lambda m: m != _compat.get(db)):
        h = ctypes.c_void_p()
        if lib.sqlite3_open_v2(db.encode(), ctypes.byref(h), OPEN_FLAGS, None) != SQLITE_OK:
            msg = _errmsg(lib, h)
            lib.sqlite3_close(h)
            raise RuntimeError(f'DB 열기 실패: {msg}')
        lib.sqlite3_busy_timeout(h, 5000)
        if all(lib.sqlite3_exec(h, s, None, None, None) == SQLITE_OK for s in (
                f'PRAGMA cipher_default_compatibility = {compat}'.encode(), pragma_key,
                b'SELECT count(*) FROM sqlite_master')):
            _compat[db] = compat
            return h
        lib.sqlite3_close(h)
    _compat.pop(db, None)
    raise RuntimeError('PRAGMA key 실패(호환 3·4 모두) — 열쇠가 틀렸거나 카톡이 다시 설치됐다(`kakao_db.py setup`을 다시 한다)')


def query_db(db: str, key: str, sql: str) -> list:
    """SQLCipher DB를 읽기 전용으로 열어 sql 한 문장을 돌린다. 열쇠는 이 프로세스 밖으로 나가지 않는다."""
    lib = _sqlcipher()
    h = _open(lib, db, key)
    st = ctypes.c_void_p()
    try:
        if lib.sqlite3_prepare_v2(h, sql.encode(), -1, ctypes.byref(st), None) != SQLITE_OK:
            raise RuntimeError(f'prepare: {_errmsg(lib, h)}')
        if not st.value:  # 빈 문장
            return []
        n = lib.sqlite3_column_count(st)
        rows = []
        while True:
            rc = lib.sqlite3_step(st)
            if rc == SQLITE_DONE:
                return rows
            if rc != SQLITE_ROW:
                raise RuntimeError(f'step {rc}: {_errmsg(lib, h)}')
            row: list = []
            for c in range(n):
                t = lib.sqlite3_column_type(st, c)
                if t == SQLITE_INTEGER:
                    row.append(lib.sqlite3_column_int64(st, c))
                elif t == SQLITE_FLOAT:
                    row.append(lib.sqlite3_column_double(st, c))
                elif t == SQLITE_TEXT:
                    p = lib.sqlite3_column_text(st, c)
                    row.append(ctypes.string_at(p).decode('utf-8', 'replace') if p else '')
                else:
                    row.append('')
            rows.append(row)
    finally:
        lib.sqlite3_finalize(st)
        lib.sqlite3_close(h)


def find_db_path() -> str:
    return kakao_account.db_files()[0]


def db_path() -> str:
    db = os.path.expanduser(env_val('KAKAO_DB_PATH'))
    return db if db and os.path.exists(db) else find_db_path()


def q(key: str, sql: str) -> list:
    return query_db(db_path(), key, sql)


def write_env(path: str, values: dict) -> None:
    """path에서 values의 이름 줄만 바꾼다. 다른 줄은 그대로 두고 권한을 600으로 맞춘다."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    lines = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            lines = [ln for ln in fh.read().splitlines() if not re.match(rf"(export )?({'|'.join(values)})=", ln.strip())]
    lines += [f'{k}="{v}"' for k, v in values.items()]
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))   # mkstemp는 권한 600으로 만든다
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    os.replace(tmp, path)


def setup(a) -> int:
    _sqlcipher()
    db = find_db_path()
    print('1/3 카톡 DB를 찾았다')
    uuid = kakao_account.device_uuid()
    known = env_val('KAKAO_USER_ID')
    uid = int(known) if known.isdigit() and kakao_account.database_name(uuid, int(known)) == os.path.basename(db)[:78] else 0
    if not uid:
        hashes = kakao_account.account_hashes()
        if not hashes:
            raise RuntimeError('카톡 설정에 계정 해시가 없다 — 맥 카카오톡에 로그인해 친구 목록이 보이는지 확인하고 다시 한다')
        print('    내 계정 번호를 찾는 중(보통 몇 초~몇 분)…', flush=True)
        uid = kakao_account.find_user_id(uuid, db, hashes, a.max)
    if not uid:
        raise RuntimeError(f'계정 번호를 {a.max:,}까지 찾지 못했다 — 더 큰 수로 다시 한다: setup --max {a.max * 2}')
    print('2/3 내 계정을 확인했다')
    key = kakao_account.secure_key(uuid, uid)
    rooms_n = query_db(db, key, 'SELECT count(*) FROM NTChatRoom')[0][0]
    write_env(env_file(), {'KAKAO_DB_KEY': key, 'KAKAO_DB_PATH': db, 'KAKAO_USER_ID': uid})
    print(f'3/3 DB를 열었다(방 {rooms_n}개). 설정을 {env_file()}에 적었다 — 열쇠가 들어 있으니 열어 보이거나 옮기지 않는다')
    return 0


def status(_a) -> int:
    def opened() -> str:
        key = derive_key()
        return '방 {}개, 글 {}개'.format(*(q(key, f'SELECT count(*) FROM {t}')[0][0] for t in ('NTChatRoom', 'NTChatMessage')))

    checks = (('sqlcipher', lambda: _sqlcipher() and '있음'), ('카톡 DB 파일', lambda: f'{len(kakao_account.db_files())}개'),
              ('설정 파일', lambda: env_file() if os.path.exists(env_file()) else '없음'), ('DB 열기', opened))
    bad = 0
    for name, check in checks:
        try:
            print(f'{name}: {check()}')
        except RuntimeError as e:
            bad = 1
            print(f'{name}: 안 됨 — {e}')
    return bad


KIND = {2: '사진', 3: '동영상', 6: '이모티콘', 12: '이모티콘', 18: '파일', 20: '이모티콘', 25: '이모티콘', 27: '사진 묶음'}
NAME = "COALESCE(NULLIF(u.nickName,''), NULLIF(u.displayName,''), NULLIF(u.friendNickName,''))"
FRIEND = "COALESCE(NULLIF(u.friendNickName,''), NULLIF(u.nickName,''), NULLIF(u.displayName,''))"


def quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def kst(epoch: int) -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(epoch + 9 * 3600)) if epoch else ''


def since_epoch(text: str) -> int:
    m = re.fullmatch(r'(\d+)([mhd])', text)
    if m:
        return int(time.time()) - int(m.group(1)) * {'m': 60, 'h': 3600, 'd': 86400}[m.group(2)]
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S'):
        try:
            return int(calendar.timegm(time.strptime(text, fmt))) - 9 * 3600
        except ValueError:
            continue
    raise RuntimeError(f'--since를 못 읽었다: {text} (24h·7d·2026-01-31·「2026-01-31 09:00」)')


def rooms(key: str, word: str = '') -> list:
    """방 목록(최근 순). 이름은 오픈채팅 이름, 1:1 상대 이름, 단톡 이름 차례이고, 이름 없는 단톡은 멤버 이름을 늘어놓는다."""
    rows = q(key, f"""
        SELECT r.chatId, r.type, coalesce(r.linkId,0), coalesce(r.chatName,''), coalesce(r.lastUpdatedAt,0), coalesce(r.activeMembersCount,0),
               coalesce(r.countOfNewMessage,0), hex(r.displayMemberIds), coalesce(o.linkName,''),
               coalesce((SELECT {FRIEND} FROM NTUser u WHERE u.userId = CASE r.type WHEN 5 THEN (SELECT userId FROM NTChatContext) ELSE r.directChatMemberUserId END
                         ORDER BY u.linkId = coalesce(r.linkId,0) DESC LIMIT 1),'')
        FROM NTChatRoom r LEFT JOIN NTOpenLink o ON o.linkId = r.linkId AND r.linkId > 0
        ORDER BY r.lastUpdatedAt DESC""")
    out, members = [], {}
    for chat, typ, link, chat_name, last, count, unread, blob, link_name, person in rows:
        kind = '나' if typ == 5 else '오픈 1:1' if typ == 3 else '오픈채팅' if link else '1:1' if person else '단톡'
        # 오픈 1:1은 link_name이 내 오픈프로필 이름일 수 있어 상대 이름을 먼저 쓴다
        name = (person or link_name if typ == 3 else link_name or person) or chat_name
        if blob and (not name or typ == 3 and not person):
            members[len(out)] = [int(i) for i in plistlib.loads(bytes.fromhex(blob))]
        out.append({'chat_id': str(chat), 'name': name, 'kind': kind, 'members': count, 'unread': unread, 'last_kst': kst(last)})
    ids = {i for group in members.values() for i in group}
    names = dict(q(key, f"SELECT u.userId, {FRIEND} FROM NTUser u WHERE u.userId IN ({','.join(map(str, ids))}) ORDER BY u.linkId DESC")) if ids else {}
    for at, group in members.items():
        out[at]['name'] = ', '.join(names[i] for i in group if names.get(i)) or out[at]['name']
    return [r for r in out if word.lower() in r['name'].lower()]


def one_room(key: str, room: str) -> str:
    """chat id면 그대로, 이름이면 그 방의 chat id. 이름이 여럿에 걸리면 똑같은 이름 하나를 고르고, 그것도 아니면 멈춘다."""
    if room.isdigit():
        return room
    hits = rooms(key, room)
    exact = [r for r in hits if r['name'] == room]
    if len(exact) == 1 or len(hits) == 1:
        return (exact or hits)[0]['chat_id']
    raise RuntimeError(f'이름에 「{room}」이 든 방이 {len(hits)}개다 — `rooms {room}`으로 보고 chat id로 준다')


def messages(key: str, where: list, limit: int) -> list:
    """where(SQL 조건들)에 맞는 최근 글 limit개를 옛 글부터 돌려준다. 보내는 중인 임시 줄은 뺀다."""
    rows = q(key, f"""
        SELECT m.chatId, m.logId, m.sentAt, m.type, coalesce(m.message,''), m.authorId = (SELECT userId FROM NTChatContext),
               coalesce((SELECT {NAME} FROM NTUser u WHERE u.userId = m.authorId
                         ORDER BY u.linkId = (SELECT r.linkId FROM NTChatRoom r WHERE r.chatId = m.chatId) DESC LIMIT 1),'')
        FROM (SELECT * FROM NTChatMessage m WHERE {' AND '.join([f'm.logId <> {SENDING}', *where])}
              ORDER BY m.sentAt DESC, m.logId DESC LIMIT {int(limit)}) m
        ORDER BY m.sentAt DESC, m.logId DESC""")
    return [{'chat_id': str(c), 'log_id': str(i), 'kst': kst(at), 'type': typ, 'me': bool(me), 'name': name, 'text': text}
            for c, i, at, typ, text, me, name in reversed(rows)]


def show(rows: list, as_json: bool, line) -> int:
    if as_json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        for r in rows:
            print(line(r))
        print(f'# {len(rows)}개', file=sys.stderr)
    return 0


def body(m: dict) -> str:
    text = '[알림]' if m['text'].startswith('{"feedType"') else m['text']
    kind = f"[{KIND[m['type']]}]" if m['type'] in KIND else ''
    return f"{'나' if m['me'] else m['name'] or '(이름 없음)'}: {' '.join(filter(None, (kind, text))) or '[글 없음]'}"


def rooms_cmd(a) -> int:
    return show(rooms(derive_key(), a.word)[:a.limit], a.json,
                lambda r: f"{r['last_kst'][:16]}  {r['chat_id']}  [{r['kind']}] {r['name'] or '(이름 없음)'}"
                          + (f"  안 읽음 {r['unread']}" if r['unread'] else ''))


def search_cmd(a) -> int:
    key = derive_key()
    pattern = '%' + re.sub(r'([\\%_])', r'\\\1', a.word) + '%'
    where = [f"m.message LIKE {quote(pattern)} ESCAPE '\\'"]
    if a.room:
        where.append(f'm.chatId = {one_room(key, a.room)}')
    if a.since:
        where.append(f'm.sentAt >= {since_epoch(a.since)}')
    names = {} if a.json else {r['chat_id']: r['name'] for r in rooms(key)}
    # 한 글을 한 줄로 줄여 보인다. 글 전체는 read나 --json으로 본다
    return show(messages(key, where, a.limit), a.json,
                lambda m: f"{m['kst'][:16]}  <{names.get(m['chat_id']) or m['chat_id']}> {' '.join(body(m).split())[:120]}")


def read_cmd(a) -> int:
    key = derive_key()
    where = [f'm.chatId = {one_room(key, a.room)}']
    if a.since:
        where.append(f'm.sentAt >= {since_epoch(a.since)}')
    return show(messages(key, where, a.limit), a.json, lambda m: f"{m['kst'][:16]}  {body(m)}")


def sql_cmd(sql: str) -> int:
    t = time.time()
    rows = q(derive_key(), sql)
    print(json.dumps(rows, ensure_ascii=False))
    print(f'# {time.time() - t:.2f}s', file=sys.stderr)
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog='kakao_db.py', description='\n\n'.join(__doc__.split('\n\n')[:2]),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    c = sub.add_parser('setup')
    c.add_argument('--max', type=int, default=2_000_000_000, help='계정 번호를 어디까지 찾아볼지')
    c.set_defaults(run=setup)
    sub.add_parser('status').set_defaults(run=status)
    listed = {'rooms': rooms_cmd, 'search': search_cmd, 'read': read_cmd}
    for name, run in listed.items():
        c = sub.add_parser(name)
        c.set_defaults(run=run)
        if name == 'read':
            c.add_argument('room', help='방 이름 또는 chat id')
        else:
            c.add_argument('word', **({'nargs': '?', 'default': ''} if name == 'rooms' else {}))
        if name == 'search':
            c.add_argument('--room', help='이 방에서만(방 이름 또는 chat id)')
        if name != 'rooms':
            c.add_argument('--since', help='24h·7d·2026-01-31·「2026-01-31 09:00」(KST)')
        c.add_argument('--limit', type=int, default=50)
        c.add_argument('--json', action='store_true')
    return ap


def main() -> int:
    argv = sys.argv[1:]
    try:
        if len(argv) == 1 and len(argv[0].split()) > 1:   # 명령 이름에는 빈칸이 없다 — 빈칸이 든 말 하나는 SQL이다
            return sql_cmd(argv[0])
        a = parser().parse_args(argv)
        return a.run(a)
    except RuntimeError as e:
        print(f'FAIL {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
