#!/usr/bin/env python3
"""카톡 보내기 엔진의 공용 부분 — 계정 설정(프로필), 대상 앱 찾기·켜기, 한 번에 하나씩(잠금), 같은 글 두 번 막기, 조용할 때 기다리기,
창을 내도 보던 창 아래에 놓이는 때 보기.

kakao-send.py가 이 모듈을 쓴다. 한 맥에서 카톡 앱을 둘(본 계정·복제한 앱의 다른 계정) 쓰면 프로필로 고른다.

프로필 파일(JSON, 저장소에 올리지 않는다): 환경변수 KAKAO_PROFILES가 가리키는 파일, 없으면 이 스킬 폴더의 profiles.local.json.
  {"<이름>": {"bundle_id": "com.kakao.KakaoTalkMac",        대상 앱 번들 ID
              "app": "/Applications/KakaoTalk.app",          앱 경로(꺼져 있으면 뒤에서 켤 때 쓴다, 없으면 켜지 않는다)
              "env_file": "~/.config/<이름>/secrets.env",    열쇠·DB 경로·user id가 든 env 파일(권한 600)
              "key_env": "KAKAO_DB_KEY", "db_env": "KAKAO_DB_PATH", "user_env": "KAKAO_USER_ID",   env 파일 속 이름
              "state_dir": "~/.cache/kakaocli-skill",        잠금·중복 기록을 둘 곳
              "lock_file": "...", "dedupe_file": "...", "dedupe_prefix": "kakao-<이름>",   따로 정하고 싶을 때만
              "keep_open": false,                            true면 이번에 연 채팅 창을 닫지 않고 열어 둔다(다음부터 창을 새로 열 일이 없다)
              "agent_only": false,                           true = 사람이 직접 쓰지 않는 계정. 헷갈리는 창(이름이 같은 방의 창)을 엔진이 닫아도 되고,
                                                             앱을 숨기지 않고 뒤에 보이는 채로 둔다. 보던 창을 가렸을 때만 바로 숨겼다가
                                                             덮지 않을 때 뒤로 되돌린다(rest_loop). 창을 앞으로 내는 일 앞에서는
                                                             보통 창 누름을 더 오래 기다린다(AGENT_RAISE_WAIT_SEC)
              "front_open": true,                             false면 사용자가 이 카톡을 앞에 두고 쓰는 중일 때 닫힌 다른 방 창을 열지 않고 기다린다(FRONT_OPEN 끔,
                                                             열려 있는 창에 글만 넣는 FRONT_SAFE는 그대로)
              "front_borrow": false,                         true면 사용자가 이 카톡을 앞에 두고 쓰는 중에도 사진·파일·답장·멘션·공지·창만 열기를
                                                             초점을 잠깐 빌려 하고 돌려놓는다(kakao-send.py FRONT_BORROW). false면 사용자가 카톡을 떠날 때까지 기다린다
              "restore_front": true,                         뒤에서 창을 다룬 뒤 그 카톡의 「다음 앞 창」을 보내기 전 창으로 되돌린다(kakao-send.py FRONT_WIN).
                                                             false면 되돌리지 않는다. agent_only 계정은 사람이 쓰던 창이 없어 이 값과 상관없이 되돌리지 않는다
              "osk": false,                                  true = 사용자가 맥의 손쉬운 사용 「화면 키보드」로 글자를 친다. 창을 앞으로 내기 전에 마지막 누름이 화면
                                                             키보드 위였는지 보고 기다린다(kakao_click.py, references/onscreen-keyboard.md).
                                                             꺼져 있으면 보지도 기다리지도 않고, kakao_click.py와 누름 기록기가 없어도 된다
              "send_guard": ""}}                             보내기 검사 파이썬 파일. 있으면 보내기(미리보기·--dry-run·--send) 직전에 그 파일의 check(info)를 부르고,
                                                             빈 글이 아닌 값을 돌려주면 보내지 않는다(guard_check — 끝 줄 BLOCKED_<값>, 종료 코드 4).
                                                             그 계정만의 규칙(예: 단체방에는 주인이 부른 때만)을 스킬 밖에 둔다
프로필을 안 쓰면(이름 없음) 예전처럼 환경변수 KAKAO_BUNDLE_ID·KAKAO_PID·KAKAO_DB_KEY·KAKAO_DB_PATH·KAKAO_USER_ID·KAKAO_ENV_FILE을 쓴다.
프로필에 osk가 없으면 환경변수 KAKAO_OSK=1일 때만 켠다.
열쇠는 어디에도 출력하지 않는다.
"""
from __future__ import annotations

import contextlib
import ctypes
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import types
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kakao_db  # noqa: E402

click: Any
try:
    import kakao_click as click  # noqa: E402
except ModuleNotFoundError:
    click = None   # 화면 키보드 설정(osk)을 켰을 때만 있어야 한다

DEFAULT_BUNDLE = 'com.kakao.KakaoTalkMac'
DEFAULT_STATE = '~/.cache/kakaocli-skill'
SEND_LOCK_WAIT_SEC = 30.0
# 창을 앞으로 내기 전에 사용자가 보통 창을 누르기를 기다려 보는 초(한 실행 전체). 사람이 안 쓰는 계정은 급하지 않다고 보고
# 더 기다린다. 2026-12-19~25 그 계정이 위험한 때에 시작한 일 24번 가운데 보통 창을 누를
# 때까지 10초 안은 4번, 30초 안은 11번, 45초 안은 18번, 60초 안은 20번이었다.
RAISE_WAIT_SEC = 10.0
AGENT_RAISE_WAIT_SEC = 45.0
# 사람이 안 쓰는 계정의 사진·파일은 급하지 않다고 보고 잠금 밖에서 더 기다린다. 2026-12-18~25 누름 기록에서 사용자가 화면 키보드를 쓰던 때
# (표본 8787개) 보통 창을 누를 때까지 45초 안은 53%, 120초 안은 82%, 180초 안은 90%, 300초 안은 96%였다.
ATTACH_RAISE_WAIT_SEC = 180.0
OSK_ENV = os.environ.get('KAKAO_OSK') == '1'
osk_on = OSK_ENV   # 지금 실행의 프로필 osk 값(use_osk가 정한다)
SEND_DUPLICATE_EXIT = 3
SEND_BLOCKED_EXIT = 4


