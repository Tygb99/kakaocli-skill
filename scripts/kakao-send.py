#!/usr/bin/env python3
"""카카오톡 채팅 창에 글·사진·파일·답장·멘션을 보내고, 카톡 로컬 DB에서 내 메시지로 전송을 확인한다. 보내기는 이 파일 하나로 한다.

사용: kakao-send.py [--profile <이름>] --chat-id <CHAT_ID> [--window <창 제목>] [--file <글.txt>] [--photo <사진>]... [--attach <파일>]...
                    [--reply-to <원글 logId> [--reply-fallback]] [--mention <이름>]... [--mention-user <USER_ID>]...
                    [--again] [--keep-open] [--no-open] [--me <내 USER_ID>] (--send | --dry-run)
      kakao-send.py [--profile <이름>] --chat-id <CHAT_ID> --open-only          창만 연다
      kakao-send.py [--profile <이름>] --chat-id <CHAT_ID> --notice             그 방의 공지(톡게시판)를 읽어 찍는다 — 시킬 때만
      kakao-send.py [--profile <이름>] --find <말>                               방 찾기(DB만 읽는다)
  --profile   : 계정 설정 이름(kakao_engine.py 머리말 — 한 맥에서 카톡 앱을 둘 쓸 때 고른다). 없으면 환경변수 KAKAO_PROFILE,
                그것도 없으면 예전처럼 KAKAO_BUNDLE_ID·KAKAO_PID·KAKAO_DB_KEY·KAKAO_DB_PATH·KAKAO_USER_ID·KAKAO_ENV_FILE.
  --send      : 실제로 보낸다. --send도 --dry-run도 없으면 미리보기만 한다(보낼 곳·글·파일을 찍고 종료 코드 2, 카톡을 건드리지 않음).
  --dry-run   : 글은 입력칸에 넣었다 지우고, 사진·파일은 확인 시트(「N개 전송」)까지 가서 취소하고, 답장은 열어 글을 넣었다가
                비우고 닫는다. 보내지 않는다. 답장·멘션 dry-run은 끝나고 DB에 내 새 글이 생겼는지 다시 본다(FAIL LEAKED).
  --window    : 채팅 창 제목(방 이름, 1:1은 상대 이름, 나와의 채팅은 내 이름). 없으면 --chat-id 방의 제목을 DB에서 읽는다.
                내 오픈프로필로 온 1:1은 본창의 내 프로필 줄 → 대화 목록 창 → 상대 줄 순서로 연다(DB로 알아낸다).
  창이 닫혀 있으면 본창 채팅 목록에서 그 방을 한 번 연다(kakao-open-ui.js). 열면 그 방의 안 읽은 글이 읽음 처리된다.
  이번에 연 창은 보낸 뒤 닫는다(프로필 keep_open이나 --keep-open이면 둔다). 원래 열려 있던 창은 닫지 않는다. --no-open이면 열지 않고 FAIL WINDOW_NOT_OPEN.
  --open-only : 창만 열고 아무것도 보내지 않는다(닫지도 않는다). 끝 줄 OPEN_OK <제목> <OPENED|ALREADY_OPEN>.
  --open-hint : 목록에 같은 이름의 방이 여럿일 때 줄 미리보기 글에 든 말로 하나를 고른다.
  --file      : 보낼 글이 든 텍스트 파일.
  --photo     : 보낼 사진(여러 번 쓸 수 있다, --image도 같은 뜻). DB에서 type 2(사진)·27(여러 장)로 확인한다.
  --attach    : 보낼 파일(여러 번 쓸 수 있다). DB에서 type 18(파일)로 확인한다. 동영상(mp4·mov·m4v)은 그 계정의
                「동영상 전송 시 원본으로 보내기」(NTSetting send_useoriginalvideo)가 켜져 있으면 파일(18), 꺼져 있으면
                동영상(3)으로 들어간다 — 보내기 전에 VIDEO 줄로 알린다.
                글·사진·파일은 적은 순서대로 보낸다. 이어진 사진은 한 번에 골라 「사진 N장」 묶음(type 27),
                이어진 파일은 한 번에 골라 「N개 전송」 한 번(파일마다 글 하나씩 들어온다).
                빈 파일(0바이트)은 카톡이 「전송 불가」로 빼므로 화면 전에 FAIL EMPTY_FILE.
  --reply-to  : 그 logId 글에 「답장」(1:1·일반방) 또는 「댓글」(오픈채팅)으로 --file 글을 보낸다(kakao-reply-ui.js).
                원글은 DB에서 내용·작성자를 읽어 화면 말풍선과 맞춘다 — 글자 글과 사진·동영상·파일.
                표에 없으면 돋보기(대화 내 검색)로 그 글(또는 그 방에 하나뿐인 옆 글)을 찾아 그 근처를 불러온다.
                같은 내용 글이 둘 이상이거나 사진·파일이면 DB 앞뒤 글 5개씩을 표의 앞뒤 말풍선과 맞춰 자리를 정한다(하나로 안 정해지면 멈춤).
                판정: 새 글이 type 26 + attachment.src_logId=원글, 또는 scope 3 + threadId=원글이면 REPLY_OK.
                원글이 오픈채팅 스레드 댓글(scope 3)이면 새 글이 그 스레드 뿌리 threadId로 들어가도 REPLY_OK로 본다.
                보통 글로 나갔으면 FAIL REPLY_NOT_LINKED(다시 보내지 않는다).
  --reply-fallback : 답장을 못 붙이면(원글이 화면에 없음·인용 불일치·메뉴 없음 등) 답장을 닫고 입력칸 0자·내 새 글 0개를
                확인한 뒤 같은 글을 답장 없이 보낸다. REPLY_FALLBACK <이유> 줄이 찍히고 끝 줄은 「SENT_OK … REPLY_FALLBACK=<이유>」.
                없으면 FAIL로 멈춘다.
  --mention   : --file 글 맨 앞에 진짜 멘션을 붙인다(여러 번 쓸 수 있다, kakao-mention-ui.js). 이름은 그 방에 보이는 이름 그대로.
                같은 이름이 둘 이상이거나 없으면 FAIL MENTION_AMBIGUOUS·MENTION_NOT_FOUND. 전송 뒤 DB attachment.mentions를 본다.
                --reply-to와 같이 쓰면 답장 열기 → 멘션 칩 → 글 순서.
                --reply-to·--mention은 --file 하나와만 쓴다(사진·파일과 섞지 않는다).
  --again     : 이 방에 이 도구로 마지막에 보낸 글과 글자까지 같아도 일부러 또 보낸다(없으면 SEND_DUPLICATE, 종료 코드 3).
  --raise-wait: 화면 키보드 설정(프로필 osk, 또는 KAKAO_OSK=1)을 켰을 때만 쓴다. 창을 앞으로 내는 일(채팅 창 열기·사진과 파일 시트·답장 메뉴·멘션·공지 창·숨겨진 앱 보이기) 앞에서, 사용자의 마지막 누름이
                화면 키보드 판 위면(그때는 뒤 앱의 창이 보던 창 위로 간다 — kakao_click.py) 보통 창을 누를 때까지 이 초(기본 10,
                에이전트 전용 계정 45, 그 계정의 사진·파일은 180 — kakao_engine.AGENT_RAISE_WAIT_SEC·ATTACH_RAISE_WAIT_SEC,
                한 번 실행을 통틀어)만 기다려 본다. 180초 기다림은 보내기 잠금 밖이라 그동안 다른 글은 나간다. 급한 사진은 이 값을 줄여 부른다. 위험이 남고 입력 중이면 키·화면 키보드 누름이 4초 멎기를 추가로 최대 5초
                기다린 뒤 진행한다(RAISE_RISK 줄). 창이 보던 창을 가리면 조작이
                끝나는 즉시 카톡을 숨긴다(COVER_HIDDEN 줄). 사람이 쓰는 계정은 숨긴 채 두고, 에이전트 전용 계정은
                뒤에 놓일 때를 골라 다시 보인다(kakao_engine.py rest_loop). 창은 닫지 않는다.
                이미 뒤에 열려 있는 창에 글을 보내는 일은 창을 앞으로 내지 않아 기다리지 않는다.
  --quiet-gate: 사용자가 대상 카톡을 직접 쓰는 중에 다른 방 창을 여는 일(FRONT_OPEN)은 마지막 키 입력 뒤 이 초(기본 15)가 지났을 때만
                한다 — 열기가 잠깐 초점을 가져가 치던 글이 엉뚱한 곳으로 갈 수 있다. --quiet-wait초(기본 120)까지 기다리고,
                그래도 키 입력이 이어지면 FAIL QUIET_TIMEOUT. 창이 보던 창 위로 가느냐와는 상관없다(그것은 --raise-wait).
  --front-wait: 대상 카톡이 맨 앞 앱이고 지금 보내면 사용자를 방해하는 경우(위 FRONT_SAFE가 아닌 경우) 이 초만큼 기다린다(기본 20).
                끝까지 앞이면 FAIL APP_IS_FRONT — 쓰는 중인 앱에서 창을 열면 치던 글이 다른 방으로 갈 수 있다.
  --ime-wait  : 글·답장·멘션의 「전송」(멘션은 키도)은 사용자가 다른 앱에서 글자를 조합하는 중이 아닐 때만 누른다 — 누르는
                순간 카톡이 입력기를 잠깐 카톡 입력칸에 붙여 그 조합이 끊긴다(SKILL.md §8-9). 한 번에 이 초(기본 90)까지 기다리고,
                못 기다리면 IME_BUSY로 다시 해 본다(모두 IME_TRIES번). 그래도 조합 중이면 FAIL IME_BUSY(보내지 않는다).
  --bundle-id·--pid : 프로필 없이 대상 앱을 직접 고를 때. --pid의 번들 ID가 다르면 UI 스크립트가 WRONG_APP으로 멈춘다.
  --me        : 내 user id. 없으면 프로필·환경변수의 값. 전송 확인·답장 원글 확인·새 글 검사에 쓴다.
카톡 창이 보던 창을 가리는 시간을 줄인다(kakao-stage-ui.js 머리말에 실측): 카톡을 앞으로 띄우지 않고, 클립보드를 쓰지 않고,
  다른 앱 창을 건드리지 않고, 창을 옮기거나 최소화하지 않는다. 뒤 앱이 창을 앞으로 내면(새 창·시트·메뉴·숨겼다 보이기) 그 창은
  사용자의 마지막 누름이 보통 창이었으면 보던 창 바로 아래에, 화면 키보드 판 위였으면 보던 창 위에 놓인다. 위에 놓일 때는 잠깐
  기다려 보고(--raise-wait) 그래도 진행하되, 가리면 조작이 끝나는 즉시 카톡을 숨긴다. 숨겨져 있던 카톡은 보낼 때만
  잠깐 보이고 끝나면 다시 숨긴다 — 다시 보인 창은 맨 앞 앱 창 바로 아래에 놓여, 맨 앞이 작은 창이면 보던 다른 창을 덮고, 다른 앱의 창을
  맨 뒤로 보내는 길은 없다. 사람이 직접 쓰지 않는 계정(프로필 agent_only)은 가렸을 때만 숨기고 평소에는 뒤에 보이는 채로 둔다.
  이 계정은 열린 방에 글 넣기를 숨긴 채로 한다(HIDDEN_SEND) — 방을 열자마자 가리면 숨기고 글을 넣는다. 숨긴 채 창을 못 찾으면
  누르기 전에 멈춘 것이라 보이게 한 뒤 한 번 다시 한다. 시트·메뉴를 쓰는 일은 보이는 채로 하고 「전송」이 처리되는 즉시 숨긴다.
  이미 열려 있는 채팅 창에 글을 넣고 보내는 일과 창 닫기는 창을 앞으로 내지 않는다.
  답장의 말풍선 메뉴는 그 창을 잠깐 위로 올린다 — 마지막 누름이 보통 창이면 메뉴를 고른 직후 카톡을 숨겼다 보여 다시 내린다.
  끝 줄 앞의 STAGE 줄이 정리 결과다(CLEAR·LOWERED, 가려서 숨겨 두었으면 HIDDEN_COVERED, 숨겨져 있던 앱을 다시 숨겼으면 REHIDDEN).
  대상 카톡이 꺼져 있으면 뒤에서 켠다(사람이 쓰는 계정은 숨긴 채. 프로필에 app이 있을 때, --no-launch면 켜지 않는다).
  대상 카톡이 맨 앞 앱이면(사용자가 그 카톡을 쓰는 중) 다른 방에는 글만 넣는다(FRONT_SAFE). 그 방 창이 닫혀 있으면 키 입력이
  멎었을 때 열고, 연 뒤 사용자가 쓰던 창과 입력칸으로 초점을 돌려놓은 것을 확인한 뒤에만 보낸다(FRONT_OPEN, 못 돌리면
  FAIL FRONT_REFOCUS). 쓰던 창은 창 열기 스크립트가 초점을 가져가기 직전에 읽는다 — 기다리는 동안 사용자가 창을 옮겨도 옛 창으로
  끌고 가지 않게. 사용자가 쓰는 그 방이거나 본창을 쓰는 중이거나 사진·파일·답장·멘션이면 --front-wait초 기다렸다가 그래도 쓰는
  중이면 FAIL APP_IS_FRONT(보내지 않는다).
같은 앱에는 한 번에 하나만 보낸다(잠금 파일). 30초 넘게 앞 전송이 안 끝나면 FAIL SEND_BUSY(자동 재전송 없음).
사진·파일은 채팅 창의 「파일전송」 단추로 보낸다(kakao-attach-ui.js). 파일전송은 ~/Downloads 아래 파일만 받으므로 다른 곳의 파일은
~/Downloads에 같은 이름으로 잠깐 복사하고 끝나면 지운다. 같은 이름의 다른 파일이 있으면 덮지 않고 멈춘다(STAGE_CONFLICT).
--paste는 예전 호출용 별칭이다(같은 「파일전송」 길).
글은 보낸 뒤 DB에 남은 글 전체를 파일과 글자 대조해 CONTENT SAME을 찍고, DB 글로 SENT <logId> len=… sha=… first="…" 줄을 남긴다
(다르면 FAIL CONTENT_MISMATCH). 파일이 낡은 글이면 낡은 글이 SAME으로 나간다 — 보낼 글은 보내기 직전에 새로 쓰고 미리보기로 확인한다.
창 이름이 --chat-id 방과 달라 다른 방으로 나갔으면 FAIL WRONG_ROOM chat=<실제 방>(다시 보내지 않는다).
프로필에 send_guard(보내기 검사 파일, kakao_engine.py 머리말)가 있으면 미리보기·--dry-run·--send 전에 그 검사를 부르고, 막으면 카톡을 건드리지 않고
  BLOCKED_<까닭> 줄로 멈춘다(--open-only·--notice·--find는 보내기가 아니라 검사하지 않는다).
끝 줄: SENT_OK <KST> | REPLY_OK logId=… to=… | DRYRUN_OK | OPEN_OK … | NOTICE_OK … | FOUND <n> | PREVIEW_ONLY | SEND_DUPLICATE … | BLOCKED_<까닭> | FAIL <단계>
종료 코드: 0 성공, 1 실패, 2 미리보기, 3 같은 글 또 보내기 막음, 4 보내기 검사(send_guard)가 막음.
모듈로: run([...인자]) → 종료 코드, 낸 줄은 OUT.  send(chat_id, text, ...) → (성공 여부, 줄 목록).
권한: 손쉬운 사용(이 파일을 띄우는 터미널·프로그램 — 화면 스크립트가 접근성으로 카톡에 직접 묻는다, 없으면 NO_AX_PERMISSION), 전체 디스크 접근(DB 확인).
"""
from __future__ import annotations

