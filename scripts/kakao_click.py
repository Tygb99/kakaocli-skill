#!/usr/bin/env python3
"""지금 뒤에 있는 앱이 창을 앞으로 내면 그 창이 사용자가 보던 창 위로 가는가 — 마지막 마우스 누름이 화면 키보드 판(또는 Dock) 위였는가로 답한다.

화면 키보드 설정(osk)을 켰을 때만 쓴다. 보통 키보드를 쓰면 이 파일이 없어도 된다.

근거(references/onscreen-keyboard.md, 2026-12-08 실측): 손쉬운 사용 화면 키보드로 입력하는 맥에서, 사용자의 마지막 왼쪽 누름이 화면 키보드 판 위였으면
뒤 앱의 새 창·시트·숨겼다 보이기가 앞 앱 창 위로 가고, 보통 창이었으면 바로 아래까지만 간다. 시간이 지나도 그대로이고 보통 창을 한 번
누르면 바뀐다. Dock과 스크린샷 도구의 판을 누른 뒤에도 위로 갔다(12-08, 한 번씩) — 앱을 앞으로 가져오지 않는 떠 있는 판을
누른 뒤가 그런 것으로 보인다(기록기가 있어야 안다). 이 답은 틀릴 수 있으므로 부른 쪽은 창을 낸 뒤에 실제로 가렸는지를 따로
확인한다(kakao-send.py cover).

세 가지를 본다:
  기록 — 누름 기록기(kakao-click-watch.swift)의 상태 파일. 기록기가 살아 있고(beat) 적힌 누름이 지금의 마지막 누름과 같은 때일 때만 믿는다.
  짐작 — 화면 키보드로 글자를 누르면 마우스 누름과 키 누름이 같은 때에 찍힌다. 둘이 PAIR초 안이면 화면 키보드 누름으로 본다.
         2026-12-08 표본 160개: 판 위 134개 중 127개를 맞히고(글자가 안 찍히는 누름 7개는 놓침) 보통 창 26개는 모두 맞혔다.
         기록기가 없거나 그 누름을 놓쳤을 때를 받치고, 기록기가 판을 못 알아볼 때(판의 층이 바뀌는 등)에 대비해 늘 같이 본다.
  포인터 — 지금 포인터가 판 위에 있으면 곧 누를 것으로 본다(OSK_HOVER, 기록기가 살아 있을 때만).

사용: python3 kakao_click.py [--until <epoch 초>]   → 한 줄 JSON {"risky", "why", "src", "click", "key"}
  --until: 위로 가는 때면 아래로 갈 때까지 그 시각까지 기다려 본 뒤 답한다(답장 메뉴를 띄우기 바로 앞 — kakao-ax.js awaitLow)
  why: OSK_CLICK(마지막 누름이 화면 키보드 판 위) | PANEL_CLICK(마지막 누름을 받은 창이 Dock·스크린샷 도구 같은 떠 있는 판) |
       OSK_HOVER(포인터가 화면 키보드 판 위) |
       UNKNOWN(누름·키 시각을 못 잼 — 위로 간다고 본다) | ""(아래로 간다)
  src: rec(기록기가 그 누름을 적어 두었다) | guess(짐작만)
  through: PANEL_CLICK인데 누름을 실제로 받은 것은 다른 앱이다. Dock이 화면 전체를 덮는 창을 띄워 둔 동안에는 보통 창을 눌러도 맨 위 창이
    Dock으로 적힌다(2026-12-22~25 기록에서 다른 앱이 받은 누름의 절반쯤). 이 누름 뒤에 창을 앞으로 낸 34번은 한 번도 위로 가지 않았다
    (2026-12-19~24 누름 기록과 창 순서 기록 대조). 그래서 사람이 안 쓰는 계정(환경변수 KAKAO_AGENT_ONLY=1)은 보통 창 누름으로 본다.
    사람이 쓰는 계정은 예전처럼 PANEL_CLICK이다.
  click·key: 마지막 왼쪽 누름·키 누름 뒤 초. 키 내용과 누른 자리의 화면은 읽지 않는다.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from typing import Any

LEFT_DOWN, KEY_DOWN = 1, 10   # CGEventType
BEAT_STALE = 3.0              # 기록기는 1초마다 beat를 적는다 — 이보다 낡으면 죽은 것으로 본다
SAME_CLICK = 0.6              # 적힌 누름 시각과 지금 잰 마지막 누름 시각이 이 안이면 같은 누름이다
PAIR = 0.3                    # 표본에서 화면 키보드 글자 누름은 키와 누름의 차가 0.0초였다(0.1초 단위)


class _Point(ctypes.Structure):
    _fields_ = [('x', ctypes.c_double), ('y', ctypes.c_double)]


_cg: Any = None
_cf: Any = None


def _libs() -> tuple[Any, Any]:
    global _cg, _cf
    if _cg is None:
        cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        cg.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
        cg.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        cg.CGEventCreate.restype = ctypes.c_void_p
        cg.CGEventCreate.argtypes = [ctypes.c_void_p]
        cg.CGEventGetLocation.restype = _Point
        cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _cg, _cf = cg, cf
    return _cg, _cf


def idle(kind: int) -> float | None:
    """그 종류의 마지막 입력 뒤 지난 초(0 = 로그인 세션 전체). 못 재면 None."""
    try:
        return float(_libs()[0].CGEventSourceSecondsSinceLastEventType(0, kind))
    except (OSError, AttributeError):
        return None


def pointer() -> tuple[float, float] | None:
    """포인터 자리(화면 왼쪽 위 기준 — 창 목록의 자리와 같은 좌표). 못 읽으면 None."""
    try:
        cg, cf = _libs()
        ev = cg.CGEventCreate(None)
        if not ev:
            return None
        p = cg.CGEventGetLocation(ev)
        cf.CFRelease(ev)
        return p.x, p.y
    except (OSError, AttributeError):
        return None


def state_path() -> str:
    return os.path.expanduser(os.environ.get('KAKAO_CLICK_STATE') or '~/.cache/kakaocli-skill/last-click.json')


def read_state() -> dict[str, Any]:
    try:
        with open(state_path(), encoding='utf-8') as fh:
            st = json.load(fh)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def raise_risk() -> dict[str, Any]:
    """지금 창을 앞으로 내면 보던 창 위로 가는가."""
    click, key = idle(LEFT_DOWN), idle(KEY_DOWN)
    out: dict[str, Any] = {'risky': False, 'why': '', 'src': 'guess', 'click': None, 'key': None}
    if click is None or key is None:
        return {**out, 'risky': True, 'why': 'UNKNOWN'}
    out.update(click=round(click, 1), key=round(key, 1))
    now = time.time()
    st = read_state()
    alive = now - float(st.get('beat') or 0) <= BEAT_STALE
    rec = st.get('click') if alive else None
    rec = rec if isinstance(rec, dict) else {}
    known = bool(rec) and abs((now - click) - float(rec.get('t') or 0)) <= SAME_CLICK
    if known:
        out['src'] = 'rec'
    if (known and rec.get('osk')) or abs(key - click) <= PAIR:
        return {**out, 'risky': True, 'why': 'OSK_CLICK'}
    if known and (rec.get('panel') or rec.get('dock')):
        through = not rec.get('panel') and rec.get('recv') not in (None, '', 'Dock')
        if not through or os.environ.get('KAKAO_AGENT_ONLY') != '1':
            return {**out, 'risky': True, 'why': 'PANEL_CLICK', 'through': through}
    if known and rec.get('recv') is None and float(rec.get('layer') or 0) > 0 and os.environ.get('KAKAO_AGENT_ONLY') == '1':
        # 메뉴 막대처럼 층이 높은 창을 눌렀는데 받은 앱을 못 읽었다. 새 창은 마지막으로 누른 창 바로 아래에 놓인다(2026-12-25 창 관리자 기록)
        return {**out, 'risky': True, 'why': 'PANEL_CLICK', 'through': False}
    if alive:
        at = pointer()
        if at and any(x <= at[0] < x + w and y <= at[1] < y + h for x, y, w, h in st.get('panels') or []):
            return {**out, 'risky': True, 'why': 'OSK_HOVER'}
    return out


if __name__ == '__main__':
    until = float(sys.argv[2]) if sys.argv[1:2] == ['--until'] else 0.0
    risk = raise_risk()
    while risk['risky'] and time.time() < until:
        time.sleep(0.25)
        risk = raise_risk()
    print(json.dumps(risk, ensure_ascii=False))