def _expand(p: str) -> str:
    return os.path.expanduser(p) if p else ''


@dataclass
class Profile:
    name: str
    bundle_id: str
    app: str
    env_file: str
    key_env: str
    db_env: str
    user_env: str
    lock_file: str
    dedupe_file: str
    dedupe_prefix: str
    keep_open: bool
    agent_only: bool
    front_borrow: bool = False
    front_open: bool = True
    send_guard: str = ''
    restore_front: bool = True
    osk: bool = False

    def env(self, name: str) -> str:
        """env 파일(있으면)에서 먼저, 없으면 환경변수·KAKAO_ENV_FILE에서 값을 읽는다."""
        if self.env_file:
            try:
                with open(self.env_file, encoding='utf-8') as fh:
                    for line in fh:
                        line = line.strip()
                        if line.startswith('export '):
                            line = line[len('export '):]
                        if line.startswith(name + '='):
                            return line.split('=', 1)[1].strip().strip('"').strip("'")
            except OSError:
                pass
        return kakao_db.env_val(name)

    def user_id(self) -> int:
        return int(self.env(self.user_env) or 0)

    def key(self, user_id: int = 0) -> str:
        k = self.env(self.key_env)
        return k or kakao_db.derive_key(user_id or self.user_id())

    def db(self) -> str:
        p = _expand(self.env(self.db_env))
        return p if p and os.path.exists(p) else kakao_db.find_db_path()

    def q(self, key: str, sql: str) -> list[list[Any]]:
        return kakao_db.query_db(self.db(), key, sql)


def profiles_path() -> str:
    return _expand(os.environ.get('KAKAO_PROFILES', '')) or os.path.join(os.path.dirname(HERE), 'profiles.local.json')


def load_profile(name: str = '') -> Profile:
    name = name or os.environ.get('KAKAO_PROFILE', '')
    raw: dict[str, Any] = {}
    if name:
        try:
            with open(profiles_path(), encoding='utf-8') as fh:
                raw = json.load(fh)[name]
        except (OSError, ValueError, KeyError) as e:
            raise RuntimeError(f'PROFILE_NOT_FOUND {name} ({type(e).__name__}) — {profiles_path()}') from e
    label = name or 'default'
    state = _expand(raw.get('state_dir') or DEFAULT_STATE)
    bundle = raw.get('bundle_id') or os.environ.get('KAKAO_BUNDLE_ID') or DEFAULT_BUNDLE
    return Profile(
        name=label, bundle_id=bundle, app=_expand(raw.get('app', '')),
        env_file=_expand(raw.get('env_file', '')),
        key_env=raw.get('key_env', 'KAKAO_DB_KEY'), db_env=raw.get('db_env', 'KAKAO_DB_PATH'),
        user_env=raw.get('user_env', 'KAKAO_USER_ID'),
        lock_file=_expand(raw.get('lock_file', '')) or os.path.join(state, f'send-{bundle}.lock'),
        dedupe_file=_expand(raw.get('dedupe_file', '')) or os.path.join(state, 'send-dedupe.json'),
        dedupe_prefix=raw.get('dedupe_prefix') or f'kakao-{label}',
        keep_open=bool(raw.get('keep_open', False)), agent_only=bool(raw.get('agent_only', False)),
        front_borrow=bool(raw.get('front_borrow', False)), front_open=bool(raw.get('front_open', True)),
        send_guard=_expand(raw.get('send_guard', '')), restore_front=bool(raw.get('restore_front', True)),
        osk=bool(raw.get('osk', OSK_ENV)))


def guard_check(prof: Profile, info: dict[str, Any]) -> str:
    """프로필 send_guard 파일의 check(info)를 부른다. '' = 보내도 된다, 아니면 막는 까닭(끝 줄 BLOCKED_<까닭>).
    파일을 못 읽거나 check가 오류를 내면 막는다 — 검사를 둔 계정은 검사를 못 하면 보내지 않는다.
    info: profile, chat_id, room(room_info 값, 못 읽었으면 {}), reply_to, kinds(text·photo·attach 순서대로), mentions, mention_users, me,
          mode(preview·dry-run·send). 부를 때마다 파일 원문을 새로 읽어 실행한다(고친 규칙이 오래 도는 프로세스에도 바로 든다).
    파이썬의 모듈 불러오기를 쓰지 않는 것은, 그 길은 파일 크기와 고친 시각(초 단위)이 같으면 예전에 만들어 둔 번역본(.pyc)을 다시 써서
    같은 초에 같은 크기로 고친 규칙이 안 들기 때문이다."""
    try:
        with open(prof.send_guard, encoding='utf-8') as fh:
            code = compile(fh.read(), prof.send_guard, 'exec')
        mod = types.ModuleType(f'kakao_send_guard_{prof.name}')
        mod.__file__ = prof.send_guard
        exec(code, mod.__dict__)  # noqa: S102 — 계정 주인이 프로필에 적은 검사 파일이다
        return str(mod.check(info) or '')
    except Exception as e:  # noqa: BLE001 — 어떤 오류든 막는 쪽으로
        return f'GUARD_ERROR {prof.send_guard} {type(e).__name__}: {e}'