import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kakao_engine as E  # noqa: E402

DOWNLOADS = os.path.expanduser('~/Downloads')
TYPES = {'photo': (2, 27), 'attach': (18,)}
VIDEO_EXT = ('.mp4', '.mov', '.m4v')
PENDING = 9223372036854775807  # 보내는 중인 글의 임시 logId(INT64 최대) — 확인할 때 뺀다
# 넣기가 실패한 뒤 입력칸에 우리 글이 남을 수 있고, 실제로는 나갔을 수도 있는 단계 — 지우고 입력칸 0자를 확인한 뒤 DB를 본다
DIRTY_STEPS = ('VALUE_MISMATCH', 'LOST_AFTER_SET', 'AX_ERROR', 'UI_ERROR', 'NO_SEND_BUTTON', 'UI_TIMEOUT', 'IME_BUSY')
IME_TRIES = 4   # 「전송」 앞에서 사용자의 조합이 끝나기를 기다리는 횟수(한 번에 --ime-wait초)


def same_text(got: object, want: str) -> bool:
    n = lambda s: str(s).replace('\r\n', '\n').replace('\r', '\n').strip()  # noqa: E731
    return n(got) == n(want)


prof: E.Profile
cli_mode = False
OUT: list[str] = []
OPENED: set[str] = set()   # 이번 실행에서 연 창 제목. ''는 오픈프로필 대화 목록 창
_held: list[str] = []
# 글을 숨긴 채 넣다가 「전송」을 누르기 전에 멈춘 단계 — 나간 것이 없어 보이게 한 뒤 다시 해도 두 번 나가지 않는다
UNSENT_STEPS = ('WINDOW_NOT_OPEN', 'LOST_AFTER_SET', 'VALUE_MISMATCH', 'NO_SEND_BUTTON', 'SEND_BUTTON_OFF')
# 이번 실행의 창 가림 상태: low_until(잠깐 기다림이 끝나는 때), raised(창을 앞으로 내는 일을 했다), risky(그때 창이 보던 창 위로
# 갈 수 있었다), ducked(카톡이 숨겨진 채다 — 보던 창을 가려 숨겼거나, 숨겨져 있던 것을 그대로 두고 글을 넣는다), hid(이번 실행이 가려서 숨겼다),
# before(창을 앞으로 내기 전 카톡이 가리던 창 수 「<covered>,<spill>」 — 화면 스크립트에 KAKAO_COVER_BEFORE로 준다)
RUN: dict[str, Any] = {}
RAISE_WHY = {'OSK_CLICK': '마지막 누름이 화면 키보드 판 위였다', 'PANEL_CLICK': '마지막 누름이 Dock 같은 떠 있는 판 위였다', 'OSK_HOVER': '포인터가 화면 키보드 판 위에 있다',
             'UNKNOWN': '마지막 누름을 재지 못했다'}


def emit(*parts: object) -> None:
    """줄을 OUT에 쌓는다. 명령으로 돌 때는 한 줄 늦게 찍는다 — 끝 줄(판정) 앞에 STAGE 줄을 끼워 넣을 수 있게."""
    for line in ' '.join(str(p) for p in parts).split('\n'):
        OUT.append(line)
        if cli_mode:
            if _held:
                print(_held.pop(), flush=True)
            _held.append(line)


def flush_held(*before_last: str) -> None:
    for line in before_last:
        OUT.insert(max(len(OUT) - 1, 0), line)
        if cli_mode:
            print(line, flush=True)
    if cli_mode and _held:
        print(_held.pop(), flush=True)


def Q(key: str, sql: str) -> list[list[Any]]:
    return prof.q(key, sql)


osa = E.osa


def ime_wait() -> float:
    return float(os.environ.get('KAKAO_IME_WAIT') or 90)


