#!/usr/bin/env python3
"""입력기 조합 기록기 — 사용자가 지금 한글(또는 다른 입력기 글자)을 조합하는 중인지 상태 파일에 적는다.

왜(references/send-details.md §8-9, 2026-12-09 실측): 카톡 채팅 창의 「전송」을 누르면 카톡이 뒤에 있어도 그 순간 입력기를 카톡 입력칸에 잠깐
붙였다 뗀다(Araso 기록 `Activate Server` → 4~12ms 뒤 `Deactivate Server`, 「전송」 누름 6번 모두, 값 넣기·지우기·초점 옮기기만으로는 0번).
사용자가 다른 앱에서 단어를 조합하던 중이면 그 조합이 끊겨, 끊긴 뒤 친 글자가 영어로 들어갔다(10:18 「바뀌」 다음 「set」).
그래서 「전송」은 사용자가 조합 중이 아닐 때만 누른다(kakao-ax.js waitImeQuiet) — 조합 중인지는 나중에 물어볼 길이 없어 이 기록기가 적어 둔다.

하는 일: macOS 기록(`log stream`)에서 입력기 공통 틀(InputMethodKit)이 남기는 네 가지 줄만 받는다 — 조합 글자 넣음
(`Setting marked text`), 글 확정(`Inserting text`), 입력칸에 붙음·떨어짐(`Activate Server`·`Deactivate Server`).
마지막 줄이 「조합 글자 넣음」이면 조합 중, 나머지(확정·붙음·떨어짐 — 떨어질 때 입력기가 조합을 확정한다)면 조합 아님.
켤 때는 지난 30분 기록의 마지막 줄로 시작 상태를 정한다(30분 안에 줄이 없으면 조합 아님).
1초마다 살아 있다는 표시(beat)를 적는다.
안 하는 일: 친 글자·창 제목·화면을 읽지 않는다(기록 줄에도 글자는 없다). 입력을 만들지 않는다.

상태 파일(JSON, 환경변수 KAKAO_IME_STATE, 기본 ~/.cache/kakaocli-skill/ime.json):
  {"v": 1, "pid": …, "start": <켠 때>, "beat": <방금>, "composing": true|false, "t": <마지막 줄 시각>, "ev": "<그 줄>", "ime": "<입력기 이름>"}
실행: 로그인할 때 뜨게 LaunchAgent로 건다(references/send-details.md §8-9). 같은 상태 파일로 이미 하나 돌고 있으면 바로 끝난다(종료 코드 0).
기록 스트림이 끊기면 종료 코드 1로 끝난다(launchd가 다시 띄운다).
"""
from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any

EVENTS = ('Setting marked text', 'Inserting text', 'Activate Server', 'Deactivate Server')
PREDICATE = 'sender == "InputMethodKit" AND (' + ' OR '.join(f'eventMessage == "{e}"' for e in EVENTS) + ')'
BEAT = 1.0
LOOK_BACK = '30m'


def state_path() -> str:
    return os.path.expanduser(os.environ.get('KAKAO_IME_STATE') or '~/.cache/kakaocli-skill/ime.json')


def parse(line: str) -> dict[str, Any] | None:
    """`log --style ndjson` 한 줄 → {t, ev, ime}. 네 가지 줄이 아니면 None."""
    try:
        d = json.loads(line)
    except ValueError:
        return None
    ev = d.get('eventMessage') if isinstance(d, dict) else None
    if ev not in EVENTS:
        return None
    try:
        t = datetime.strptime(str(d.get('timestamp')), '%Y-%m-%d %H:%M:%S.%f%z').timestamp()
    except ValueError:
        t = time.time()
    return {'t': t, 'ev': ev, 'ime': os.path.basename(str(d.get('processImagePath') or ''))}


def composing_after(ev: str) -> bool:
    return ev == 'Setting marked text'


class Recorder:
    def __init__(self, path: str) -> None:
        self.path = path
        self.lock = threading.Lock()
        self.state: dict[str, Any] = {'v': 1, 'pid': os.getpid(), 'start': time.time(), 'beat': 0.0,
                                      'composing': False, 't': 0.0, 'ev': '', 'ime': ''}

    def take(self, rec: dict[str, Any]) -> None:
        with self.lock:
            if rec['t'] < self.state['t']:
                return
            self.state.update(t=rec['t'], ev=rec['ev'], ime=rec['ime'], composing=composing_after(rec['ev']))
            self._write()

    def beat(self) -> None:
        with self.lock:
            self._write()

    def _write(self) -> None:
        self.state['beat'] = time.time()
        tmp = f'{self.path}.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(self.state, fh, ensure_ascii=False)
        os.replace(tmp, self.path)


def last_known() -> dict[str, Any] | None:
    """지난 LOOK_BACK 동안의 마지막 줄. 못 읽거나 없으면 None."""
    try:
        out = subprocess.run(['log', 'show', '--last', LOOK_BACK, '--style', 'ndjson', '--predicate', PREDICATE],
                             capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    last = None
    for line in out.splitlines():
        rec = parse(line)
        if rec and (last is None or rec['t'] >= last['t']):
            last = rec
    return last


def main() -> int:
    path = state_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lock = open(path + '.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(f'ALREADY_RUNNING {path}')
        return 0
    rec = Recorder(path)
    stream = subprocess.Popen(['log', 'stream', '--style', 'ndjson', '--predicate', PREDICATE],
                              stdout=subprocess.PIPE, text=True)
    start = last_known()
    if start:
        rec.take(start)
    rec.beat()

    def beats() -> None:
        while stream.poll() is None:
            time.sleep(BEAT)
            rec.beat()

    threading.Thread(target=beats, daemon=True).start()
    assert stream.stdout is not None
    for line in stream.stdout:
        got = parse(line)
        if got:
            rec.take(got)
    print(f'STREAM_ENDED code={stream.wait()}', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