def _lsappinfo(*args: str) -> str:
    try:
        return subprocess.run(['lsappinfo', *args], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''


_ASN = re.compile(r'ASN:0x[0-9a-f]+-0x[0-9a-f]+')
_PID = re.compile(r'\bpid"?\s*=\s*(\d+)')   # macOS 12는 "pid"=385처럼 따옴표를 붙인다


def _asn_pid(text: str) -> int:
    """lsappinfo가 낸 앱 표시(예: ASN:0x0-0x14d04cf-"이름":)에서 PID를 읽는다. 못 읽으면 -1."""
    asn = _ASN.search(text)
    if not asn:
        return -1
    pid = _PID.search(_lsappinfo('info', '-only', 'pid', asn.group(0) + ':'))
    return int(pid.group(1)) if pid else -1


def app_pids(bundle_id: str) -> list[int]:
    """그 번들 ID로 떠 있는 앱의 PID들(명령줄은 읽지 않는다)."""
    found = (_asn_pid(line) for line in _lsappinfo('find', f'bundleid={bundle_id}').splitlines())
    return [pid for pid in found if pid > 0]


def front_pid() -> int:
    return _asn_pid(_lsappinfo('front'))


# 화면 스크립트마다 모드 말이 오는 인자 자리. 다른 자리의 말은 방 제목일 수 있어 기록하지 않는다
OSA_MODE_AT = {'kakao-stage-ui.js': 0, 'kakao-open-ui.js': 1, 'kakao-attach-ui.js': 1, 'kakao-reply-ui.js': 1,
               'kakao-send-ui.js': 2, 'kakao-mention-ui.js': 2}
OSA_TIMES_MAX = 1_000_000   # osa-times.log가 이보다 크면 .1로 밀어 둔다


def osa_times_path() -> str:
    return os.path.join(_expand(DEFAULT_STATE), 'osa-times.log')


def _osa_time(script: str, args: tuple[str, ...], sec: float, res: dict[str, Any]) -> None:
    """화면 스크립트 한 번이 걸린 시간을 osa-times.log에 한 줄 남긴다 — 보내기가 느렸을 때 어느 단계였는지 나중에 가린다
    (2026-12-12 답장 연습+보내기 220초를 출력만으로는 나눌 수 없었다). 창 제목·글·경로는 적지 않고 모드 말만 적는다."""
    at = OSA_MODE_AT.get(script, len(args))
    mode = args[at] if at < len(args) else ''
    line = {'t': round(time.time(), 2), 'bundle': os.environ.get('KAKAO_BUNDLE_ID', ''), 'script': script, 'mode': mode,
            'sec': round(sec, 2), 'step': res.get('step'), 'ok': res.get('ok')}
    path = osa_times_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > OSA_TIMES_MAX:
            os.replace(path, path + '.1')
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + '\n')
    except OSError:
        pass  # 시간 기록을 못 남겨도 보내기는 계속한다