def ime_retry(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """「전송」을 누르는 화면 스크립트가 사용자의 조합이 끝나기를 못 기다렸으면(IME_BUSY) 모두 IME_TRIES번까지 다시 부른다.
    글·멘션 스크립트는 누르기 전에 멈췄으므로 다시 불러도 두 번 나가지 않는다. 다시 부른 횟수는 imeTries."""
    res = call()
    tries = 1
    while res.get('step') == 'IME_BUSY' and tries < IME_TRIES:
        res = call()
        tries += 1
    return {**res, 'imeTries': tries} if tries > 1 else res


def ui(title: str, path: str, mode: str) -> dict[str, object]:
    return osa('kakao-send-ui.js', title, path, mode, timeout=int(90 + ime_wait()))


def list_place(a: argparse.Namespace) -> tuple[str, str, bool]:
    """--chat-id 방이 본창 목록 어느 쪽(오픈채팅 = linkId > 0)의 몇 번째 줄쉼인지, 그리고 묶음 줄 안의 방인지. 모르면 ''.

    kakao-open-ui.js가 목록을 다 읽지 않고 그 줄에서부터 넓혀 가며 읽게 하는 출발점이다(다 읽으면 661줄에 약 9초 — 2026-12-09 실측).
    본창 목록 순서(2026-11-18 앱 목록과 DB 대조): 묶음 줄(조용한 채팅방 type 10000, 댓글 모아보기 10001) → 상단 고정 방(pin >= 0,
    큰 값 먼저) → 나머지는 NTChatRoom.lastUpdatedAt 내림차순. 「안 읽은 방 먼저」 정렬이면 안 읽은 글이 있는 방이
    그 안에서 먼저 온다. 이 정렬 설정 값은 DB 설정 표(NTSetting)에 없어, 두 경우의 줄 번호를 둘 다 넘긴다(예: '14,0').
    vtype = 1인 방(조용한 채팅방·오픈프로필 묶음 안의 방)은 본창 목록에 없다 — 세지 않고 셋째 값을 True로 돌려준다.
    「오픈채팅 목록 분리」(NTSetting openchatlist_issperated)가 켜져 있으면 그 방 쪽 목록에서만 센다.
    열쇠를 새로 만들면 15~60초라 env 열쇠가 있을 때만 본다.
    """
    key = prof.env(prof.key_env)
    if a.chat_id is None or not key:
        return '', '', False
    try:
        me = Q(key, f"SELECT coalesce(linkId,0) > 0, coalesce(vtype,0) FROM NTChatRoom WHERE chatId={a.chat_id}")
        if not me:
            return '', '', False
        is_open, vtype = (int(x) for x in me[0])
        side = 'open' if is_open else 'chat'
        if vtype:
            return side, '', True
        split = Q(key, "SELECT boolValue FROM NTSetting WHERE key='openchatlist_issperated'")
        same_side = f" AND (coalesce(linkId,0) > 0) = {is_open}" if not split or int(split[0][0]) else ''
        rooms = Q(key, "SELECT chatId, coalesce(type,0), coalesce(pin,-1), coalesce(countOfNewMessage,0) > 0, "
                                f"coalesce(lastUpdatedAt,0) FROM NTChatRoom WHERE coalesce(vtype,0) = 0{same_side}")
    except RuntimeError:
        return '', '', False
    guesses: list[str] = []
    for unread_first in (True, False):
        order = sorted(rooms, key=lambda r: (r[1] < 10000, r[1] if r[1] >= 10000 else 0, r[2] < 0, -r[2],
                                             unread_first and not r[3], -r[4]))
        at = next((str(i) for i, r in enumerate(order) if int(r[0]) == a.chat_id), '')
        if at and at not in guesses:
            guesses.append(at)
    return side, ','.join(guesses), False


def needs_screen(a: argparse.Namespace) -> bool:
    """방 창이 열린 뒤 처음 할 일이 카톡이 보여야 되는 일인가(시트·메뉴·키·공지 창). 글 넣기와 창만 열기는 숨긴 채 된다 —
    2026-12-09 앱을 숨긴 뒤 새로 켠 kakao-send-ui.js가 창을 찾아 글을 넣고 보냈다(DB에 한 줄)."""
    return bool(a.notice or a.reply_to or a.mention or a.mention_user or (a.items and a.items[0][0] != 'text'))


def open_window(a: argparse.Namespace) -> dict[str, object]:
    # 줄 번호 짐작이 크게 빗나가면 목록을 거의 다 읽는다 — 661줄에 약 9초(2026-12-09 실측, 예전 System Events 길은 약 80초였다).
    side, near, in_folder = list_place(a)
    if in_folder and not a.via:
        # 묶음 줄(조용한 채팅방) 안의 방은 본창 목록에 줄이 없다 — 목록을 다 읽어도 못 찾는다.
        # 내 오픈프로필로 온 1:1(via)도 묶음 안이지만, 프로필 줄 → 대화 목록 창을 거쳐 연다.
        return {'ok': False, 'step': 'ROOM_IN_FOLDER'}
    hint = a.open_hint or a.room_hint
    res: dict[str, object] = {'ok': False, 'step': 'QUIET_TIMEOUT'}
    deadline = time.time() + a.quiet_wait
    while True:
        if os.environ.get('KAKAO_FRONT_OPEN'):
            # 사용자가 이 카톡을 쓰는 중이다 — 열기가 본창에 잠깐 초점을 주므로 키 입력이 멎었을 때만 연다.
            # 화면 스크립트도 Return 직전에 한 번 더 본다
            if not quiet_gate(a, '채팅 창 열기', max(deadline - time.time(), 0)):
                return res
        else:
            low_gate(a, '채팅 창 열기')
            uncover()
        # 같은 이름 줄이 여럿인데 고를 말이 없으면 차례(nth)로 고른다 — 그때 화면 스크립트는 같은 이름 줄이 정확히 n개인지 세려고 목록을 끝까지 읽는다
        # (near는 읽는 차례의 출발점일 뿐이다)
        os.environ['KAKAO_HIDE_OPENED'] = '1' if prof.agent_only and not needs_screen(a) else '0'
        res = osa('kakao-open-ui.js', a.window, 'open', hint, a.via, side, near, a.nth, timeout=240)
        if res.get('step') == 'AMBIGUOUS' and not hint and a.kind == 'self':
            hint = 'badge me'
            continue
        if res.get('step') not in ('RETURN_NOT_QUIET', 'VIA_RETURN_NOT_QUIET'):
            break
    if res.get('hid'):
        cover(res)
    if res.get('step') == 'OPENED':
        OPENED.add(a.window)
    if res.get('viaStep') == 'PRESSED_LIST':
        OPENED.add('')
    return res


def quiet_gate(a: argparse.Namespace, what: str, wait: float | None = None, *, risk: str = '') -> bool:
    """사용자가 이 카톡을 쓰는 중에 창을 열 때: 마지막 키 입력 뒤 --quiet-gate초가 지날 때까지 기다린다(최대 --quiet-wait초).
    못 기다리면 FAIL 줄을 내고 False. 뒤에서 창이 가릴 위험만 있을 때는 짧게 기다리고 계속한다."""
    if risk:
        # 화면 키보드 연속 누름은 대부분 4초 이내였다. 여러 단계가 한도를 함께 쓴다.
        budget = RUN['typing_left'] if isinstance(RUN.get('typing_left'), float) else 5.0
        ok, waited = E.wait_quiet(4.0, budget, background=True)
        RUN['typing_left'] = max(0.0, budget - waited)
        emit(f'RAISE_RISK {risk} {what}: {RAISE_WHY.get(risk, risk)} — 창이 가리면 조작 직후 내린다',
             f'typing_wait={waited:.2f}s capped={int(not ok)}')
        return True
    ok, waited = E.wait_quiet(a.quiet_gate, a.quiet_wait if wait is None else wait)
    if waited >= 0.5:
        emit(f'QUIET waited={waited:.1f}s for={what}')
    if not ok:
        emit(f'FAIL QUIET_TIMEOUT {what}: 키 입력이 이어져 조용해지지 않았다 — 지금 열면 치던 글이 엉뚱한 곳으로 갈 수 있다. 하지 않았다')
    return ok


def low_gate(a: argparse.Namespace, what: str) -> str:
    """창을 앞으로 내는 일 앞에서 부른다. 화면 키보드 설정(osk)이 꺼져 있으면 기다리지 않고 「창을 냈다」만 적어 둔다.
    사용자의 마지막 누름이 화면 키보드 판 위면 그 창이 보던 창 위로 가므로(references/onscreen-keyboard.md)
    보통 창을 누를 때까지 잠깐 기다려 본다 — 이번 실행을 통틀어 --raise-wait초까지. 못 기다려도 진행한다(돌려주는 값: 남은 까닭,
    아래에 놓일 때면 ''). 올라온 창은 cover()가 조작이 끝나는 즉시 숨긴다."""
    if RUN.get('borrow'):
        # 사용자가 이 카톡을 앞에 두고 쓰는 중이다 — 창은 맨 앞 앱 안에서 나오므로 다른 앱 창을 가릴 일이 없다
        return ''
    if RUN.get('low_until') is None:
        RUN['low_until'] = time.time() + a.raise_wait
    RUN['raised'] = True
    if prof.agent_only:
        os.environ['KAKAO_COVER_BEFORE'] = str(RUN.get('before') or '0,0')
    why, waited = E.wait_low(max(RUN['low_until'] - time.time(), 0))
    if waited >= 0.5:
        emit(f'RAISE waited={waited:.1f}s for={what}')
    if why:
        _ = quiet_gate(a, what, risk=why)
        # 기다리는 동안 보통 창을 눌렀으면 메뉴 직후 다시 아래로 내릴 수 있다.
        why = E.raise_risk()
        if why:
            RUN['risky'] = True
    return why


def borrow(a: argparse.Namespace, what: str, call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """사용자가 이 카톡을 앞에 두고 쓰는 중에 초점을 가져가는 조작(사진·파일 시트, 답장 메뉴, 멘션, 공지 창)을 한다(FRONT_BORROW).
    키 입력이 --quiet-gate초 멎었을 때, 쓰던 창을 조작 바로 직전에 읽어 두고(kakao-open-ui.js focus) 조작한 뒤 그 창·입력칸으로 돌려놓는다.
    조작하는 동안 사용자가 키나 마우스를 누르면 화면 스크립트가 키를 받는 단계(「열기」·「N개 전송」·메뉴 항목·Return·「전송」) 앞에서
    멈춘다(KAKAO_FRONT_T0 → USER_ACTED). 그사이 사용자가 카톡을 떠났으면 빌리지 않고 그냥 한다."""
    if not RUN.get('borrow'):
        came = front_came(a, what, sheet=True)
        if came:
            return came
    if not RUN.get('borrow'):
        return call()
    if not quiet_gate(a, what):
        return {'ok': False, 'step': 'QUIET_TIMEOUT'}
    got = osa('kakao-open-ui.js', a.window, 'focus', timeout=30)
    if got.get('step') == 'NOT_FRONT':
        return call()
    if not got.get('ok') or not isinstance(got.get('user'), dict):
        return {'ok': False, 'step': f"APP_IS_FRONT {str(got.get('step')).replace('FRONT_', '')}"}
    os.environ['KAKAO_FRONT_T0'] = f'{time.time():.3f}'
    try:
        res = call()
    finally:
        os.environ.pop('KAKAO_FRONT_T0', None)
        back = restore_focus(a, got['user'])
        emit(f"FRONT_BORROW {what} refocus={back.get('step')}")
    if back.get('step') not in ('KEPT', 'RESTORED', 'LEFT'):
        emit(f"FRONT_REFOCUS_FAILED {back.get('step')} — 쓰던 창으로 초점을 돌리지 못했다. 치는 글이 다른 방 창으로 갈 수 있다")
    return res


def front_came(a: argparse.Namespace, what: str, sheet: bool) -> dict[str, Any] | None:
    """시작할 때 뒤에 있던 카톡을 실행 도중 사용자가 앞으로 꺼냈는지 조작 하나를 하기 바로 앞에서 다시 본다(시작 때 앞이었으면 그때 정한
    규칙을 따르므로 보지 않는다). 2026-12-12 여러 파일을 뒤에서 보내는 사이 사용자가 카톡을 앞으로 꺼냈는데(초점은 엔진이 다루던
    방 창에 내려앉았다) 앞 앱을 시작 때 한 번만 보아 다음 사진 시트를 그대로 열었다 — 시트가 초점을 가져갔다.
    그래서 시작 때와 같은 규칙으로 정한다: 시트·메뉴처럼 초점을 가져가는 조작(sheet)은 front_borrow 계정이면 빌려 쓰고, 글 넣기는
    사용자가 보내려는 방 창이 아닌 다른 창에 있으면 그대로 한다(FRONT_SAFE와 같다). 아니면 사용자가 카톡을 떠나기를 --front-wait초
    기다렸다 못 떠나면 멈춘다. 돌려주는 값: 멈출 때 {'ok': False, 'step': 'APP_IS_FRONT CAME_FRONT'}, 해도 될 때 None."""
    pid = RUN.get('pid')
    if not pid or RUN.get('borrow') or RUN.get('front_safe') or E.front_pid() != pid:
        return None
    if sheet and prof.front_borrow:
        RUN['borrow'] = True
        os.environ['KAKAO_FRONT_OPEN'] = '1'
        os.environ['KAKAO_QUIET_GATE'] = f'{a.quiet_gate:g}'
        emit(f'FRONT_BORROW {what} 실행 도중 사용자가 이 카톡을 앞에 꺼냈다 — 키 입력이 멎었을 때 초점을 잠깐 빌려 하고 쓰던 창·입력칸으로 돌려놓는다')
        return None
    if not sheet:
        look = osa('kakao-stage-ui.js', 'prep', a.window, timeout=60)
        if look.get('ok') and look.get('front') and look.get('focusIsTarget') is False:
            return None
    emit(f'FRONT_CAME {what} 실행 도중 사용자가 이 카톡을 앞에 꺼냈다 — 떠나기를 최대 {a.front_wait:g}초 기다린다')
    if E.wait_not_front(pid, a.front_wait):
        return None
    return {'ok': False, 'step': 'APP_IS_FRONT CAME_FRONT'}


def restore_focus(a: argparse.Namespace, user: dict[str, Any]) -> dict[str, Any]:
    """borrow()가 읽어 둔 쓰던 창·입력칸으로 초점을 돌린다(kakao-open-ui.js refocus)."""
    return osa('kakao-open-ui.js', a.window, 'refocus', json.dumps(user, ensure_ascii=False), timeout=30)


def cover(res: dict[str, Any] | None = None) -> None:
    """화면 조작이 끝나고 DB를 기다리기 전에 부른다. 이번 실행이 창을 앞으로 냈으면 지금 보던 창을 가리는지 보고(위로 가는 때를
    미리 다 알지 못한다 — Dock을 누른 뒤에도 위로 갔다, 2026-12-08 실측), 가렸으면
    내린다: 마지막 누름이 보통 창으로 바뀌었으면 숨겼다 바로 보이고, 아니면 숨겨 둔다 — 그때 바로 보이면 다시 위로 온다
    (2026-12-08 실측). 숨겨 둔 앱은 같은 실행의 다음 조작 앞에서만 uncover()가 다시 보인다.
    사람이 안 쓰는 계정은 보내기 전보다 더 가릴 때만 숨긴다. 그 계정은 화면 스크립트가 조작 끝에서 스스로 숨기기도 한다 —
    그 결과(res의 hid)를 주면 다시 묻지 않는다."""
    if RUN.get('ducked') or not RUN.get('raised'):
        return
    if not (res or {}).get('hid'):
        res = osa('kakao-stage-ui.js', 'duck', '0' if prof.agent_only or E.raise_risk() else '1', timeout=20)
        if res.get('step') == 'LOWERED':
            emit(f"COVER_LOWERED — 카톡 창이 보던 창을 가려 숨겼다 보여 아래로 내렸다")
        if res.get('step') != 'HIDDEN_COVERED':
            return
    RUN['ducked'] = RUN['hid'] = True
    emit(f"COVER_HIDDEN covered={(res or {}).get('covered')} — 카톡 창이 보던 창을 가려 바로 숨겼다")


def uncover() -> None:
    """cover()가 숨겨 둔 앱을 다음 화면 조작을 위해 다시 보인다(숨긴 앱의 창은 조작할 수 없다)."""
    if RUN.get('ducked'):
        osa('kakao-stage-ui.js', 'show', timeout=30)
        RUN['ducked'] = False


def text_ui(a: argparse.Namespace, path: str, mode: str) -> dict[str, Any]:
    """글 넣기 화면 스크립트를 부른다. 사람이 안 쓰는 계정의 카톡이 숨겨져 있으면 숨긴 채로 넣고, 「전송」을 누르기 전에 멈췄을 때만
    넣다 만 글을 비우고 보이게 한 뒤 한 번 다시 한다."""
    res = ui(a.window, path, mode)
    if RUN.get('ducked') and res.get('step') in UNSENT_STEPS:
        emit(f"HIDDEN_MISS {res.get('step')} — 숨긴 채로는 글을 못 넣어(나간 것 없음) 카톡을 보이게 하고 다시 한다")
        ui(a.window, path, 'clear')
        low_gate(a, '숨겨진 카톡 보이기')
        uncover()
        res = ui(a.window, path, mode)
    return res


def with_window(a: argparse.Namespace, call, lines: list[str]) -> dict[str, object]:
    """창이 닫혀 있으면 한 번 열고 같은 호출을 다시 한다(--no-open이면 열지 않는다)."""
    res = call()
    if res.get('step') != 'WINDOW_NOT_OPEN' or not a.open:
        return res
    opened = open_window(a)
    lines.append(json.dumps(opened, ensure_ascii=False))
    if not opened.get('ok'):
        return {'ok': False, 'step': f"WINDOW_OPEN_FAILED {opened.get('step')}"}
    return call()


def stage(src: str) -> tuple[str, bool]:
    src = os.path.abspath(src)
    dst = os.path.join(DOWNLOADS, os.path.basename(src))
    if os.path.dirname(src) == DOWNLOADS:
        return dst, False
    if os.path.exists(dst):
        if filecmp.cmp(src, dst, shallow=False):
            return dst, False
        raise FileExistsError(dst)
    shutil.copy2(src, dst)
    return dst, True


def kst(sent_at: int) -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(sent_at + 9 * 3600))


def sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def preview(a: argparse.Namespace, items: list[tuple[str, str]], key: str = '') -> int:
    """--send 없이 돌리면 보낼 것만 찍고 아무것도 건드리지 않는다(남에게 닿는 스크립트는 기본이 미리보기)."""
    emit(f'PREVIEW 보낼 곳: 창 「{a.window}」 chat {a.chat_id}' + (f' (닫혀 있으면 연다)' if a.open else ''))
    if a.reply_to:
        emit(f'PREVIEW 답장할 원글 logId: {a.reply_to}')
    for n in a.mention:
        emit(f'PREVIEW 멘션: {n}')
    for kind, p in items:
        if kind == 'text':
            try:
                body = open(p, encoding='utf-8').read()
            except OSError as e:
                emit(f'PREVIEW 글 {p}: 못 읽음 {e}')
                continue
            emit(f"PREVIEW 글({len(body)}자): {body[:200].replace(chr(10), ' / ')}")
        else:
            emit(f'PREVIEW {kind}: {p}')
            if kind == 'attach' and p.lower().endswith(VIDEO_EXT):
                emit(video_line(key, p))
    emit('PREVIEW_ONLY 보내지 않았다 — 실제로 보내려면 --send, 입력칸 시험은 --dry-run')
    return 2


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description='카카오톡 채팅 창으로 보내고 DB로 확인한다')
    ap.add_argument('--profile', default='', help='계정 설정 이름(없으면 KAKAO_PROFILE, 그것도 없으면 환경변수 값들)')
    ap.add_argument('--window', default='', help='채팅 창 제목(없으면 --chat-id 방의 제목을 DB에서 읽는다)')
    ap.add_argument('--chat-id', type=int)
    ap.add_argument('--file', dest='items', action='append', type=lambda s: ('text', s), help='보낼 글 파일')
    ap.add_argument('--photo', '--image', dest='items', action='append', type=lambda s: ('photo', s), help='보낼 사진')
    ap.add_argument('--attach', dest='items', action='append', type=lambda s: ('attach', s), help='보낼 파일')
    ap.add_argument('--reply-to', type=int, metavar='logId', help='이 글에 답장으로 보낸다(--file 하나와만)')
    ap.add_argument('--reply-fallback', action='store_true',
                    help='답장을 못 붙이면 입력칸을 비운 뒤 답장 없이 보통 글로 보낸다(없으면 FAIL로 멈춤)')
    ap.add_argument('--mention', action='append', default=[], metavar='이름', help='글 맨 앞에 진짜 멘션(여러 번)')
    ap.add_argument('--mention-user', action='append', default=[], type=int, metavar='USER_ID',
                    help='멘션할 사람을 user id로 준다(이름은 DB에서 읽는다, 같은 이름이 여럿인 방에서 쓴다)')
    ap.add_argument('--paste', action='store_true', help='예전 호출용 별칭(같은 파일전송 길)')
    ap.add_argument('--open', action='store_true', default=True, help='예전 호출용 — 지금은 닫힌 창을 여는 것이 기본이다')
    ap.add_argument('--no-open', dest='open', action='store_false', help='창이 닫혀 있어도 열지 않는다')
    ap.add_argument('--open-only', action='store_true', help='창만 열고 보내지 않는다')
    ap.add_argument('--open-hint', default='', help='같은 이름 방이 여럿일 때 미리보기 글로 고르는 말')
    ap.add_argument('--keep-open', action='store_true', help='이번에 연 창을 보낸 뒤 닫지 않는다')
    ap.add_argument('--find', metavar='말', help='방 이름에 이 말이 든 방을 찾는다(DB만 읽는다)')
    ap.add_argument('--notice', action='store_true', help='그 방의 공지(톡게시판)를 읽어 찍는다')
    ap.add_argument('--again', action='store_true', help='이 방 마지막 글과 같은 글이어도 일부러 또 보낸다')
    ap.add_argument('--front-wait', type=float, default=20.0, help='대상 카톡이 맨 앞 앱이면 기다릴 초')
    ap.add_argument('--ime-wait', type=float, default=90.0,
                    help='「전송」 앞에서 사용자가 다른 앱에서 글자를 조합하는 중이면 끝나기를 한 번에 기다릴 초(IME_TRIES번까지)')
    ap.add_argument('--raise-wait', type=float,
                    help='화면 키보드 설정(osk)을 켰을 때만: 마지막 누름이 화면 키보드 판 위일 때(창이 보던 창 위로 간다) 보통 창을 누르기를 기다려 볼 초(기본 10, 에이전트 전용 계정 45, 그 계정의 사진·파일 180). 넘어도 진행한다')
    ap.add_argument('--quiet-gate', type=float, default=15.0,
                    help='사용 중인 카톡의 초점을 빌리기 전에 키 입력이 멎어 있어야 하는 초')
    ap.add_argument('--quiet-wait', type=float, default=120.0, help='조용해지기를 기다릴 최대 초(넘으면 FAIL QUIET_TIMEOUT, 보내지 않는다)')
    ap.add_argument('--no-launch', action='store_true', help='대상 카톡이 꺼져 있어도 켜지 않는다')
    ap.add_argument('--bundle-id', help='프로필 없이 대상 앱 번들 ID를 직접 준다')
    ap.add_argument('--pid', type=int, help='대상 앱 PID(번들 ID가 다르면 멈춘다)')
    ap.add_argument('--me', type=int, help='내 user id (없으면 프로필·환경변수 값)')
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--send', action='store_true', help='실제로 보낸다(없으면 미리보기)')
    mode.add_argument('--dry-run', action='store_true')
    return ap


