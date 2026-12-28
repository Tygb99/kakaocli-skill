"""카카오톡 계정 찾기 — 기기 UUID, DB 파일, user ID, 열쇠를 이 맥에서 읽거나 계산한다. 따로 까는 것이 없다.

명령은 없다. kakao_db.py의 `setup`이 부른다. 열쇠·user ID·기기 UUID는 어디에도 출력하지 않고 다른 프로그램의 인자로도 넘기지 않는다
(인자는 실행되는 동안 ps·pgrep -f·활동 모니터에 보인다).

출처: kakaocli(MIT, Copyright (c) 2026 Silver Flight Group, LLC, https://github.com/silver-flight-group/kakaocli)
  secure_key·database_name  Sources/KakaoCore/Database/KeyDerivation.swift를 파이썬으로 옮긴 것
                            (원 구현은 https://gist.github.com/blluv/8418e3ef4f4aa86004657ea524f2de14 기반)
  device_uuid·db_files·account_hashes·recover_user_ids  DeviceInfo.swift의 방식을 다시 짠 것
라이선스 전문은 THIRD_PARTY_NOTICES.md.
"""
import base64
import glob
import hashlib
import multiprocessing as mp
import os
import plistlib
import re
import subprocess
from typing import Iterator

LIBRARY = '~/Library/Containers/com.kakao.KakaoTalkMac/Data/Library'
EMPTY_ACCOUNT = hashlib.sha512(b'0').digest()   # 로그인하지 않은 빈 계정의 해시
CHUNK = 2_000_000


def device_uuid() -> str:
    out = subprocess.run(['/usr/sbin/ioreg', '-rd1', '-c', 'IOPlatformExpertDevice'],
                         capture_output=True, text=True, timeout=30).stdout
    m = re.search(r'"IOPlatformUUID" = "([0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12})"', out)
    if not m:
        raise RuntimeError('기기 UUID를 못 읽었다(ioreg)')
    return m.group(1)


def db_files() -> list:
    """카톡 DB 파일 경로들. 지금 쓰는 계정이 맨 앞이다(가장 최근에 바뀐 순 — 새 글은 먼저 -wal 파일에 쌓인다)."""
    folder = os.path.expanduser(f'{LIBRARY}/Application Support/com.kakao.KakaoTalkMac')
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        raise RuntimeError('카카오톡 자료 폴더가 없다 — 맥 카카오톡을 깔고 로그인한 뒤 다시 한다') from None
    except PermissionError:
        raise RuntimeError('카카오톡 자료 폴더를 읽을 권한이 없다 — 시스템 설정 > 개인정보 보호 및 보안 > 전체 디스크 접근 권한'
                           '(macOS 12는 시스템 환경설정 > 보안 및 개인 정보 보호)에서 이 명령을 돌리는 앱을 켜고, 그 앱을 껐다 켠다') from None
    paths = [os.path.join(folder, n) for n in names if re.fullmatch(r'[0-9a-f]{78}(\.db)?', n)]
    if not paths:
        raise RuntimeError('카카오톡 DB 파일이 없다 — 맥 카카오톡에 로그인한 뒤 다시 한다')
    return sorted(paths, key=lambda p: max(os.path.getmtime(f) for f in (p, p + '-wal') if os.path.exists(f)), reverse=True)


def account_hashes() -> list:
    """이 맥에서 로그인한 계정들의 sha512(user ID). 카톡 설정 plist의 DESIGNATEDFRIENDSREVISION:<해시> 키에 있다."""
    found = set()
    for path in glob.glob(os.path.expanduser(f'{LIBRARY}/Preferences/com.kakao.KakaoTalkMac*.plist')):
        with open(path, 'rb') as fh:
            keys = plistlib.load(fh)
        found |= {bytes.fromhex(m.group(1)) for m in (re.fullmatch(r'DESIGNATEDFRIENDSREVISION:([0-9a-f]{128})', k) for k in keys) if m}
    return sorted(found - {EMPTY_ACCOUNT})


def _hashed_uuid(uuid: str) -> str:
    data = uuid.encode()
    return base64.b64encode(hashlib.sha1(data).digest() + hashlib.sha256(data).digest()).decode()


def _pbkdf2(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100_000, dklen=128).hex()


def secure_key(uuid: str, user_id: int) -> str:
    parts = ['A', _hashed_uuid(uuid), '|', 'F', uuid[:5], 'H', str(user_id), '|', uuid[7:]]
    return _pbkdf2('F'.join(parts)[::-1], uuid[int(len(uuid) * 0.3):])   # Swift의 Int()는 버림이라 36자면 10부터


def database_name(uuid: str, user_id: int) -> str:
    """그 계정의 DB 파일 이름(확장자 빼고). 찾은 user ID가 맞는지 이 이름으로 확인한다."""
    parts = ['.', 'F', str(user_id), 'A', 'F', uuid[::-1], '.', '|']
    return _pbkdf2('.'.join(parts), _hashed_uuid(uuid)[::-1])[28:106]


_targets: frozenset = frozenset()


def _init(targets: frozenset) -> None:
    global _targets
    _targets = targets


def _scan(bounds: tuple) -> list:
    sha512, targets = hashlib.sha512, _targets
    return [i for i in range(*bounds) if sha512(b'%d' % i).digest() in targets]


def recover_user_ids(hashes: list, limit: int) -> Iterator[int]:
    """해시의 원본 숫자를 0부터 limit까지 코어 수만큼 나눠 찾는다. 찾는 대로 하나씩 낸다."""
    ranges = ((lo, min(lo + CHUNK, limit)) for lo in range(0, limit, CHUNK))
    with mp.Pool(initializer=_init, initargs=(frozenset(hashes),)) as pool:
        for hits in pool.imap_unordered(_scan, ranges):
            yield from hits


def find_user_id(uuid: str, db_file: str, hashes: list, limit: int) -> int:
    """db_file을 만든 계정의 user ID. limit까지 없으면 0."""
    name = os.path.basename(db_file)[:78]
    return next((uid for uid in recover_user_ids(hashes, limit) if database_name(uuid, uid) == name), 0)