def osa(script: str, *args: str, timeout: int = 90) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        r = subprocess.run(['osascript', '-l', 'JavaScript', os.path.join(HERE, script), *args],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        res: dict[str, Any] = {'ok': False, 'step': 'UI_TIMEOUT'}
    else:
        try:
            res = json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            res = {'ok': False, 'step': 'UI_ERROR', 'stderr': r.stderr[:200]}
    _osa_time(script, args, time.monotonic() - t0, res)
    return res


def target_pid(prof: Profile, pid: int = 0) -> int:
    """대상 앱 PID를 하나로 정하고 UI 스크립트가 볼 환경변수(KAKAO_BUNDLE_ID·KAKAO_PID)를 맞춘다. 없으면 0."""
    os.environ['KAKAO_BUNDLE_ID'] = prof.bundle_id
    pids = [pid] if pid else app_pids(prof.bundle_id)
    if len(pids) > 1:
        raise RuntimeError(f'APP_COUNT {len(pids)}')
    if not pids:
        os.environ.pop('KAKAO_PID', None)
        return 0
    os.environ['KAKAO_PID'] = str(pids[0])
    return pids[0]


def launch(prof: Profile, wait: float = 90.0) -> tuple[int, str]:
    """꺼져 있는 대상 앱을 뒤에서 켠다(open -g: 앞으로 오지 않는다). 사람이 쓰는 계정은 숨긴 채 켠다(-j). (PID, 단계)를 돌려준다.
    로그인 화면이면 LOGIN — 비밀번호는 넣지 않는다(사람이 로그인한다)."""
    if not prof.app or not os.path.isdir(prof.app):
        return 0, 'APP_NOT_RUNNING'
    subprocess.run(['open', '-g', *([] if prof.agent_only else ['-j']), '-a', prof.app], capture_output=True, text=True, timeout=30)
    deadline = time.time() + wait
    pid, step = 0, 'LAUNCH_TIMEOUT'
    while time.time() < deadline:
        if not pid:
            pids = app_pids(prof.bundle_id)
            pid = pids[0] if len(pids) == 1 else 0
            if pid:
                os.environ['KAKAO_BUNDLE_ID'], os.environ['KAKAO_PID'] = prof.bundle_id, str(pid)
        if pid:
            res = osa('kakao-stage-ui.js', 'ready', timeout=20)
            step = str(res.get('step'))
            if step in ('READY', 'LOGIN'):
                return pid, step
        time.sleep(0.5)
    return pid, step


_cg = None


def _since(kind: int) -> float | None:
    """그 종류의 마지막 입력 뒤 지난 초(1 = 왼쪽 누름, 10 = 키 누름. 키 내용과 누른 자리는 읽지 않는다). 못 재면 None."""
    global _cg
    try:
        if _cg is None:
            _cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
            _cg.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
            _cg.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        return float(_cg.CGEventSourceSecondsSinceLastEventType(0, kind))  # 0 = 로그인 세션 전체
    except (OSError, AttributeError):
        return None


def quiet_seconds() -> float:
    """사용자가 마지막으로 키를 누른 뒤 지난 초. 못 재면 0.0 — 조용하지 않은 것으로 본다."""
    return _since(10) or 0.0


def wait_quiet(gate: float, wait: float, *, background: bool = False) -> tuple[bool, float]:
    """앞에서는 키만, 뒤에서는(background — 화면 키보드 설정을 켰을 때만 부른다) 가릴 위험이 있는 동안 키와 화면 키보드 누름이
    멎기를 기다린다."""
    def busy() -> bool:
        if not background:
            return quiet_seconds() < gate
        sample = click.raise_risk()
        if not sample['risky']:
            return False
        if isinstance(sample['key'], (int, float)) and sample['key'] < gate:
            return True
        return sample['why'] == 'OSK_CLICK' and isinstance(sample['click'], (int, float)) and sample['click'] < gate

    t0 = time.time()
    while busy():
        left = wait - (time.time() - t0)
        if left <= 0:
            return False, time.time() - t0
        time.sleep(min(left, 0.25))
    return True, time.time() - t0


def use_osk(prof: Profile) -> None:
    """이번 실행에서 화면 키보드 누름을 볼지 정한다(프로필 osk). 켰는데 판단 파일이 없으면 조용히 끄지 않고 알린다."""
    global osk_on
    if prof.osk and click is None:
        raise RuntimeError(f'OSK_FILE_MISSING 화면 키보드 설정(osk)이 켜져 있는데 {os.path.join(HERE, "kakao_click.py")}가 없다')
    osk_on = prof.osk


def raise_risk() -> str:
    """지금 창을 앞으로 내면 보던 창 위로 가는 까닭(OSK_CLICK·PANEL_CLICK·OSK_HOVER·UNKNOWN). 아래에 놓이거나 화면 키보드 설정이 꺼져 있으면 ''."""
    return str(click.raise_risk()['why']) if osk_on else ''


def wait_low(wait: float) -> tuple[str, float]:
    """창을 내도 보던 창 아래에 놓이는 때(마지막 누름이 보통 창)를 wait초까지 기다린다. (끝까지 남은 까닭 또는 '', 기다린 초).
    못 기다려도 부른 쪽은 진행한다 — 올라온 창을 어떻게 하는지는 kakao-send.py cover."""
    t0 = time.time()
    while True:
        why = raise_risk()
        if not why or time.time() - t0 >= wait:
            return why, time.time() - t0
        time.sleep(0.25)


REST_WAIT_SEC = 6 * 3600.0
PRESS_LOG_SEC = 1800.0   # 창 관리자 기록의 누름 줄은 오래 남지 않는다(한 시간쯤 뒤 지워진 것을 봤다) — 이보다 오래된 누름은 찾지 않는다
_PRESSED = re.compile(r'activation ordering click on window ([0-9a-f]+) ')


def rest_later(prof: Profile) -> None:
    """보던 창을 가려 숨긴 카톡을 뒤에 보이게 되돌리는 일을 따로 도는 프로세스(이 파일 --rest)에 맡긴다. 보내기는 기다리지 않는다."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), '--rest', prof.name], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pressed_window(ago: float) -> int:
    """사용자가 마지막으로(ago초 전) 누른 창의 번호. 뒤 앱의 창은 이 창 바로 아래에 놓이고, 이 창이 사라졌으면 맨 위에 놓인다(references/onscreen-keyboard.md).
    창 관리자(WindowManager)가 시스템 기록에 남긴 것을 읽는다 — 누름 기록기는 창 번호를 모른다. 맥이 바쁘면 느리다(3.5~25초). 못 찾으면 0."""
    if ago > PRESS_LOG_SEC:
        return 0
    start = datetime.fromtimestamp(time.time() - ago - 2).strftime('%Y-%m-%d %H:%M:%S')
    try:
        out = subprocess.run(['/usr/bin/log', 'show', '--start', start, '--info', '--debug', '--style', 'compact', '--predicate',
                              'process == "WindowManager" AND eventMessage CONTAINS "activation ordering click on window"'],
                             capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    found = _PRESSED.findall(out)
    return int(found[-1], 16) if found else 0


def low_press() -> float | None:
    """사용자의 마지막 왼쪽 누름 뒤 지난 초. 지금 창을 내면 보던 창 위로 갈 때(화면 키보드 설정을 켰을 때만 안다)와 못 쟀을 때는 None."""
    if not osk_on:
        return _since(1)
    risk = click.raise_risk()
    return None if risk['risky'] else float(risk['click'])


def rest_loop(prof: Profile, wait: float = REST_WAIT_SEC) -> str:
    """가려서 숨긴 카톡을, 보여도 아무 창도 덮지 않을 때까지 기다렸다 뒤에 보이게 한다(kakao-stage-ui.js rest). 끝 단계 이름을 돌려준다.
    마지막 누름이 보통 창이고 그 창이 아직 맨 앞 앱의 창으로 화면에 있을 때만 보인다. 보였는데 가리면 바로 다시 숨기고 거기서 끝낸다 —
    되풀이하면 깜빡인다. 숨긴 채로도 글은 보낼 수 있다. 보내기와 겹치지 않게 같은 잠금을 쓴다."""
    if not target_pid(prof):
        return 'APP_NOT_RUNNING'
    deadline = time.time() + wait
    press, window, gap = 0.0, 0, 5.0
    while time.time() < deadline:
        pause, ago = 1.0, low_press()
        if ago is not None:
            at = time.time() - ago
            if abs(at - press) > 0.5:   # 새 누름이다(시각은 0.1초 단위라 조금 흔들린다)
                press, window, gap = at, pressed_window(ago), 5.0
            step = ''
            if window:
                try:
                    with send_lock(prof):
                        # 기록을 읽고 잠금을 기다리는 동안 다른 곳을 눌렀을 수 있다
                        now = low_press()
                        if now is not None and abs(time.time() - now - press) <= 0.5:
                            step = str(osa('kakao-stage-ui.js', 'rest', str(window), timeout=20).get('step'))
                except TimeoutError:
                    pass
            if step in ('RESTED', 'VISIBLE', 'APP_IS_FRONT', 'NO_APP', 'BOUNCED'):
                return step
            if step:
                # 지금 보이면 다른 창을 덮거나 어디에 놓일지 모른다 — 새 누름이나 창 배치가 바뀌기를 기다린다
                pause, gap = gap, min(gap * 2, 60.0)
        time.sleep(pause)
    return 'REST_TIMEOUT'


def rest_main(name: str) -> int:
    """한 계정에 하나만 기다린다. 먼저 돌던 것이 막 끝나는 참일 수 있어 5초까지 자리를 기다려 본다. 결과는 osa-times.log의 mode rest 줄에 남는다."""
    prof = load_profile(name)
    use_osk(prof)
    # 보이기 전에는 숨겨져 있어 가리던 창이 없다 — 보인 뒤 하나라도 가리면 화면 스크립트가 다시 숨긴다
    os.environ.update(KAKAO_AGENT_ONLY='1', KAKAO_COVER_BEFORE='0,0')
    with open(prof.lock_file + '.rest', 'a') as lk:
        for _ in range(25):
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.2)
        else:
            print('ALREADY_WAITING')
            return 0
        step = rest_loop(prof)
    print(step)
    return 0 if step in ('RESTED', 'VISIBLE', 'APP_IS_FRONT') else 1


def wait_not_front(pid: int, wait: float) -> bool:
    """대상 카톡이 맨 앞 앱이면(사용자가 그 카톡을 쓰는 중) 창을 열거나 글을 넣지 않는다 — 치던 글이 다른 방으로 갈 수 있다.
    wait초까지 0.5초마다 다시 본다. 끝까지 앞이면 False."""
    deadline = time.time() + wait
    while front_pid() == pid:
        if time.time() >= deadline:
            return False
        time.sleep(0.5)
    return True


@contextlib.contextmanager
def send_lock(prof: Profile) -> Iterator[bool]:
    """같은 앱에 보내는 UI 동작을 한 줄로 세운다. 내주는 값: 앞 전송을 기다렸으면 True. 30초(사람이 안 쓰는 계정은
    앞 전송이 창을 내기 전에 기다릴 수 있는 만큼 더) 넘게 못 잡으면 TimeoutError."""
    limit = SEND_LOCK_WAIT_SEC + (AGENT_RAISE_WAIT_SEC if prof.agent_only and prof.osk else 0.0)
    os.makedirs(os.path.dirname(prof.lock_file), exist_ok=True)
    with open(prof.lock_file, 'a') as lk:
        deadline = time.monotonic() + limit
        waited = False
        while True:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                waited = True
                if time.monotonic() >= deadline:
                    raise TimeoutError(f'다른 전송이 {limit:.0f}초 넘게 진행 중') from None
                time.sleep(0.2)
        try:
            yield waited
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


# 같은 글 두 번 막기: 방마다 이 도구로 마지막에 보낸 글의 지문만 기억한다(지문·logId·시각·글자 수·앞 12자 — 글 전체는 안 쌓는다). 시간 제한은 없다.

def _dd_io(path: str, fn: Callable[[dict[str, Any]], tuple[Any, bool]]) -> Any:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.lock', 'a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            try:
                with open(path, encoding='utf-8') as f:
                    st = json.load(f)
            except (OSError, ValueError):
                st = {}
            st.setdefault('places', {})
            res, changed = fn(st)
            if changed:
                tmp = f'{path}.{os.getpid()}.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(st, f, ensure_ascii=False, indent=1)
                os.replace(tmp, path)
            return res
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def dedupe_key(text: str) -> str:
    return hashlib.sha256(json.dumps([text], ensure_ascii=False).encode()).hexdigest()[:32]


def dedupe_place(prof: Profile, chat_id: object) -> str:
    return f'{prof.dedupe_prefix}:{int(str(chat_id))}'


def dedupe_dup_line(prof: Profile, chat_id: object, text: str) -> str | None:
    place = dedupe_place(prof, chat_id)
    last = _dd_io(prof.dedupe_file, lambda st: (st['places'].get(place), False))
    if last and last.get('sha') == dedupe_key(text):
        return (f"SEND_DUPLICATE {place} {last.get('id')}: 이 방 마지막 글({last.get('id')}, {last.get('at')})과 글자까지 같아 "
                f"보내지 않음 — 일부러 또 보내려면 --again")
    return None


def dedupe_record(prof: Profile, chat_id: object, msg_id: object, text: str) -> None:
    place = dedupe_place(prof, chat_id)
    rec = {'sha': dedupe_key(text), 'id': str(msg_id),
           'at': datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
           'len': len(text), 'first': text[:12]}

    def put(st: dict[str, Any]) -> tuple[None, bool]:
        st['places'][place] = rec
        return None, True
    _dd_io(prof.dedupe_file, put)


def sent_line(msg_id: object, content: str) -> str:
    return (f'SENT {msg_id} len={len(content)} sha={hashlib.sha256(content.encode()).hexdigest()[:8]} '
            f'first={json.dumps(content[:40], ensure_ascii=False)}')


def nfc(s: object) -> str:
    return unicodedata.normalize('NFC', str(s))


def room_info(prof: Profile, key: str, me: int, chat_id: int) -> dict[str, Any]:
    """chat_id 방의 종류와 창 제목을 DB에서 읽는다.
    kind: self(나와의 채팅) | open(오픈채팅) | direct(1:1) | group.
    title: 채팅 창 제목 — 오픈채팅은 방 이름, 1:1은 상대 이름, 나와의 채팅은 내 이름. 못 정하면 ''(--window로 준다).
    via: 내 오픈프로필로 온 1:1이면 본창 목록 줄 이름(내 오픈프로필 이름). 그 줄을 열면 대화 목록 창이 뜨고, 거기서 상대 줄을 한 번 더 연다.
    hint: 본창 목록에 같은 이름 줄이 여럿일 때 고르는 말(나와의 채팅은 배지 「badge me」, via는 마지막 글 앞부분,
          이름이 같은 오픈채팅방은 줄의 미리보기 글(마지막 글 첫 줄 앞 24자), 그것으로 못 가리면 줄의 시각 글자).
    twin: 창 제목이 같은 방이 또 있다. 열려 있는 그 제목 창이 이 방의 창인지 last_text가 창 안에 있는지, 아니면 marks로 대조한다.
    last_text: 이 방의 최근 글자 글 가운데 제목이 같은 다른 방에는 없는 글(다른 방이 없으면 마지막 글자 글).
    marks: 창에 보이는 다른 표시로 가릴 수 있으면 {room: 이 방 표시, twins: [다른 방 표시…], apart: {다른 방: [다른 표시 이름…]}}, 못 가리면 {}(room_marks).
    twin_same_last: 그런 글도 그런 표시도 없다(창을 가릴 수 없다).
    always_on_top: 그 방 창에 「항상 위에 유지」가 켜져 있다(창이 다른 앱 창 위에 떠 있다).
    nth: 그때 같은 이름 줄 가운데 위에서 몇 번째인지 「k/n」(0부터). 차례를 못 정하면 ''(twins = 같은 이름 줄 수 — 부른 쪽이 하나씩 열어 마지막 글로 확인한다)."""
    rows = prof.q(key, "SELECT type, coalesce(linkId,0), coalesce(chatName,''), coalesce(directChatMemberUserId,0) "
                       f"FROM NTChatRoom WHERE chatId={int(chat_id)}")
    if not rows:
        raise RuntimeError(f'NO_ROOM {chat_id}')
    typ, link, chat_name, member = int(rows[0][0]), int(rows[0][1]), str(rows[0][2]), int(rows[0][3])

    def name_of(uid: int, link_id: int = 0) -> str:
        r = prof.q(key, "SELECT COALESCE(NULLIF(nickName,''), NULLIF(friendNickName,''), NULLIF(displayName,''), '') FROM NTUser "
                        f"WHERE userId={uid} ORDER BY (linkId={link_id}) DESC LIMIT 1")
        return str(r[0][0]) if r else ''

    info: dict[str, Any] = {'chat_id': int(chat_id), 'type': typ, 'link_id': link, 'kind': 'group', 'title': chat_name,
                            'via': '', 'hint': '', 'twin': False, 'nth': '', 'twins': 0, 'last_text': '', 'marks': {}, 'twin_same_last': False}
    if typ == 5:
        info.update(kind='self', title=name_of(me), hint='badge me')
    elif link:
        info['kind'] = 'open'
        lk = prof.q(key, f"SELECT coalesce(linkName,''), coalesce(userId,0) FROM NTOpenLink WHERE linkId={link}")
        link_name, owner = (str(lk[0][0]), int(lk[0][1])) if lk else ('', 0)
        info['title'] = link_name or chat_name
        if typ == 3 and owner == me:
            # 내 오픈프로필로 온 1:1: 본창 줄 이름은 내 프로필 이름(link_name), 대화 창 제목은 상대 이름
            other = member
            if not other:
                who = prof.q(key, f"SELECT DISTINCT authorId FROM NTChatMessage WHERE chatId={int(chat_id)} AND authorId<>{me} "
                                  f"AND logId<9223372036854775807")
                other = int(who[0][0]) if len(who) == 1 else 0
            their = name_of(other, link) if other else ''
            last = prof.q(key, f"SELECT coalesce(message,'') FROM NTChatMessage WHERE chatId={int(chat_id)} AND type=1 "
                               f"AND logId<9223372036854775807 ORDER BY logId DESC LIMIT 1")
            info.update(title=their, via=link_name,
                        hint=(str(last[0][0]).strip().splitlines() or [''])[0][:12] if last else '')
        elif typ == 3 and member:
            info['title'] = name_of(member, link) or info['title']
    elif member:
        # 보통 1:1의 목록 줄·창 제목은 내가 저장한 친구 이름(friendNickName)이 있으면 그것이다 — 상대가 정한 이름(nickName)이 아니다
        # (2026-12-17: 저장한 이름과 상대가 정한 이름이 다른 방을 상대 이름으로 찾다 NOT_IN_LIST)
        saved = prof.q(key, f"SELECT coalesce(friendNickName,'') FROM NTUser WHERE userId={member} AND coalesce(linkId,0)=0 LIMIT 1")
        info.update(kind='direct', title=(str(saved[0][0]) if saved else '') or name_of(member))
    twin_ids: set[int] = set()
    if info['title']:
        # 창 제목이 같은 방이 또 있는가(이름이 같은 오픈채팅방, 같은 사람과의 보통 1:1과 오픈프로필 1:1 등) — 있으면 창 제목만으로는 못 가린다
        t = _sql_str(info['title'])
        same = prof.q(key, "SELECT DISTINCT c.chatId FROM NTChatRoom c "
                           "LEFT JOIN NTOpenLink o ON o.linkId = c.linkId AND c.linkId > 0 "
                           "LEFT JOIN NTUser u ON u.userId = c.directChatMemberUserId AND c.directChatMemberUserId > 0 "
                           f"WHERE c.chatId <> {int(chat_id)} AND (o.linkName = {t} OR c.chatName = {t} OR u.nickName = {t} "
                           f"OR u.friendNickName = {t} OR u.displayName = {t})")
        # 오픈프로필로 온 1:1은 상대가 방 정보에 없을 때가 있다(directChatMemberUserId 0) — 그 방 글쓴이의 그 링크 이름으로도 본다
        same3 = prof.q(key, "SELECT c.chatId FROM NTChatRoom c WHERE c.type = 3 "
                            f"AND c.chatId <> {int(chat_id)} AND EXISTS (SELECT 1 FROM NTChatMessage m JOIN NTUser u ON u.userId = m.authorId "
                            f"AND u.linkId = c.linkId WHERE m.chatId = c.chatId AND m.authorId <> {me} AND u.nickName = {t})")
        twin_ids = {int(r[0]) for r in same} | {int(r[0]) for r in same3}
        info['twin'] = bool(twin_ids)
    if info['twin'] and info['kind'] == 'open' and not info['via']:
        # 이름이 같은 오픈채팅방끼리는 본창 목록 줄 이름도 같다 — 줄의 시각 글자(마지막 글 시각)로, 그것도 같으면 차례로 고른다
        twins = prof.q(key, "SELECT CAST(c.chatId AS TEXT), coalesce(c.lastUpdatedAt,0), coalesce(c.pin,-1), coalesce(c.countOfNewMessage,0) > 0 "
                            "FROM NTChatRoom c JOIN NTOpenLink o ON o.linkId = c.linkId "
                            f"WHERE o.linkName = {_sql_str(info['title'])} AND coalesce(c.vtype,0) = 0")
        info['twins'] = len(twins)
        if len(twins) > 1:
            mine = next((int(t[1]) for t in twins if int(t[0]) == int(chat_id)), 0)
            others = {list_time_text(int(t[1])) for t in twins if int(t[0]) != int(chat_id)}
            text = list_time_text(mine)
            info['hint'] = text if text and text not in others else ''
            # 더 확실한 것은 줄의 미리보기 글이다(그 방 마지막 글 첫 줄) — 마지막 글이 글자 글이고 다른 같은 이름 방의 마지막 글에 그 말이 없을 때 쓴다
            def last_line(cid: int) -> str:
                r = prof.q(key, f"SELECT type, coalesce(message,'') FROM NTChatMessage WHERE chatId={cid} AND logId<9223372036854775807 "
                                "ORDER BY logId DESC LIMIT 1")
                if not r or int(r[0][0]) not in (1, 26):
                    return ''
                return next((ln.strip() for ln in str(r[0][1]).splitlines() if ln.strip()), '')
            head = last_line(int(chat_id))[:24]
            if head and all(head not in last_line(int(t[0])) for t in twins if int(t[0]) != int(chat_id)):
                info['hint'] = head
            # 목록 순서는 고정 방 → 마지막 글 시각이고, 「안 읽은 방 먼저」 정렬일 수도 있어(설정 값이 DB에 없다) 두 경우의 차례가 같을 때만 쓴다
            places = set()
            for unread_first in (True, False):
                order = sorted(twins, key=lambda t: (int(t[2]) < 0, -int(t[2]), unread_first and not int(t[3]), -int(t[1])))
                places.add(next(i for i, t in enumerate(order) if int(t[0]) == int(chat_id)))
            info['nth'] = f'{places.pop()}/{len(twins)}' if len(places) == 1 else ''
    if info['title']:
        # 열려 있는 그 제목 창이 이 방의 창인지는 창 안 글로 대조한다(kakao-stage-ui.js prep): 최근 글자 글 가운데
        # 제목이 같은 다른 방에는 없는 글을 고른다(다른 방이 없으면 마지막 글). 그런 글이 없으면 창을 가릴 수 없다 — 부른 쪽이 보내지 않고 멈춘다
        recent = prof.q(key, f"SELECT coalesce(message,'') FROM NTChatMessage WHERE chatId={int(chat_id)} AND type IN (1, 26) "
                             f"AND coalesce(message,'') <> '' AND length(message) <= 500 AND logId<9223372036854775807 ORDER BY logId DESC LIMIT 20")
        for row in recent:
            text = str(row[0])
            if not any(prof.q(key, f"SELECT 1 FROM NTChatMessage WHERE chatId={cid} AND message={_sql_str(text)} LIMIT 1") for cid in twin_ids):
                info['last_text'] = text
                break
        if twin_ids:
            # 그런 글이 없거나(글자 글이 없는 방 — 2026-12-08 사람이 쓰는 계정 같은 이름 방 32개 중 7개) 창에 안 보일 때를 위해, 창에 보이는
            # 다른 표시로도 가린다. 제목이 같은 다른 방마다 다른 표시가 하나라도 있을 때만 쓴다(2026-12-08 사용자 요청)
            mine, recent = room_marks(prof, key, me, chat_id)
            others = {cid: room_marks(prof, key, me, cid)[0] for cid in sorted(twin_ids)}
            apart = {cid: marks_apart(recent, o) for cid, o in others.items()}
            if all(apart.values()):
                info['marks'] = {'room': mine, 'twins': list(others.values()), 'apart': {str(c): v for c, v in apart.items()}}
        info['twin_same_last'] = bool(twin_ids) and not info['last_text'] and not info['marks']
    # 「항상 위에 유지」(채팅 창 ⌘T) — 카톡이 방마다 chat.window.alwaysontop:<chatId>에 적는다(끄면 값 0). 켜진 방 창은 다른 앱 창 위(층 3)에 떠 있다
    aot = prof.q(key, f"SELECT boolValue FROM NTSetting WHERE key='chat.window.alwaysontop:{int(chat_id)}'")
    info['always_on_top'] = bool(aot and int(aot[0][0] or 0))
    return info


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def list_time_text(ts: int) -> str:
    """본창 목록 줄에 보이는 시각 글자. 오늘 글만 안다(「오전 8:08」·「오후 8:11」) — 지난 날짜 꼴은 확인하지 않아 ''."""
    lt = time.localtime(ts)
    now = time.localtime()
    if not ts or (lt.tm_year, lt.tm_yday) != (now.tm_year, now.tm_yday):
        return ''
    return f"{'오전' if lt.tm_hour < 12 else '오후'} {lt.tm_hour % 12 or 12}:{lt.tm_min:02d}"


MARK_RECENT = 30   # 방금 연 창에도 늘 들어 있는 최근 글 수(창 대화 표는 최근 50~60줄을 담는다 — 2026-12-08 실측 53~63줄)


def bubble_time_text(ts: int) -> str:
    """채팅 창 말풍선 옆 시각을 그 위 날짜 줄과 붙인 글자(「2026년 12월 8일 오후 8:37」) — kakao-stage-ui.js readMarks와 같은 꼴."""
    lt = time.localtime(ts)
    return f"{lt.tm_year}년 {lt.tm_mon}월 {lt.tm_mday}일 {'오전' if lt.tm_hour < 12 else '오후'} {lt.tm_hour % 12 or 12}:{lt.tm_min:02d}"


def room_marks(prof: Profile, key: str, me: int, chat_id: int, limit: int = 1000) -> tuple[dict[str, Any], dict[str, Any]]:
    """채팅 창에 보이는, 방을 가를 수 있는 표시의 DB 값을 (최근 limit개 글 기준, 최근 MARK_RECENT개 글 기준) 두 벌로 돌려준다.
    kind: 머리글 단추로 아는 방 종류 — open(오픈채팅: 「댓글」 단추), self(나와의 채팅: 「채팅방 서랍」), normal(그 밖 — 1:1은 「페이스톡」).
    members: 머리글 「대화상대 N명」(activeMembersCount, 나와의 채팅은 None). names: 말풍선 위 보낸 사람 이름(나를 뺀 글쓴이의 이름들).
    times: 말풍선 옆 시각과 그 위 날짜 줄(bubble_time_text). 2026-12-08 실측: 에이전트 계정 열린 창 4개의 시각 128개가 모두 DB 값과 같았다."""
    r = prof.q(key, f"SELECT type, coalesce(linkId,0), coalesce(activeMembersCount,0) FROM NTChatRoom WHERE chatId={int(chat_id)}")
    typ, link, members = (int(r[0][0]), int(r[0][1]), int(r[0][2])) if r else (0, 0, 0)
    kind = 'self' if typ == 5 else 'open' if link else 'normal'
    msgs = prof.q(key, f"SELECT authorId, sentAt FROM NTChatMessage WHERE chatId={int(chat_id)} AND logId<9223372036854775807 "
                       f"ORDER BY logId DESC LIMIT {int(limit)}")
    variants: dict[int, set[str]] = {}
    ids = {int(a) for a, _ in msgs if int(a) != me}
    if ids:
        for uid, *names in prof.q(key, "SELECT userId, coalesce(nickName,''), coalesce(friendNickName,''), coalesce(displayName,'') "
                                       f"FROM NTUser WHERE userId IN ({','.join(map(str, sorted(ids)))})"):
            variants.setdefault(int(uid), set()).update(nfc(n) for n in names if n)

    def pack(rows: list[list[Any]]) -> dict[str, Any]:
        authors = {int(a) for a, _ in rows if int(a) != me}
        return {'kind': kind, 'members': members if kind != 'self' and members > 0 else None,
                'names': sorted({n for a in authors for n in variants.get(a, ())}),
                'times': sorted({bubble_time_text(int(s)) for _, s in rows if s})}
    return pack(msgs), pack(msgs[:MARK_RECENT])


def marks_apart(mine_recent: dict[str, Any], other: dict[str, Any]) -> list[str]:
    """이 방 창에 보일 표시(최근 글 기준)가 제목이 같은 다른 방(전체 기준)과 다른 것들 — 비면 창 표시로는 못 가린다."""
    hit = []
    if mine_recent['kind'] != other['kind']:
        hit.append('kind')
    if mine_recent['members'] and other['members'] and mine_recent['members'] != other['members']:
        hit.append('members')
    if set(mine_recent['names']) - set(other['names']):
        hit.append('names')
    if set(mine_recent['times']) - set(other['times']):
        hit.append('times')
    return hit


def find_rooms(prof: Profile, key: str, me: int, word: str, limit: int = 20) -> list[dict[str, Any]]:
    """방 이름(오픈채팅 이름·방 이름·1:1 상대 이름)에 word가 든 방을 최근 순으로 찾는다."""
    w = "'%" + word.replace("'", "''") + "%'"
    rows = prof.q(key, "SELECT CAST(c.chatId AS TEXT) FROM NTChatRoom c LEFT JOIN NTOpenLink o ON o.linkId = c.linkId AND c.linkId > 0 "
                       "LEFT JOIN NTUser u ON u.userId = c.directChatMemberUserId AND c.directChatMemberUserId > 0 "
                       f"WHERE coalesce(o.linkName,'') LIKE {w} OR coalesce(c.chatName,'') LIKE {w} "
                       f"OR coalesce(u.nickName,'') LIKE {w} OR coalesce(u.friendNickName,'') LIKE {w} OR coalesce(u.displayName,'') LIKE {w} "
                       f"GROUP BY c.chatId ORDER BY max(coalesce(c.lastUpdatedAt,0)) DESC LIMIT {int(limit)}")
    return [room_info(prof, key, me, int(r[0])) for r in rows]


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '--rest':
        sys.exit('사용: kakao_engine.py --rest <프로필>')
    sys.exit(rest_main(sys.argv[2]))