def run(argv: list[str] | None = None) -> int:
    """인자를 받아 한 번 실행한다. 낸 줄은 OUT에 남는다(끝 줄이 판정)."""
    OUT.clear()
    OPENED.clear()
    RUN.clear()
    _held.clear()
    ap = build_parser()
    a = ap.parse_args(argv)
    os.environ['KAKAO_IME_WAIT'] = f'{a.ime_wait:g}'
    a.hold_until = None
    try:
        rc = prepare(ap, a)
        while rc is None:
            rc = prepare(ap, a)
    finally:
        flush_held()
    return rc


def hold_off(a: argparse.Namespace) -> None:
    """급하지 않은 일(에이전트 전용 계정의 사진·파일)은 보통 창 누름을 보내기 잠금 밖에서 기다린다 — 그동안 다른 보내기가 막히지 않는다.
    때가 넘으면 그대로 보낸다."""
    if a.hold_until is None:
        wait = E.ATTACH_RAISE_WAIT_SEC if a.raise_wait is None else a.raise_wait
        a.hold_until = time.time() + wait
        a.raise_wait = 0.0   # 잠금을 잡은 뒤에는 더 기다리지 않는다
        if E.raise_risk():
            emit(f'HOLD 사진·파일은 보통 창을 누를 때까지 최대 {wait:g}초 기다렸다 보낸다 — 그동안 다른 보내기는 막지 않는다')
    waited = E.wait_low(max(a.hold_until - time.time(), 0))[1]
    if waited >= 0.5:
        emit(f'RAISE waited={waited:.1f}s for=사진·파일')


def prepare(ap: argparse.ArgumentParser, a: argparse.Namespace) -> int | None:
    """카톡을 건드리기 전 단계: 계정·인자 확인, 방 제목 읽기, 미리보기, 같은 글 막기. 통과하면 잠금을 잡고 staged로 넘긴다.
    None = 잠금을 잡는 사이 화면 키보드를 다시 눌렀다. 처음부터 다시 기다린다(방 정보도 새로 읽는다)."""
    global prof
    try:
        prof = E.load_profile(a.profile)
        E.use_osk(prof)
    except RuntimeError as e:
        emit(f'FAIL {e}')
        return 1
    if a.bundle_id:
        prof.bundle_id = a.bundle_id
    # 화면 스크립트가 이번 실행이 가렸을 때만 앱을 숨기게 하고(kakao-ax.js setVisible) 누름 판정을 그 계정에 맞춘다(kakao_click.py through)
    os.environ['KAKAO_AGENT_ONLY'] = '1' if prof.agent_only else '0'
    os.environ.pop('KAKAO_COVER_BEFORE', None)   # 창을 앞으로 내는 실행만 low_gate가 다시 준다
    a.items = a.items or []
    a.via, a.room_hint, a.kind, a.twin, a.nth, a.twins = '', '', '', False, '', 0
    a.last_text, a.twin_same_last, a.marks = '', False, {}
    look = bool(a.find)
    act = a.open_only or a.notice
    if not look and a.chat_id is None and not (act and a.window):
        ap.error('--chat-id가 있어야 한다')
    if act and (a.items or a.reply_to or a.mention or a.mention_user):
        ap.error('--open-only·--notice는 보낼 것과 같이 쓰지 않는다')
    special = bool(a.reply_to or a.mention or a.mention_user)
    if not look and not act:
        if not a.items:
            ap.error('--file·--photo·--attach 중 하나는 있어야 한다')
        if special and (len(a.items) != 1 or a.items[0][0] != 'text'):
            ap.error('--reply-to·--mention은 --file 하나와만 쓴다')
        if a.reply_fallback and not a.reply_to:
            ap.error('--reply-fallback은 --reply-to와 같이 쓴다')
        for kind, p in a.items:
            if not os.path.isfile(p):
                emit(f'FAIL NO_SUCH_FILE {p}')
                return 1
            if kind != 'text' and os.path.getsize(p) == 0:
                emit(f'FAIL EMPTY_FILE {p} (카톡은 빈 파일을 「전송 불가」로 뺀다)')
                return 1
    patient = prof.agent_only and (a.send or a.dry_run) and any(kind != 'text' for kind, _ in a.items)
    if patient:
        hold_off(a)
    if a.raise_wait is None:
        a.raise_wait = E.AGENT_RAISE_WAIT_SEC if prof.agent_only else E.RAISE_WAIT_SEC

    me = int(a.me or prof.user_id() or 0)
    key = ''
    need_db = look or a.send or special or not a.window
    if me or need_db:
        if not me:
            emit('FAIL NO_USER_ID — `kakao_db.py setup`을 먼저 한다(또는 --me, 프로필의 user_env, KAKAO_USER_ID)')
            return 1
        try:
            key = prof.key(me)
        except RuntimeError as e:
            if need_db:
                emit(f'FAIL KEY {e}')
                return 1
    if look:
        rooms = E.find_rooms(prof, key, me, a.find)
        for r in rooms:
            emit(f"ROOM chat={r['chat_id']} kind={r['kind']} title={json.dumps(r['title'], ensure_ascii=False)}"
                 + (f" via={json.dumps(r['via'], ensure_ascii=False)}" if r['via'] else ''))
        emit(f'FOUND {len(rooms)}')
        return 0
    room: dict[str, Any] = {}
    if key and a.chat_id is not None:
        try:
            room = E.room_info(prof, key, me, a.chat_id)
        except RuntimeError as e:
            emit(f'FAIL {e}')
            return 1
        a.via, a.room_hint, a.kind, a.twin, a.nth, a.twins = room['via'], room['hint'], room['kind'], room['twin'], room['nth'], room['twins']
        a.last_text, a.twin_same_last, a.marks = room['last_text'], room['twin_same_last'], room.get('marks') or {}
        if a.twin and a.marks:
            apart = ' '.join(f'{c}={",".join(v)}' for c, v in a.marks['apart'].items())
            emit(f'TWIN_MARKS 제목이 같은 방과 창 표시로도 가린다(방 종류 kind·인원 수 members·보낸 사람 이름 names·글 시각 times): {apart}')
        a.always_on_top = bool(room.get('always_on_top'))
        if a.always_on_top:
            emit(f'ALWAYS_ON_TOP chat={a.chat_id} — 이 방은 「항상 위에 유지」가 켜져 있다: 창이 다른 앱 창 위에 떠 있어, 이번에 연 창은 끝나면 닫는다')
        if not a.window or (room['via'] and E.nfc(a.window) == E.nfc(room['via'])):
            a.window = room['title']
        if a.mention_user:
            try:
                a.mention = a.mention + [mention_name(a, key, me, uid) for uid in a.mention_user]
            except RuntimeError as e:
                emit(f'FAIL {e}')
                return 1
    if not act and prof.send_guard:
        why = E.guard_check(prof, {
            'profile': prof.name, 'chat_id': a.chat_id, 'room': room, 'reply_to': a.reply_to,
            'kinds': [kind for kind, _ in a.items], 'mentions': list(a.mention), 'mention_users': list(a.mention_user), 'me': me,
            'mode': 'send' if a.send else 'dry-run' if a.dry_run else 'preview'})
        if why:
            emit(f'BLOCKED_{why}')
            return E.SEND_BLOCKED_EXIT
    if not a.window:
        emit('FAIL NO_WINDOW_TITLE 방 제목을 DB에서 못 정했다 — --window로 준다')
        return 1
    if not act and not a.send and not a.dry_run:
        return preview(a, a.items, key)
    big = too_big(key, a.items)
    if big:
        emit(big)
        return 1
    if a.twin and not checkable(a):
        # 창은 제목으로 고르고, 제목이 같은 방은 「이 방에만 있는 최근 글이 창 안에 있는가」, 아니면 창에 보이는 다른 표시로 가린다 — 둘 다 없으면 가릴 방법이 없다.
        # 2026-12-07 마지막 글 하나만 대조하던 때, 두 방의 마지막 글이 같자 다른 방 창에서도 「같다」고 나와 글이 그 방으로 나갔다
        emit(f'FAIL TWIN_NO_UNIQUE_TEXT 제목이 「{a.window}」인 다른 방과 가릴 글(이 방에만 있는 최근 글자 글)도, 창에 보이는 다른 표시'
             f'(방 종류·인원 수·보낸 사람 이름·글 시각)도 없다. 보내지 않았다')
        return 1
    if a.send and not a.again:
        for kind, p in a.items:
            if kind == 'text':
                dup = E.dedupe_dup_line(prof, a.chat_id, open(p, encoding='utf-8').read())
                if dup:
                    emit(dup)
                    return E.SEND_DUPLICATE_EXIT
    try:
        with E.send_lock(prof) as waited:
            if patient and time.time() < a.hold_until and E.raise_risk():
                return None
            if waited:
                emit('SEND_LOCK_WAITED 앞 전송이 끝나기를 기다렸다 보냄')
            return staged(a, key, me)
    except TimeoutError as e:
        emit(f'FAIL SEND_BUSY {e} — 보내지 않았다(자동 재전송 없음)')
        return 1


def checkable(a: argparse.Namespace) -> bool:
    """열린 그 제목 창이 이 방의 창인지 창 안을 보고 가릴 자료가 있는가(이 방에만 있는 최근 글, 또는 제목이 같은 방과 다른 창 표시)."""
    return bool(a.last_text or (a.twin and a.marks))


def check_file(a: argparse.Namespace) -> str:
    """kakao-stage-ui.js prep에 넘길 창 확인 자료 파일(JSON) — text: 이 방에만 있는 최근 글, room·twins: 창 표시(kakao_engine.room_marks).
    부른 쪽이 지운다."""
    spec: dict[str, Any] = {'text': a.last_text}
    if a.twin and a.marks:
        spec.update(room=a.marks['room'], twins=a.marks['twins'])
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(spec, f, ensure_ascii=False)
    return f.name


def twin_check(a: argparse.Namespace) -> bool:
    """열려 있는 그 제목 창이 이 방의 창인가 — 창 안에 이 방에만 있는 최근 글이 있거나, 창 표시가 이 방과 맞고 제목이 같은 다른 방과는
    다른 창이 정확히 하나인가. 방금 연 창은 글이 조금 늦게 차므로 몇 번 다시 본다."""
    path = check_file(a)
    try:
        for _ in range(4):
            prep = osa('kakao-stage-ui.js', 'prep', a.window, path, 'keep', timeout=60)
            if prep.get('open'):
                if prep.get('why'):
                    emit(f"TWIN_CHECKED {','.join(prep['why'])}")
                return True
            time.sleep(0.5)
        return False
    finally:
        os.unlink(path)


def open_verified(a: argparse.Namespace) -> dict[str, object]:
    """닫힌 창을 연다. 제목이 같은 방이 또 있으면 연 창이 이 방의 창인지 마지막 글로 확인하고, 다른 방이 열렸으면 보내지 않고 그 창을 닫는다.
    목록에서 고를 말(미리보기 글·시각 글자)도 차례도 못 정한 경우(2026-12-07 이 경우 줄 이름만으로 연 창이 다른 방이어서 글이 그 방으로 나갔다):
    사람이 안 쓰는 계정이면 같은 이름 줄을 번갈아 열어 확인하고, 사람이 쓰는 계정이면 다른 방을 열어 읽음 처리하지 않도록 열지 않고 멈춘다.
    잘못 연 방은 읽음 처리돼 목록 차례가 바뀔 수 있고 그 반영이 늦을 때도 있어(DB 차례와 화면 차례가 한동안 다르다) 줄 수보다 한 번 더 돈다."""
    # 번갈아 여는 것은 본창 목록에 같은 이름 줄이 여럿인 경우(이름이 같은 오픈채팅방, twins)뿐이다.
    # 같은 사람과의 보통 1:1과 오픈프로필 1:1은 창 제목만 같고 목록 줄은 다르다(오픈프로필 쪽은 via 줄을 거친다)
    guess = a.twins > 1 and not a.via and not (a.open_hint or a.room_hint or a.nth)
    res: dict[str, object] = {'ok': False, 'step': 'AMBIGUOUS_TWIN'}
    for attempt in range(max(a.twins, 1) + 1):
        if guess:
            if not (prof.agent_only and checkable(a)):
                return {'ok': False, 'step': 'AMBIGUOUS_TWIN'}
            a.nth = f'{attempt % a.twins}/{a.twins}'
        res = open_window(a)
        if not res.get('ok') or not (a.twin and checkable(a)):
            return res
        if twin_check(a):
            return res
        uncover()   # 보이게 하고 닫는다 — 못 닫아 다른 방 창이 남으면 글이 그 방으로 갈 수 있다
        osa('kakao-stage-ui.js', 'closeall', a.window, timeout=30)
        OPENED.discard(a.window)
        res = {'ok': False, 'step': 'TWIN_OPENED_WRONG', 'nth': a.nth, 'hint': a.room_hint, 'closed': True}
        if not prof.agent_only or a.via or a.open_hint or a.twins < 2:
            return res
        emit(json.dumps(res, ensure_ascii=False))
        guess, a.room_hint = True, ''
        time.sleep(0.7)
    return res


def staged(a: argparse.Namespace, key: str, me: int) -> int:
    """대상 앱을 정하고(꺼져 있으면 뒤에서 켜고) 보낸 뒤 정리한다. 카톡 창이 보던 창 위로 올라오지 않게 하는 규칙은 kakao-stage-ui.js 머리말."""
    # 화면 스크립트의 「Return 직전 키 입력 확인」은 사용자가 이 카톡을 쓰는 중에 열 때(FRONT_OPEN)만 켠다
    os.environ['KAKAO_QUIET_GATE'] = '0'
    try:
        pid = E.target_pid(prof, a.pid or 0)
    except RuntimeError as e:
        emit(f'FAIL {e}')
        return 1
    launched = False
    if not pid:
        if a.no_launch:
            emit('FAIL APP_NOT_RUNNING')
            return 1
        if prof.agent_only:
            low_gate(a, '꺼진 카톡 켜기')   # 숨기지 않고 켜므로 켜지면서 창이 나온다
        pid, step = E.launch(prof)
        emit(f'LAUNCH {step} pid={pid}')
        if step != 'READY':
            emit(f'FAIL APP_{step}' if step == 'APP_NOT_RUNNING' else f'FAIL LAUNCH {step}')
            return 1
        launched = True
    RUN['pid'] = pid
    def read_prep() -> dict[str, Any]:
        expect = ''
        if a.twin or (prof.agent_only and a.last_text):
            # 창 제목만 믿지 않는다: 제목이 같은 방이 또 있거나 사람이 안 쓰는 계정이면, 열려 있는 그 제목 창이 이 방의 창인지 창 안 글·표시로 대조한다.
            # 사람이 안 쓰는 계정이면 맞지 않는 창은 닫고 목록에서 다시 연다
            expect = check_file(a)
        try:
            return osa('kakao-stage-ui.js', 'prep', a.window, *([expect, 'close-others' if prof.agent_only else 'keep'] if expect else []), timeout=60)
        finally:
            if expect:
                os.unlink(expect)

    prep = read_prep()
    # 채팅 창이 다른 화면 공간에 있다(사용자가 다른 앱을 전체 화면으로 쓰는 중) — 접근성으로 창을 못 읽어 열린 창도 닫힌 것처럼 보인다.
    # 그대로 가면 창 열기가 메뉴만 누르고 실패하며 다음 앞 창까지 바꾼다(2026-12-12 실측). 아무것도 건드리지 않고 --front-wait초 기다려 본다
    deadline = time.time() + a.front_wait
    while prep.get('ok') and prep.get('otherSpace') and time.time() < deadline:
        time.sleep(1)
        prep = read_prep()
    if prep.get('otherSpace'):
        emit(f'FAIL OTHER_SPACE 카톡 채팅 창이 지금 화면에 없다(다른 앱을 전체 화면으로 쓰는 중 등, {a.front_wait:g}초 기다림) — 아무것도 건드리지 않았고 보내지 않았다')
        return 1
    if not prep.get('ok'):
        emit(json.dumps(prep, ensure_ascii=False))
        emit(f"FAIL STAGE_{prep.get('step')}")
        return 1
    if prep.get('why'):
        emit(f"TWIN_CHECKED {','.join(prep['why'])}")
    front_safe = False
    if prep.get('front'):
        # 사용자가 이 카톡을 앞에 두고 쓰는 중이다 — 쓰는 방은 건드리지 않고, 다른 방의 열린 창에는 글만 넣는다(2026-12-07 사용자 요청)
        why = front_plan(prep, a)
        if not why and not prep.get('open') and not prof.front_open:
            why = 'NEEDS_OPEN 닫힌 다른 방 창을 열면 쓰던 창의 초점을 잠깐 가져간다(이 계정은 front_open 꺼짐)'
        if why.startswith(('NEEDS_FOCUS', 'NEEDS_SHEET')) and prof.front_borrow:
            # 사진·파일·답장·멘션·공지·창만 열기도 쓰는 중에 한다 — 키 입력이 멎었을 때 초점을 잠깐 빌리고 돌려놓는다(borrow).
            # 닫힌 창은 FRONT_OPEN과 같은 길로 연다
            RUN['borrow'] = True
            front_safe = True
            os.environ['KAKAO_FRONT_OPEN'] = '1'
            os.environ['KAKAO_QUIET_GATE'] = f'{a.quiet_gate:g}'
            emit(f"FRONT_BORROW {why.split()[0]} 사용자가 이 카톡을 쓰는 중 — 키 입력이 멎었을 때 초점을 잠깐 빌려 하고 쓰던 창·입력칸으로 돌려놓는다")
        elif why:
            if not E.wait_not_front(pid, a.front_wait):
                emit(f'FAIL APP_IS_FRONT {why} — 사용자가 이 카톡을 쓰는 중이다({a.front_wait:g}초 기다림). 보내지 않았다')
                return 1
            prep = osa('kakao-stage-ui.js', 'prep', a.window, timeout=60)
            if prep.get('front') or not prep.get('ok'):
                emit('FAIL APP_IS_FRONT 다시 쓰기 시작했다. 보내지 않았다')
                return 1
        else:
            front_safe = True
            if prep.get('open'):
                emit('FRONT_SAFE 사용자가 이 카톡을 쓰는 중 — 다른 방의 열려 있는 창에 글만 넣는다(창을 열거나 닫지 않고 초점·순서를 건드리지 않는다)')
            else:
                # 닫힌 다른 방 창을 열면 본창이 잠깐 초점을 가져간다(줄 선택 → Return). 키 입력이 멎었을 때만 열고, 창 열기 스크립트가
                # 초점을 가져가기 직전에 사용자가 쓰는 창을 읽어 두었다가 연 뒤 그 창·입력칸으로 돌려놓는다. 이 표시가 없으면 그 스크립트는
                # 카톡이 맨 앞 앱일 때 아무것도 건드리지 않는다(2026-12-07 사용자 요청)
                os.environ['KAKAO_FRONT_OPEN'] = '1'
                os.environ['KAKAO_QUIET_GATE'] = f'{a.quiet_gate:g}'
                emit('FRONT_OPEN 사용자가 이 카톡을 쓰는 중 — 다른 방 창을 조용할 때 열고, 쓰던 창·입력칸으로 초점을 돌린 뒤 글만 넣는다')
    # 켜면서 나온 창·숨겨져 있던 창은 보내기 전에 가리던 것이 아니다
    RUN['before'] = '0,0' if launched or prep.get('hidden') else f"{prep.get('covered') or 0},{prep.get('spill') or 0}"
    if prof.agent_only and prep.get('hidden') and prep.get('open') and not needs_screen(a):
        RUN['ducked'] = True
        emit('HIDDEN_SEND 카톡이 숨겨져 있다 — 보이지 않고 열려 있는 창에 그대로 넣는다')
    elif not front_safe and (prep.get('hidden') or prep.get('mainMin')):
        # 숨겨진 앱을 보이거나 최소화된 본창을 펴면 창이 다시 놓인다
        low_gate(a, '숨겨진 카톡 보이기')
        emit(json.dumps(osa('kakao-stage-ui.js', 'show', timeout=30), ensure_ascii=False))
    # 끝나면 앱을 숨기는 경우: 사람이 쓰는 계정에서 숨겨져 있던 앱(사람이 숨겼든 앞 실행이 보던 창을 가려 숨겼든).
    # 카톡 창은 보이는 순간 맨 앞 앱 창 바로 아래에 놓인다 — 맨 앞이 작은 창이면 사용자가 보던 다른 창을 덮고(2026-12-08 실측 —
    # 카톡 창 6개가 그 뒤의 큰 창 위에 깔렸다), 맨 앞 창을 옮기면 그 뒤에서 드러난다. 다른 앱의 창을 맨 뒤로 보내는
    # 길은 없어(접근성 동작은 앞으로 올리기뿐이다) 숨겨 두는 것이 「맨 뒤」에 가장 가깝다.
    # 그래서 사람이 쓰는 계정에서 가려서 숨긴 앱은 엔진이 스스로 다시 보이지 않는다. 화면 스크립트는 그사이 사용자가 이 카톡을 앞에 꺼내 쓰고 있으면 숨기지 않는다
    # 사람이 직접 쓰지 않는 계정(agent_only)은 이번 실행이 가렸을 때만 숨기고,
    # 덮지 않을 때를 골라 E.rest_later가 뒤로 되돌린다.
    rehide = '1' if prep.get('hidden') and not launched and not prof.agent_only else '0'
    # 「항상 위에 유지」가 켜진 방의 창은 열어 두지 않는다 — 열어 둔 채 앱이 다시 보이면 그 창만 사용자가 보던 창 위에 남는다
    # (2026-12-08 실측)
    keep = (prof.keep_open or a.keep_open or a.open_only) and not getattr(a, 'always_on_top', False)
    stray = False   # 연 창에 카톡 안 초점이 남았다 — 열어 두는 계정이어도 닫는다
    RUN['front_safe'] = front_safe   # 시작 때 앞이던 카톡의 규칙을 정했다 — 실행 도중 다시 보지 않는다(front_came)
    if prep.get('mismatch'):
        # 같은 제목의 다른 방 창이 열려 있다(사람이 쓰는 계정이라 닫지 않았다) — 화면 스크립트는 제목으로 창을 고르므로 글이 다른 방으로 갈 수 있다
        emit(f"FAIL TWIN_WINDOW_OPEN 제목이 「{a.window}」인 다른 방의 창이 열려 있다 — 그 창을 닫은 뒤 다시. 보내지 않았다")
        return 1
    try:
        if not prep.get('open'):
            if not a.open:
                emit('FAIL WINDOW_NOT_OPEN')
                return 1
            opened = open_verified(a)
            if opened.get('step') == 'QUIET_TIMEOUT':
                return 1
            emit(json.dumps(opened, ensure_ascii=False))
            ref = opened.get('refocus')
            if isinstance(ref, dict) and ref.get('step') not in ('KEPT', 'RESTORED', 'LEFT'):
                # 창 열기 스크립트가 사용자가 쓰던 창에서 초점을 가져갔다가 돌려놓지 못했다 — 치는 글이 연 창으로 갈 수 있어 보내지 않고,
                # 열어 두는 계정이어도 연 창을 닫는다
                stray = True
                emit(f"FAIL FRONT_REFOCUS {ref.get('step')} — 사용자가 쓰던 창으로 초점을 돌리지 못했다. 보내지 않았다")
                return 1
            step = str(opened.get('step'))
            if 'FRONT_' in step:
                # 창 열기 스크립트가 열기 직전에 다시 보니 사용자가 이 카톡을 쓰는 중이고 열면 안 되는 경우였다(그 방이나 본창으로 옮겨 갔다,
                # 처음엔 앞이 아니었는데 쓰기 시작했다 등) — 아무것도 건드리지 않았다
                emit(f"FAIL APP_IS_FRONT {step[step.index('FRONT_') + 6:]} — 사용자가 이 카톡을 쓰는 중이다. 보내지 않았다")
                return 1
            if not opened.get('ok'):
                emit(f"FAIL WINDOW_OPEN_FAILED {opened.get('step')}")
                return 1
        elif a.open_only:
            emit(json.dumps({'ok': True, 'step': 'ALREADY_OPEN'}))
        return dispatch(a, key, me)
    finally:
        os.environ.pop('KAKAO_FRONT_OPEN', None)
        close_now = a.window in OPENED and (stray or not keep)
        close_list = '' in OPENED and (stray or not keep)
        prior = front_prior(prep)
        if RUN.get('ducked'):
            # 조작 뒤 보던 창을 가려 숨겨 둔 채다 — 숨긴 앱의 창은 닫을 수 없어, 이번에 연 창이 열린 채(숨겨진 채) 남는다.
            # 다음 앞 창도 되돌리지 못한다(숨긴 앱의 창은 접근성 트리에서 사라진다 — references/window-behavior.md 「해 봤지만 안 되는 것」)
            fin: dict[str, Any] = {'ok': True, 'step': 'HIDDEN_COVERED', 'left_open': int(close_now) + int(close_list)}
            if prior:
                fin['restore'] = {'step': 'HIDDEN', 'want': (prior.get('focus') or prior.get('main') or {}).get('title')}
        else:
            if prior:
                # 주 창을 바꾸는 일도 창을 앞으로 낼 수 있다 — 이번 실행의 남은 --raise-wait만큼만 보통 창 누름을 기다려 보고 진행한다.
                # 올라온 창은 같은 finish가 겹침을 풀어 치운다
                RUN['restore_wait'] = E.wait_low(max(float(RUN.get('low_until') or 0) - time.time(), 0))
            # 숨겼다 바로 보이기는 마지막 누름이 보통 창일 때만 창을 아래로 내린다 — 아니면 화면 스크립트가 숨겨 두기만 한다
            fin = osa('kakao-stage-ui.js', 'finish', a.window, '1' if close_now else '0', rehide,
                      '1' if close_list else '0', '0' if E.raise_risk() else '1',
                      *([json.dumps(prior, ensure_ascii=False)] if prior else []), timeout=30)
            RUN['hid'] = RUN.get('hid') or fin.get('step') == 'HIDDEN_COVERED'
        if prof.agent_only and RUN.get('hid') and fin.get('step') == 'HIDDEN_COVERED':
            E.rest_later(prof)
        note = {**fin, 'prep': {k: prep.get(k) for k in ('hidden', 'mainMin', 'covered') if prep.get(k)}}
        flush_held(*front_win_lines(fin.get('restore') if prior else None), 'STAGE ' + json.dumps(note, ensure_ascii=False))


def front_prior(prep: dict[str, Any]) -> dict[str, Any] | None:
    """보낸 뒤 그 카톡의 「다음 앞 창」을 되돌릴 창(kakao-stage-ui.js prep의 prior, finish의 여섯째 인자). 되돌리지 않으면 None.

    엔진이 뒤에서 본창 목록 줄을 고르고 창을 열고 시트·메뉴를 쓰면 카톡의 AXFocusedWindow·AXMainWindow가 사용자가 마지막에 쓰던 창에서 엔진이
    다룬 창으로 바뀌어 남고, 사용자가 Dock으로 카톡을 꺼내면 그 창에 초점이 간다(2026-12-12 확인 시험 — references/window-behavior.md).
    그래서 카톡이 뒤에 있던 실행이 창을 앞으로 내는 일(low_gate — 창 열기·시트·답장 메뉴·멘션·공지)을 했으면 끝날 때 되돌린다.
    열려 있는 창에 글만 넣는 실행은 다음 앞 창을 바꾸지 않아 되돌릴 것이 없다. 시작 때 카톡이 앞이었거나(사용자가 쓰는 중 — FRONT_SAFE·
    FRONT_OPEN·FRONT_BORROW가 쓰던 창을 따로 돌려놓는다) 실행 도중 빌려 쓰기로 바뀌었거나 사람이 안 쓰는 계정이거나 프로필
    restore_front가 꺼져 있으면 하지 않는다."""
    if not prof.restore_front or prof.agent_only or prep.get('front') or RUN.get('borrow') or not RUN.get('raised'):
        return None
    prior = prep.get('prior')
    return prior if isinstance(prior, dict) and (prior.get('focus') or prior.get('main')) else None


def front_win_lines(res: Any) -> list[str]:
    """되돌리기 결과 줄(끝 줄 바로 앞, STAGE 줄 위). 되돌리지 않았으면 빈 목록."""
    if not isinstance(res, dict):
        return []
    step, want = res.get('step'), res.get('want')
    if step in ('RESTORED', 'ALREADY'):
        return [f'FRONT_WIN {step} 「{want}」 — 다음에 이 카톡을 꺼내면 보내기 전 창에 초점이 간다']
    return [f"FRONT_WIN_NOT_RESTORED {step} 「{want}」 — 다음 앞 창은 「{res.get('focus') or res.get('main') or '?'}」. "
            '이 카톡을 Dock으로 꺼내면 그 창에 초점이 갈 수 있다']


def front_plan(prep: dict[str, object], a: argparse.Namespace) -> str:
    """대상 카톡이 맨 앞 앱일 때 지금 보내도 되는가. 되면 '', 기다려야 하면 그 까닭.
    보내도 되는 것은 사용자가 쓰는 방이 아닌 다른 방에 글만 넣기다(값 넣기와 전송 단추는 초점을 옮기지 않는다).
    그 방 창이 닫혀 있으면 열어도 된다(2026-12-07 사용자 요청) — 단 사용자가 쓰는 창(focusWin)을 읽었고 그 창이
    본창이 아닐 때만(열기는 본창 목록의 줄을 고르고 검색 칸을 닫는다 — 사용자가 본창을 쓰는 중이면 그 창을 건드리게 된다).
    열기는 본창에 잠깐 초점을 주므로 키 입력이 멎었을 때만 하고(quiet_gate), 연 뒤 쓰던 창으로 초점을 돌려놓는다(kakao-open-ui.js가
    초점을 가져가기 직전에 다시 읽은 창으로 — 여기서 본 focusWin은 기다리는 동안 낡을 수 있어 판정에만 쓴다).
    사진과 파일(열기 시트가 초점을 가져가 치던 글·Return이 파일 고르기로 간다)·답장 메뉴(메뉴가 키를 받는다)·
    멘션(그 창을 주 창으로 두고 키를 보내는 동안 치던 글이 우리 글에 섞여 다른 방으로 나갈 수 있다)·공지·창만 열기는 기다린다."""
    if prep.get('focusIsTarget') is not False:
        return 'SAME_ROOM 사용자가 지금 그 방 창을 쓰고 있다'
    if prep.get('mismatch'):
        return 'TWIN_WINDOW_OPEN 제목이 같은 다른 방 창이 열려 있다'
    fw = prep.get('focusWin')
    if not prep.get('open') and not (isinstance(fw, dict) and fw.get('frame')):
        return 'FOCUS_UNKNOWN 사용자가 쓰는 창을 못 읽어 연 뒤 초점을 돌려놓을 수 없다'
    if not prep.get('open') and isinstance(fw, dict) and fw.get('main'):
        return 'MAIN_IN_USE 사용자가 본창을 쓰는 중이라 목록에서 방을 열 수 없다'
    if a.open_only or a.notice or a.reply_to or a.mention or a.mention_user:
        return 'NEEDS_FOCUS 답장·멘션·공지·창 열기는 초점을 옮긴다'
    if any(kind != 'text' for kind, _ in a.items):
        return 'NEEDS_SHEET 사진·파일은 시트가 초점을 가져간다'
    return ''


def dispatch(a: argparse.Namespace, key: str, me: int) -> int:
    if a.open_only:
        emit(f"OPEN_OK {a.window} {'OPENED' if a.window in OPENED else 'ALREADY_OPEN'}")
        return 0
    if a.notice:
        return read_notice(a)
    if a.reply_to or a.mention:
        text = open(a.items[0][1], encoding='utf-8').read()
        if a.reply_to:
            ok, lines = send_reply(a, text, key, me)
        else:
            ok, lines = send_mention(a, text, key, me)
        emit('\n'.join(lines))
        return 0 if ok else 1
    groups: list[tuple[str, list[str]]] = []
    for kind, p in a.items:
        if kind != 'text' and groups and groups[-1][0] == kind:
            groups[-1][1].append(p)
        else:
            groups.append((kind, [p]))
    last = ''
    for kind, ps in groups:
        rc, last = send_text(a, kind, ps[0], key, me) if kind == 'text' else send_attachment(a, kind, ps, key, me)
        if rc:
            return rc
    emit('DRYRUN_OK' if a.dry_run else f'SENT_OK {last}')
    return 0


def read_notice(a: argparse.Namespace) -> int:
    """그 방의 공지(톡게시판)를 읽어 찍는다. 평소 방 열기에서는 부르지 않는다 — 공지를 확인하라고 할 때만."""
    low_gate(a, '공지 창 열기')
    uncover()
    res = borrow(a, '공지 창', lambda: osa('kakao-notice-ui.js', a.window, timeout=60))
    for part in res.get('banner') or []:
        emit('NOTICE_BANNER ' + json.dumps(part, ensure_ascii=False))
    for part in res.get('texts') or []:
        emit('NOTICE ' + json.dumps(part, ensure_ascii=False))
    for part in res.get('items') or []:
        emit('NOTICE_ITEM ' + json.dumps(part, ensure_ascii=False))
    if not res.get('ok'):
        # 시간 초과·오류면 공지 창이 열린 채 남는다 — 그 창만 닫는다(채팅 창·본창은 그대로)
        if res.get('step') in ('UI_TIMEOUT', 'AX_ERROR', 'UI_ERROR', 'NO_BOARD'):
            emit('NOTICE_CLEANUP ' + json.dumps(osa('kakao-notice-ui.js', a.window, '--close', timeout=30), ensure_ascii=False))
        emit(f"FAIL {res.get('step')}")
        return 1
    emit(f"NOTICE_OK {a.window} {len(res.get('texts') or [])}칸 공지{len(res.get('items') or [])}개")
    return 0


def mention_name(a: argparse.Namespace, key: str, me: int, user_id: int) -> str:
    """user id의 그 방 이름. 그 이름이 방에 하나뿐일 때만 돌려준다 — 고르기 창은 이름만 보여 같은 이름을 가리지 못한다."""
    link = Q(key, f"SELECT coalesce(linkId,0) FROM NTChatRoom WHERE chatId={a.chat_id}")
    link_id = int(link[0][0]) if link else 0
    nm = Q(key, "SELECT COALESCE(NULLIF(nickName,''), NULLIF(friendNickName,''), NULLIF(displayName,''), '') FROM NTUser "
                f"WHERE userId={int(user_id)} ORDER BY (linkId={link_id}) DESC LIMIT 1")
    name = str(nm[0][0]) if nm else ''
    if not name:
        raise RuntimeError(f'MENTION_USER_UNKNOWN {user_id}')
    if link_id:
        twins = Q(key, f"SELECT count(*) FROM NTUser WHERE linkId={link_id} AND userId<>{me} AND nickName={sql_str(name)}")
    else:
        twins = Q(key, f"SELECT count(DISTINCT m.authorId) FROM NTChatMessage m JOIN NTUser u ON u.userId = m.authorId "
                       f"WHERE m.chatId={a.chat_id} AND m.authorId<>{me} "
                       f"AND COALESCE(NULLIF(u.nickName,''), NULLIF(u.friendNickName,''), NULLIF(u.displayName,''), '')={sql_str(name)}")
    if int(twins[0][0]) > 1:
        raise RuntimeError(f'MENTION_DUPLICATE_NAME user={user_id} 같은 이름 {int(twins[0][0])}명 — 멘션 대신 그 사람 글에 --reply-to로 답장한다')
    return name


def send(chat_id: object, text: str, window: str | None = None, dry_run: bool = False, mentions: list[str] | None = None,
         reply_to: int | None = None, reply_fallback: bool = True, again: bool = False, profile: str = '',
         mention_users: list[int] | None = None) -> tuple[bool, list[str]]:
    """모듈로 부르는 글 보내기. (성공 여부, 낸 줄)을 돌려준다 — 끝 줄이 판정(SENT_OK·REPLY_OK·DRYRUN_OK·SEND_DUPLICATE·FAIL)."""
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(text)
        path = f.name
    argv = ['--chat-id', str(int(str(chat_id))), '--file', path, '--dry-run' if dry_run else '--send']
    if profile:
        argv += ['--profile', profile]
    if window:
        argv += ['--window', window]
    for name in mentions or []:
        argv += ['--mention', name]
    for uid in mention_users or []:
        argv += ['--mention-user', str(uid)]
    if reply_to:
        argv += ['--reply-to', str(reply_to)] + (['--reply-fallback'] if reply_fallback else [])
    if again:
        argv.append('--again')
    try:
        rc = run(argv)
    finally:
        os.unlink(path)
    return rc == 0, list(OUT)


def cli(argv: list[str] | None = None) -> int:
    """명령으로 돌 때의 진입점: 줄을 바로 찍으며 한 번 실행한다(얇은 문들도 이 함수를 부른다)."""
    global cli_mode
    cli_mode = True
    return run(argv)


def main() -> int:
    return cli()


def send_text(a: argparse.Namespace, _kind: str, p: str, key: str, me: int) -> tuple[int, str]:
    msg = open(p, encoding='utf-8').read()
    path = os.path.abspath(p)
    lines: list[str] = []
    if not prof.agent_only:
        uncover()
    came = front_came(a, '글 넣기', sheet=False)
    if came:
        emit(f"FAIL {came['step']} — 실행 도중 사용자가 이 카톡을 쓰기 시작했다({a.front_wait:g}초 기다림). 보내지 않았다")
        return 1, ''
    if a.dry_run:
        res = with_window(a, lambda: text_ui(a, path, 'set'), lines)
        emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
        if not res.get('ok'):
            # BOX_NOT_EMPTY 등: 우리가 넣은 글이 아니므로 지우지 않는다
            emit(f"FAIL {res.get('step')}")
            return 1, ''
        cl = ui(a.window, path, 'clear')
        emit(json.dumps(cl, ensure_ascii=False))
        if not cl.get('ok'):
            emit('FAIL CLEAR')
            return 1, ''
        return 0, ''

    start = int(time.time()) - 2
    before = max_log(a, key)
    res = with_window(a, lambda: ime_retry(lambda: text_ui(a, path, 'send')), lines)
    emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
    if not res.get('ok'):
        if res.get('step') not in DIRTY_STEPS:
            emit(f"FAIL {res.get('step')}")
            return 1, ''
        # 넣다 만 글이 입력칸에 남아 다음 보내기를 막지 않게 비운다(우리 글일 때만). UI 오류여도 실제로 나갔을 수 있어 DB도 본다.
        emit(json.dumps(ui(a.window, path, 'clear'), ensure_ascii=False))
    cover(res)
    head = msg[:40]
    # DB에는 보통 1초 안에 들어온다 — 0.3초 간격으로 본다(누른 뒤 15초, UI 단계가 실패했으면 6초까지)
    deadline = time.time() + (15 if res.get('ok') else 6)
    while time.time() < deadline:
        rows = Q(key, f"SELECT logId, sentAt, coalesce(message,'') FROM NTChatMessage WHERE chatId={a.chat_id} "
                               f"AND authorId={me} AND sentAt>={start} AND logId>{before} AND logId<{PENDING} "
                               f"AND substr(message,1,{len(head)})={sql_str(head)} ORDER BY logId DESC LIMIT 1")
        if rows:
            log_id, sent_at, message = rows[0]
            emit('TEXT_OK', kst(sent_at), f'logId={log_id}')
            # 나갔다는 것만으로는 내용을 보증하지 않는다 — DB 글 전체를 파일과 대조한다
            if not same_text(message, msg):
                emit(f'FAIL CONTENT_MISMATCH 글은 나갔다(logId {log_id}) — DB {len(str(message))}자, 파일 {len(msg)}자. 다시 보내지 마라')
                return 1, ''
            emit('CONTENT SAME')
            receipt(a, log_id, str(message), msg)
            return 0, kst(sent_at)
        time.sleep(0.3)
    if not res.get('ok'):
        emit(f"FAIL {res.get('step')}")
        return 1, ''
    # 창 이름이 --chat-id 방과 달라 다른 방으로 나갔는지 본다(같은 이름 창·나와의 채팅 혼동)
    other = Q(key, f"SELECT chatId, logId FROM NTChatMessage WHERE authorId={me} AND sentAt>={start} "
                            f"AND chatId<>{a.chat_id} AND logId<{PENDING} AND substr(message,1,{len(head)})={sql_str(head)} "
                            f"ORDER BY logId DESC LIMIT 1")
    if other:
        emit(f'FAIL WRONG_ROOM chat={other[0][0]} logId={other[0][1]} — 창 「{a.window}」은 chat {a.chat_id}가 아니다. 다시 보내지 마라')
        return 1, ''
    emit('FAIL NOT_IN_DB', 'box_after', res.get('boxAfter'))
    return 1, ''


def send_attachment(a: argparse.Namespace, kind: str, paths: list[str], key: str, me: int) -> tuple[int, str]:
    copies: list[str] = []
    staged: list[str] = []
    try:
        for p in paths:
            dst, made = stage(p)
            staged.append(dst)
            if made:
                copies.append(dst)
    except FileExistsError as e:
        for c in copies:
            os.remove(c)
        emit(f'FAIL STAGE_CONFLICT {e} (같은 이름의 다른 파일이 있다)')
        return 1, ''
    n = len(staged)
    keep = False
    lines: list[str] = []
    try:
        # 이어진 사진·파일은 열기 시트에서 함께 골라 「N개 전송」 한 번으로 보낸다(사진은 「사진 N장」 묶음 하나, 파일은 파일마다 글 하나)
        types = set(TYPES[kind])
        if kind == 'attach':
            for p in staged:
                if p.lower().endswith(VIDEO_EXT):
                    lines.append(video_line(key, p))
                    types.add(3)  # 설정을 못 읽었거나 바뀌었어도 동영상으로 들어간 것을 실패로 세지 않는다
        if a.dry_run:
            res = with_window(a, lambda: attach_ui(a, 'check', staged), lines)
            emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
            if not res.get('ok'):
                emit(f"FAIL {res.get('step')}")
                return 1, ''
            return 0, ''

        before = max_log(a, key)
        start = int(time.time()) - 2
        res = with_window(a, lambda: attach_ui(a, 'send', staged), lines)
        emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
        if not res.get('ok'):
            emit(f"FAIL {res.get('step')}")
            return 1, ''
        for _ in range(30):
            rows = Q(key, f"SELECT logId, type, sentAt, message FROM NTChatMessage WHERE chatId={a.chat_id} "
                                   f"AND authorId={me} AND sentAt>={start} AND logId>{before} AND logId<{PENDING} "
                                   f"ORDER BY logId")
            bad = [r for r in rows if r[1] not in types]
            if bad:
                emit(f'FAIL TYPE_MISMATCH 보낸 것은 맞다(logId {bad[0][0]}) — type {bad[0][1]}, 기대 {sorted(types)}')
                return 1, ''
            if any(r[1] == 27 for r in rows) or len(rows) >= n:
                for log_id, typ, sent_at, message in rows:
                    emit(f'{kind.upper()}_OK type={typ}({MEDIA_TYPES.get(typ, "?")}) logId={log_id} {kst(sent_at)} {str(message)[:40]}')
                return 0, kst(rows[-1][2])
            time.sleep(1)
        keep = True
        emit(f'FAIL NOT_IN_DB — 다시 보내기 전에 DB로 그 방을 먼저 본다. 복사본은 남겨 둔다: {copies}')
        return 1, ''
    finally:
        if not keep:
            for c in copies:
                if os.path.exists(c):
                    os.remove(c)


def attach_ui(a: argparse.Namespace, mode: str, staged: list[str]) -> dict[str, object]:
    """사진·파일을 채팅 창에 붙인다(mode: check는 확인 시트까지 갔다 취소, send는 전송).

    「파일전송」 단추 길(kakao-attach-ui.js): 카톡을 앞으로 띄우지 않고 클립보드를 쓰지 않는다. 이름을 한 번에 넘겨 열기 시트에서
    함께 고르고 「N개 전송」을 한 번 누른다 — 사진은 「사진 N장」 묶음 하나, 파일은 파일마다 글 하나. 예전 --paste 호출도 이 길을 쓴다.
    """
    low_gate(a, '사진·파일 시트')
    names = [os.path.basename(p) for p in staged]
    uncover()
    res = borrow(a, '사진·파일 시트', lambda: osa('kakao-attach-ui.js', a.window, mode, *names, timeout=150 if len(names) > 1 else 90))
    if res.get('ok') and mode == 'send':
        # 시트가 닫혔다 — 올린 것이 DB에 들어오기를 기다리는 동안 보던 창을 가리고 있지 않게 한다
        cover(res)
    return res


def too_big(key: str, items: list[tuple[str, str]]) -> str:
    """파일 한도를 넘는 사진·파일이 있으면 FAIL 줄, 없으면 ''. 카톡 업로드 한도는 톡클라우드 사용자 1GB, 그 외 300MB
    (2026-12-08 사용자). 톡클라우드 여부는 그 계정 DB NTSetting drawer_userinfo의 plus. 단위가 1000인지 1024인지는 재지 않아 작은 쪽
    (1000 단위)으로 막는다. 카톡 화면을 건드리기 전에 본다."""
    files = [p for kind, p in items if kind != 'text']
    if not files:
        return ''
    try:
        row = Q(key, "SELECT stringValue FROM NTSetting WHERE key='drawer_userinfo'")
        plus = bool(json.loads(row[0][0]).get('plus')) if row and row[0][0] else False
    except (RuntimeError, ValueError, AttributeError):
        plus = False
    limit = 1_000_000_000 if plus else 300_000_000
    for p in files:
        size = os.path.getsize(p)
        if size > limit:
            return (f"FAIL TOO_BIG {os.path.basename(p)} {size / 1e6:.1f}MB — 이 계정 한도 {limit // 1_000_000}MB"
                    f"({'톡클라우드' if plus else '톡클라우드 아님'}). 보내지 않았다")
    return ''


def video_line(key: str, path: str) -> str:
    """그 계정의 「동영상 전송 시 원본으로 보내기」 설정으로 동영상 파일이 무엇으로 들어갈지 알린다.

    2026-12-08 DB 대조: 켜진 계정에서 맥으로 보낸 mp4는 모두 파일(type 18), 꺼진(줄 없음) 계정은 모두 동영상(type 3)."""
    name = os.path.basename(path)
    if not key:
        return f'VIDEO {name} — 설정을 안 읽음(열쇠 없음): 「동영상 원본으로 보내기」가 켜져 있으면 파일(18), 꺼져 있으면 동영상(3)'
    try:
        row = Q(key, "SELECT boolValue FROM NTSetting WHERE key='send_useoriginalvideo'")
    except RuntimeError as e:
        return f'VIDEO {name} — 설정을 못 읽음({e})'
    on = bool(row and int(row[0][0] or 0))
    return (f"VIDEO {name} → {'파일(type 18)' if on else '동영상(type 3)'} — 이 계정 「동영상 전송 시 원본으로 보내기」 "
            f"{'켜짐' if on else '꺼짐'}(카톡 설정 → 채팅 → 채팅 옵션)")


def receipt(a: argparse.Namespace, log_id: object, db_text: str, sent_text: str, emit_line: bool = True) -> str:
    """보낸 뒤 DB에 실제로 들어간 글로 SENT 줄을 만들고, 이 방의 마지막 글로 적어 둔다(같은 글 또 보내기 막기)."""
    E.dedupe_record(prof, a.chat_id, log_id, sent_text)
    line = E.sent_line(log_id, db_text)
    if emit_line:
        emit(line)
    return line


def max_log(a: argparse.Namespace, key: str) -> int:
    return int(Q(key, f"SELECT coalesce(max(logId),0) FROM NTChatMessage WHERE chatId={a.chat_id} "
                               f"AND logId<{PENDING}")[0][0])


def my_new(a: argparse.Namespace, key: str, me: int, before: int) -> list[list[Any]]:
    return Q(key, f"SELECT logId, type, scope, threadId, coalesce(attachment,''), coalesce(message,''), sentAt "
                           f"FROM NTChatMessage WHERE chatId={a.chat_id} AND authorId={me} AND logId>{before} "
                           f"AND logId<{PENDING} ORDER BY logId")


def leaked(a: argparse.Namespace, key: str, me: int, before: int, lines: list[str]) -> bool:
    """보내지 않아야 할 때(dry-run·실패) 내 새 글이 생겼는지 DB로 본다."""
    cover()
    time.sleep(3)
    new = my_new(a, key, me, before)
    if new:
        # 사람이 쓰는 계정이면 그 글은 사람이 직접 친 글일 수 있다 — 글은 적지 않고 글자 수만 적는다(logId로 DB에서 본다)
        lines.append(f'FAIL LEAKED {new[0][0]} — 보내지 않아야 했는데 내 새 글 {len(new)}개(첫 글 {len(str(new[0][5]))}자)')
        return True
    lines.append(f'DB_CHECK my_new=0 (logId>{before})')
    return False


def mention_ui(a: argparse.Namespace, path: str, mode: str) -> dict[str, object]:
    # 멘션은 이름마다 키 두 번(@·Return)과 「전송」 앞에서 사용자의 조합이 끝나기를 기다릴 수 있다
    budget = 30 + 15 * len(a.mention) + ime_wait() * (2 * len(a.mention) + 1)
    return borrow(a, '멘션', lambda: osa('kakao-mention-ui.js', a.window, path, mode, *a.mention, timeout=int(budget)))


def mention_lines(att: str, want: int, lines: list[str], log_id: object) -> bool:
    try:
        got = json.loads(att).get('mentions') or []
    except (json.JSONDecodeError, AttributeError):
        got = []
    for m in got:
        lines.append(f"MENTION_OK user_id={m.get('user_id')} len={m.get('len')} at={m.get('at')}")
    if len(got) != want:
        lines.append(f'FAIL MENTION_NOT_IN_DB 글은 나갔다(logId {log_id}) — mentions {len(got)}개, 기대 {want}개')
        return False
    return True


def send_mention(a: argparse.Namespace, text: str, key: str, me: int) -> tuple[bool, list[str]]:
    lines: list[str] = []
    uncover()
    # 멘션은 그 창을 카톡의 주 창으로 만든다(키가 주 창으로 간다) — 주 창이 아니었으면 창이 앞으로 나온다
    low_gate(a, '멘션')
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(text)
        path = f.name
    try:
        before = max_log(a, key)
        if a.dry_run:
            res = with_window(a, lambda: mention_ui(a, path, 'set'), lines)
            lines.append(json.dumps(res, ensure_ascii=False))
            if res.get('ok'):
                # 입력칸에 남은 값(칩 포함)과 똑같을 때만 kakao-send-ui.js clear가 비운다
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(str(res.get('value', '')))
                cleared = ui(a.window, path, 'clear')
                lines.append(json.dumps(cleared, ensure_ascii=False))
                if not cleared.get('ok'):
                    leaked(a, key, me, before, lines)
                    lines.append(f"FAIL CLEANUP {cleared.get('step')}")
                    return False, lines
            if leaked(a, key, me, before, lines):
                return False, lines
            lines.append('DRYRUN_OK' if res.get('ok') else f"FAIL {res.get('step')}")
            return bool(res.get('ok')), lines
        start = int(time.time()) - 2
        res = with_window(a, lambda: ime_retry(lambda: mention_ui(a, path, 'send')), lines)
        lines.append(json.dumps(res, ensure_ascii=False))
        cover(res)
        if not res.get('ok'):
            if leaked(a, key, me, before, lines):
                return False, lines
            lines.append(f"FAIL {res.get('step')}")
            return False, lines
        head = text.strip()[:40]
        for _ in range(15):
            rows = Q(key, f"SELECT logId, sentAt, message, coalesce(attachment,'') FROM NTChatMessage "
                                   f"WHERE chatId={a.chat_id} AND authorId={me} AND sentAt>={start} AND logId>{before} "
                                   f"AND logId<{PENDING} AND instr(message, {sql_str(head)})>0 ORDER BY logId DESC LIMIT 1")
            if rows:
                log_id, sent_at, message, att = rows[0]
                if not mention_lines(att, len(a.mention), lines, log_id):
                    return False, lines
                lines.append(f'TEXT logId={log_id} {str(message)[:80]!r}')
                # 멘션 글은 맨 앞에 멘션이 붙는다 — 끝이 파일 글과 같은지 본다
                if not str(message).replace('\r\n', '\n').strip().endswith(text.replace('\r\n', '\n').strip()):
                    lines.append(f'FAIL CONTENT_MISMATCH 글은 나갔다(logId {log_id}) — DB 글 끝이 파일과 다르다. 다시 보내지 마라')
                    return False, lines
                lines.append('CONTENT SAME')
                lines.append(receipt(a, log_id, str(message), text, emit_line=False))
                lines.append('SENT_OK ' + kst(sent_at))
                return True, lines
            time.sleep(1)
        lines.append(f"FAIL NOT_IN_DB box_after {res.get('boxAfter')} — 다시 보내기 전에 DB로 그 방을 먼저 본다")
        return False, lines
    finally:
        os.unlink(path)


# 답장할 수 있는 사진·동영상·파일 type → 답장 인용에 보일 말(파일은 「파일: <이름>」). 표에서는 「공유」 단추가 있고 글칸이 없는 말풍선이다
MEDIA_TYPES = {2: '사진', 27: '사진', 3: '동영상', 18: '파일'}
CTX_N = 5  # 앞뒤로 맞출 글 수(kakao-reply-ui.js K와 같다)


def sig_of(typ: int, message: str) -> str | None:
    """표 한 줄이 어떻게 보일지: 'T:<글>' 또는 'M'(사진·동영상·파일). 그 밖의 글(입장·이모티콘·지운 글 등)은 뺀다."""
    if typ in (1, 26) and message.strip():
        return 'T:' + message
    if typ in MEDIA_TYPES:
        return 'M'
    return None


def context(a: argparse.Namespace, key: str, older: bool) -> list[tuple[int, int, str, str]]:
    op, order = ('<', 'DESC') if older else ('>', 'ASC')
    out: list[tuple[int, int, str, str]] = []
    for lid, typ, msg in Q(key, f"SELECT logId, type, coalesce(message,'') FROM NTChatMessage WHERE chatId={a.chat_id} "
                                         f"AND logId{op}{a.reply_to} AND logId<9223372036854775807 ORDER BY logId {order} LIMIT 60"):
        s = sig_of(int(typ), str(msg))
        if s:
            out.append((int(lid), int(typ), str(msg), s))
    return out


def search_query(a: argparse.Namespace, key: str, message: str) -> str | None:
    """돋보기 검색어: 첫 줄 앞 30자. 그 방 DB에서 이 말이 들어간 글이 하나뿐일 때만 쓴다(검색은 가장 최근 것으로 간다).
    답장 글의 인용(attachment)도 검색에 걸린다 — 그 글에 답장이 달린 뒤에는 검색이 답장 쪽(최신)으로 간다. 그래서 attachment도 센다."""
    first = next((ln.strip() for ln in message.splitlines() if ln.strip()), '')[:30].strip()
    if len(first) < 2:
        return None
    n = int(Q(key, f"SELECT count(*) FROM NTChatMessage WHERE chatId={a.chat_id} "
                            f"AND (instr(coalesce(message,''), {sql_str(first)})>0 "
                            f"OR instr(coalesce(attachment,''), {sql_str(first)})>0)")[0][0])
    return first if n == 1 else None


def reply_target(a: argparse.Namespace, key: str, me: int) -> dict[str, object]:
    rows = Q(key, f"SELECT authorId, type, coalesce(message,''), sentAt, coalesce(scope,0), coalesce(threadId,0), "
                           f"coalesce(attachment,'') FROM NTChatMessage WHERE chatId={a.chat_id} AND logId={a.reply_to}")
    if not rows:
        raise RuntimeError(f'REPLY_TARGET_NOT_FOUND {a.reply_to}')
    author, typ, message, sent_at = int(rows[0][0]), int(rows[0][1]), str(rows[0][2]), int(rows[0][3])
    # 원글이 이미 스레드 댓글(scope 3)이면 그 글에 단 댓글은 같은 스레드(뿌리 threadId)로 들어갈 수 있다
    thread_root = int(rows[0][5] or 0) if int(rows[0][4] or 0) == 3 else 0
    media = typ in MEDIA_TYPES
    if not media and (typ not in (1, 26) or not message.strip()):
        raise RuntimeError(f'REPLY_TARGET_NOT_TEXT type={typ} (글·사진·동영상·파일만 답장할 수 있다 — 지운 글은 type에 16384가 더해진다)')
    # 화면 스크립트는 줄바꿈 종류(\r\n·\r·\n)를 가리지 않고 글을 맞춘다 — 같은 기준으로 센다. 다르게 세면 줄바꿈만 다른 글이 하나뿐인 글로 보인다
    one_nl = "replace(replace({}, char(13)||char(10), char(10)), char(13), char(10))".format
    same = 1 if media else int(Q(key, f"SELECT count(*) FROM NTChatMessage WHERE chatId={a.chat_id} "
                                               f"AND {one_nl('message')}={one_nl(sql_str(message))}")[0][0])
    older, newer = context(a, key, True), context(a, key, False)
    # 돋보기 검색어: 원글이 그 방에 하나뿐인 글이면 원글, 아니면(같은 내용·사진·파일) 가장 가까운 옆 글 중 하나뿐인 글(앞뒤 8개까지)
    query, anchor = (search_query(a, key, message), a.reply_to) if not media and same == 1 else (None, 0)
    if not query:
        near = [x for pair in zip(older[:8], newer[:8]) for x in pair] + older[len(newer[:8]):8] + newer[len(older[:8]):8]
        for lid, ntyp, msg, _s in near:
            if ntyp in (1, 26):
                query = search_query(a, key, msg)
                if query:
                    anchor = lid
                    break
    quotes: list[str] = []
    if media:
        quotes.append(MEDIA_TYPES[typ])
        try:
            fname = str(json.loads(str(rows[0][6] or '{}')).get('name') or '')
        except (json.JSONDecodeError, AttributeError):
            fname = ''
        if fname:
            quotes.append(fname)
    # 오픈채팅은 방(linkId)마다 이름이 다르다 — 그 방 linkId의 이름을 먼저, 없으면 아무 행이나
    link = Q(key, f"SELECT coalesce(linkId,0) FROM NTChatRoom WHERE chatId={a.chat_id}")
    link_id = int(link[0][0]) if link else 0
    nm = Q(key, f"SELECT COALESCE(NULLIF(nickName,''), NULLIF(displayName,''), NULLIF(friendNickName,''), '') "
                         f"FROM NTUser WHERE userId={author} ORDER BY (linkId={link_id}) DESC LIMIT 1")
    return {'text': '' if media else message, 'author': nm[0][0] if nm else '', 'self': author == me, 'sentAt': kst(sent_at),
            'threadRoot': thread_root, 'kind': 'media' if media else 'text', 'type': typ, 'dup': same > 1, 'same': same,
            'before': [s for *_x, s in older[:CTX_N]], 'after': [s for *_x, s in newer[:CTX_N]],
            'search': query, 'anchor': anchor, 'quotes': quotes}


def reply_ui(a: argparse.Namespace, mode: str, target_path: str, msg_path: str | None = None) -> dict[str, object]:
    call = lambda: osa('kakao-reply-ui.js', a.window, mode, target_path, *([msg_path] if msg_path else []), timeout=int(240 + ime_wait()))  # noqa: E731
    # close·restore는 답장 「닫기」·검색 단추만 누른다(초점을 가져가지 않는다)
    return borrow(a, '답장 메뉴', call) if mode in ('open', 'set', 'send') else call()


def reply_link(row: list[Any], log_id: int, thread_root: int = 0) -> str | None:
    _lid, _typ, scope, thread, att = row[:5]
    if int(scope or 0) == 3 and int(thread or 0) == int(log_id):
        return 'threadId'
    if thread_root and int(scope or 0) == 3 and int(thread or 0) == int(thread_root):
        return 'threadId(root)'
    try:
        if int(json.loads(str(att)).get('src_logId') or 0) == int(log_id):
            return 'src_logId'
    except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
        pass
    return None


def reply_fallback(a: argparse.Namespace, text: str, key: str, me: int, why: str,
                   lines: list[str]) -> tuple[bool, list[str]]:
    """--reply-fallback: 답장을 못 붙였고 입력칸을 비운 것까지 확인한 뒤, 같은 글을 답장 없이 보낸다.
    끝 줄 SENT_OK·DRYRUN_OK 뒤에 REPLY_FALLBACK=<이유>를 붙여, 끝 줄만 봐도 답장이 아니라는 것을 안다."""
    lines.append(f'REPLY_FALLBACK {why} — 답장을 못 붙여 답장 없이 보통 글로 보낸다')
    if a.mention:
        ok, more = send_mention(a, text, key, me)
        lines.extend(more)
    else:
        emit('\n'.join(lines))  # send_text는 바로 찍는다 — 순서를 지키려고 먼저 내보낸다
        lines = []
        with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write(text)
            path = f.name
        try:
            rc, last = send_text(a, 'text', path, key, me)
        finally:
            os.unlink(path)
        ok = rc == 0
        if ok:
            lines.append('DRYRUN_OK' if a.dry_run else f'SENT_OK {last}')
    if ok and lines and (lines[-1].startswith('SENT_OK') or lines[-1] == 'DRYRUN_OK'):
        lines[-1] += f' REPLY_FALLBACK={why}'
    return ok, lines


def send_reply(a: argparse.Namespace, text: str, key: str, me: int) -> tuple[bool, list[str]]:
    lines: list[str] = []
    try:
        target = reply_target(a, key, me)
    except RuntimeError as e:
        if not a.reply_fallback:
            return False, [f'FAIL {e}']
        return reply_fallback(a, text, key, me, str(e).split()[0], [f'FAIL_REPLY {e}'])
    lines.append(f"TARGET logId={a.reply_to} self={target['self']} at={target['sentAt']} kind={target['kind']} type={target['type']} "
                 f"same={target['same']} search={target['search']!r} anchor={target['anchor']} {str(target['text'])[:40]!r}")
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump({k: target[k] for k in ('text', 'author', 'self', 'kind', 'dup', 'before', 'after', 'search', 'quotes')}, f, ensure_ascii=False)
        tpath = f.name
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(text)
        mpath = f.name
    try:
        before = max_log(a, key)
        mode = 'set' if a.dry_run else 'send'
        # 말풍선 메뉴는 창을 위로 올린다. 마지막 누름이 보통 창이면 화면 스크립트가 메뉴를 고른 직후 숨겼다 보여 다시 내린다.
        # 화면 키보드 판 위면 그렇게 해도 다시 올라와 깜빡이기만 하므로 건드리지 않게 하고(KAKAO_NO_LOWER), 조작이 끝난 뒤 cover()가 숨긴다
        # 사람이 안 쓰는 계정은 숨겼다 바로 보이지 않는다 — 늘 건드리지 않게 하고 화면 스크립트가 「전송」 뒤에 숨긴다
        os.environ['KAKAO_NO_LOWER'] = '1' if low_gate(a, '답장 메뉴') or prof.agent_only else '0'
        # 메뉴는 원글을 찾은 뒤에 뜬다 — 그 앞에서 남은 기다림만큼 한 번 더 본다(kakao-ax.js awaitLow)
        os.environ['KAKAO_LOW_UNTIL'] = f"{RUN['low_until']:.1f}" if prof.agent_only and prof.osk and RUN.get('low_until') and not RUN.get('borrow') else ''
        os.environ['KAKAO_CLICK_PY'] = str(E.click.__file__) if prof.osk else ''
        uncover()
        if a.mention:
            res = with_window(a, lambda: reply_ui(a, 'open', tpath), lines)
            lines.append(json.dumps(res, ensure_ascii=False))
            if res.get('ok'):
                res = ime_retry(lambda: mention_ui(a, mpath, mode))
                lines.append(json.dumps(res, ensure_ascii=False))
                if res.get('ok') and not a.dry_run:  # 돋보기로 옛 글 묶음을 불렀으면 최신 글로 돌려놓는다
                    lines.append(json.dumps(reply_ui(a, 'restore', tpath), ensure_ascii=False))
        else:
            res = with_window(a, lambda: ime_retry(lambda: reply_ui(a, mode, tpath, mpath)), lines)
            lines.append(json.dumps(res, ensure_ascii=False))
        if res.get('step') in ('REPLY_ALREADY_OPEN', 'BOX_NOT_EMPTY'):
            lines.append(f"FAIL {res.get('step')}")
            return False, lines
        if a.dry_run or not res.get('ok'):
            closed = reply_ui(a, 'close', tpath)
            lines.append(json.dumps(closed, ensure_ascii=False))
            if not closed.get('ok'):
                leaked(a, key, me, before, lines)
                lines.append(f"FAIL CLEANUP {closed.get('step')}")
                return False, lines
            if leaked(a, key, me, before, lines):
                return False, lines
            if not res.get('ok'):
                # 조합이 안 끝나서 못 보낸 것은 답장을 못 붙인 것이 아니다 — 보통 글로 바꿔 보내지 않는다
                if a.reply_fallback and res.get('step') != 'IME_BUSY':
                    # 답장을 닫고 입력칸 0자·내 새 글 0개를 방금 확인했다
                    return reply_fallback(a, text, key, me, str(res.get('step')), lines)
                lines.append(f"FAIL {res.get('step')}")
                return False, lines
            lines.append('DRYRUN_OK')
            return True, lines
        cover(res)
        head = text.strip()[:20]
        for _ in range(15):
            mine = [r for r in my_new(a, key, me, before) if head in str(r[5])]
            for row in mine:
                how = reply_link(row, a.reply_to, int(str(target.get('threadRoot') or 0)))
                if not how:
                    continue
                lines.append(f'REPLY_LINK {how} type={row[1]} scope={row[2]} threadId={row[3]}')
                if a.mention and not mention_lines(str(row[4]), len(a.mention), lines, row[0]):
                    return False, lines
                body = str(row[5]).replace('\r\n', '\n').strip()
                want = text.replace('\r\n', '\n').strip()
                if not (body.endswith(want) if a.mention else body == want):
                    lines.append(f'FAIL CONTENT_MISMATCH 답장은 나갔다(logId {row[0]}) — DB 글이 파일과 다르다. 다시 보내지 마라')
                    return False, lines
                lines.append('CONTENT SAME')
                lines.append(receipt(a, row[0], str(row[5]), text, emit_line=False))
                # 일반 채팅은 「답장」(type 26 + src_logId), 오픈채팅은 「댓글」(스레드, scope 3 + threadId)
                lines.append(f"REPLY_OK logId={row[0]} to={a.reply_to} as={'댓글' if how.startswith('threadId') else '답장'}")
                return True, lines
            if mine:
                lines.append(f'FAIL REPLY_NOT_LINKED 글은 나갔다(logId {mine[0][0]}) — 답장 연결 없음 '
                             f'type={mine[0][1]} scope={mine[0][2]} threadId={mine[0][3]}')
                return False, lines
            time.sleep(1)
        lines.append(f"FAIL NOT_IN_DB box_after {res.get('boxAfter')} — 다시 보내기 전에 DB로 그 방을 먼저 본다")
        return False, lines
    finally:
        os.unlink(tpath)
        os.unlink(mpath)


if __name__ == '__main__':
    sys.exit(main())
