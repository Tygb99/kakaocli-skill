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
  --attach    : 보낼 파일(여러 번 쓸 수 있다). DB에서 type 18(파일)로 확인한다.
                글·사진·파일은 적은 순서대로 보낸다. 사진이 이어지면 한 번에 붙여 「사진 N장」 묶음(type 27),
                파일은 하나씩 보낸다.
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
  --quiet-gate: 채팅 창을 새로 열거나 답장 메뉴·공지 창을 띄우는 일은 사용자의 마지막 키 입력 뒤 이 초(기본 15)가 지났을 때만 한다.
                그 전에 하면 창이 보던 창 위에 뜬다. --quiet-wait초(기본 120)까지 기다리고, 그래도 키 입력이 이어지면 FAIL QUIET_TIMEOUT.
                이미 뒤에 열려 있는 창에 글·사진·파일을 보내는 일은 기다리지 않는다(아무것도 위로 올라오지 않는다).
  --front-wait: 대상 카톡이 맨 앞 앱이고 지금 보내면 사용자를 방해하는 경우(위 FRONT_SAFE가 아닌 경우) 이 초만큼 기다린다(기본 20).
                끝까지 앞이면 FAIL APP_IS_FRONT — 쓰는 중인 앱에서 창을 열면 치던 글이 다른 방으로 갈 수 있다.
  --bundle-id·--pid : 프로필 없이 대상 앱을 직접 고를 때. --pid의 번들 ID가 다르면 UI 스크립트가 WRONG_APP으로 멈춘다.
  --me        : 내 user id. 없으면 프로필·환경변수의 값. 전송 확인·답장 원글 확인·새 글 검사에 쓴다.
카톡 창이 보던 창 위로 올라오지 않게 한다(kakao-stage-ui.js 머리말에 실측): 카톡을 앞으로 띄우지 않고, 클립보드를 쓰지 않고,
  다른 앱 창을 건드리지 않고, 창을 옮기거나 최소화하지 않는다. 보던 창 아래에 이미 열려 있는 채팅 창에는 글·파일 시트·닫기를 해도
  아무것도 위로 올라오지 않는다. 새 창은 사용자가 방금 키를 눌렀을 때만 위에 뜨므로, 창을 여는 일은 조용할 때까지 기다렸다 한다(--quiet-gate).
  답장의 말풍선 메뉴는 그 창을 잠깐 위로 올린다 — 메뉴를 고른 직후 카톡을 숨겼다 보여 다시 내린다.
  끝 줄 앞의 STAGE 줄이 정리 결과다(CLEAR·LOWERED, 아직 위에 있으면 STILL_COVERED와 뒷정리 시작).
  대상 카톡이 꺼져 있으면 뒤에서 숨긴 채 켠다(프로필에 app이 있을 때, --no-launch면 켜지 않는다).
  대상 카톡이 맨 앞 앱이면(사용자가 그 카톡을 쓰는 중) 다른 방의 이미 열려 있는 창에 글만 넣는다(FRONT_SAFE). 사용자가 쓰는 그 방이거나,
  창을 열어야 하거나, 사진·파일·답장·멘션이면 --front-wait초 기다렸다가 그래도 쓰는 중이면 FAIL APP_IS_FRONT(보내지 않는다).
같은 앱에는 한 번에 하나만 보낸다(잠금 파일). 30초 넘게 앞 전송이 안 끝나면 FAIL SEND_BUSY(자동 재전송 없음).
사진·파일은 채팅 창의 「파일전송」 단추로 보낸다(kakao-attach-ui.js). 파일전송은 ~/Downloads 아래 파일만 받으므로 다른 곳의 파일은
~/Downloads에 같은 이름으로 잠깐 복사하고 끝나면 지운다. 같은 이름의 다른 파일이 있으면 덮지 않고 멈춘다(STAGE_CONFLICT).
--paste는 예전 호출용 별칭이다(같은 「파일전송」 길).
글은 보낸 뒤 DB에 남은 글 전체를 파일과 글자 대조해 CONTENT SAME을 찍고, DB 글로 SENT <logId> len=… sha=… first="…" 줄을 남긴다
(다르면 FAIL CONTENT_MISMATCH). 파일이 낡은 글이면 낡은 글이 SAME으로 나간다 — 보낼 글은 보내기 직전에 새로 쓰고 미리보기로 확인한다.
창 이름이 --chat-id 방과 달라 다른 방으로 나갔으면 FAIL WRONG_ROOM chat=<실제 방>(다시 보내지 않는다).
끝 줄: SENT_OK <KST> | REPLY_OK logId=… to=… | DRYRUN_OK | OPEN_OK … | NOTICE_OK … | FOUND <n> | PREVIEW_ONLY | SEND_DUPLICATE … | FAIL <단계>
종료 코드: 0 성공, 1 실패, 2 미리보기, 3 같은 글 또 보내기 막음.
모듈로: run([...인자]) → 종료 코드, 낸 줄은 OUT.  send(chat_id, text, ...) → (성공 여부, 줄 목록).
권한: 손쉬운 사용(System Events), 전체 디스크 접근(DB 확인).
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
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kakao_engine as E  # noqa: E402

DOWNLOADS = os.path.expanduser('~/Downloads')
TYPES = {'photo': (2, 27), 'attach': (18,)}
PENDING = 9223372036854775807  # 보내는 중인 글의 임시 logId(INT64 최대) — 확인할 때 뺀다
# 넣기가 실패한 뒤 입력칸에 우리 글이 남을 수 있고, 실제로는 나갔을 수도 있는 단계 — 지우고 입력칸 0자를 확인한 뒤 DB를 본다
DIRTY_STEPS = ('VALUE_MISMATCH', 'LOST_AFTER_SET', 'AX_ERROR', 'UI_ERROR', 'NO_SEND_BUTTON', 'UI_TIMEOUT')


def same_text(got: object, want: str) -> bool:
    n = lambda s: str(s).replace('\r\n', '\n').replace('\r', '\n').strip()  # noqa: E731
    return n(got) == n(want)


prof: E.Profile
cli_mode = False
OUT: list[str] = []
OPENED: set[str] = set()   # 이번 실행에서 연 창 제목. ''는 오픈프로필 대화 목록 창
_held: list[str] = []


def emit(*parts: object) -> None:
    """줄을 OUT에 쌓는다. 명령으로 돌 때는 한 줄 늦게 찍는다 — 끝 줄(판정) 앞에 STAGE 줄을 끼워 넣을 수 있게."""
    for line in ' '.join(str(p) for p in parts).split('\n'):
        OUT.append(line)
        if cli_mode:
            if _held:
                print(_held.pop(), flush=True)
            _held.append(line)


def flush_held(before_last: str = '') -> None:
    if before_last:
        OUT.insert(max(len(OUT) - 1, 0), before_last)
        if cli_mode:
            print(before_last, flush=True)
    if cli_mode and _held:
        print(_held.pop(), flush=True)


def Q(key: str, sql: str) -> list[list[Any]]:
    return prof.q(key, sql)


osa = E.osa


def ui(title: str, path: str, mode: str) -> dict[str, object]:
    return osa('kakao-send-ui.js', title, path, mode)


def list_place(a: argparse.Namespace) -> tuple[str, str, bool]:
    """--chat-id 방이 본창 목록 어느 쪽(오픈채팅 = linkId > 0)의 몇 번째 줄쉼인지, 그리고 묶음 줄 안의 방인지. 모르면 ''.

    kakao-open-ui.js가 목록을 다 읽지 않고 그 줄 근처만 읽게 하는 힌트다(다 읽으면 655줄에 약 80초).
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


def open_window(a: argparse.Namespace) -> dict[str, object]:
    # 줄 번호 짐작이 빗나가면 목록을 다 읽는다 — 655줄에 한 번 약 80초라(2026-11-18 실측) 쪽 바꾸기·스크롤까지 더해 90초를 넘길 수 있다.
    side, near, in_folder = list_place(a)
    if in_folder and not a.via:
        # 묶음 줄(조용한 채팅방) 안의 방은 본창 목록에 줄이 없다 — 목록을 다 읽어도(약 80초) 못 찾는다.
        # 내 오픈프로필로 온 1:1(via)도 묶음 안이지만, 프로필 줄 → 대화 목록 창을 거쳐 연다.
        return {'ok': False, 'step': 'ROOM_IN_FOLDER'}
    hint = a.open_hint or a.room_hint
    res: dict[str, object] = {'ok': False, 'step': 'QUIET_TIMEOUT'}
    deadline = time.time() + a.quiet_wait
    while True:
        # 새 창은 사용자가 방금 키를 눌렀으면 보던 창 위에 뜬다 — 조용할 때만 연다. 화면 스크립트도 Return 직전에 한 번 더 본다
        if not quiet_gate(a, '채팅 창 열기', max(deadline - time.time(), 0)):
            return res
        # 같은 이름 줄이 여럿인데 고를 말이 없으면 차례(nth)로 고른다 — 근처만 읽으면 줄을 하나만 찾아 차례가 무시되므로 이름을 모두 읽게 한다
        res = osa('kakao-open-ui.js', a.window, 'open', hint, a.via, side, near if hint or a.twins < 2 else '', a.nth, timeout=240)
        if res.get('step') == 'AMBIGUOUS' and not hint and a.kind == 'self':
            hint = 'badge me'
            continue
        if res.get('step') not in ('RETURN_NOT_QUIET', 'VIA_RETURN_NOT_QUIET'):
            break
    if res.get('step') == 'OPENED':
        OPENED.add(a.window)
    if res.get('viaStep') == 'PRESSED_LIST':
        OPENED.add('')
    return res


def quiet_gate(a: argparse.Namespace, what: str, wait: float | None = None) -> bool:
    """사용자의 마지막 키 입력 뒤 --quiet-gate초가 지날 때까지 기다린다(최대 --quiet-wait초). 못 기다리면 FAIL 줄을 내고 False."""
    ok, waited = E.wait_quiet(a.quiet_gate, a.quiet_wait if wait is None else wait)
    if waited >= 0.5:
        emit(f'QUIET waited={waited:.1f}s for={what}')
    if not ok:
        emit(f'FAIL QUIET_TIMEOUT {what}: 키 입력이 이어져 조용해지지 않았다 — 지금 하면 카톡 창이 보던 창 위에 뜬다. 하지 않았다')
    return ok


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


def preview(a: argparse.Namespace, items: list[tuple[str, str]]) -> int:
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
    ap.add_argument('--quiet-gate', type=float, default=15.0,
                    help='창을 여는 동작은 마지막 키 입력 뒤 이 초가 지났을 때만 한다(그 전에 열면 창이 보던 창 위에 뜬다)')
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
    _held.clear()
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        rc = prepare(ap, a)
    finally:
        flush_held()
    return rc


def prepare(ap: argparse.ArgumentParser, a: argparse.Namespace) -> int:
    """카톡을 건드리기 전 단계: 계정·인자 확인, 방 제목 읽기, 미리보기, 같은 글 막기. 통과하면 잠금을 잡고 staged로 넘긴다."""
    global prof
    try:
        prof = E.load_profile(a.profile)
    except RuntimeError as e:
        emit(f'FAIL {e}')
        return 1
    if a.bundle_id:
        prof.bundle_id = a.bundle_id
    a.items = a.items or []
    a.via, a.room_hint, a.kind, a.twin, a.nth, a.twins = '', '', '', False, '', 0
    a.last_text, a.twin_same_last = '', False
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
        for _kind, p in a.items:
            if not os.path.isfile(p):
                emit(f'FAIL NO_SUCH_FILE {p}')
                return 1

    me = int(a.me or prof.user_id() or 0)
    key = ''
    need_db = look or a.send or special or not a.window
    if me or need_db:
        if not me:
            emit('FAIL NO_USER_ID (--me, 프로필의 user_env, 또는 KAKAO_USER_ID)')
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
    if key and a.chat_id is not None:
        try:
            room = E.room_info(prof, key, me, a.chat_id)
        except RuntimeError as e:
            emit(f'FAIL {e}')
            return 1
        a.via, a.room_hint, a.kind, a.twin, a.nth, a.twins = room['via'], room['hint'], room['kind'], room['twin'], room['nth'], room['twins']
        a.last_text, a.twin_same_last = room['last_text'], room['twin_same_last']
        if not a.window or (room['via'] and E.nfc(a.window) == E.nfc(room['via'])):
            a.window = room['title']
        if a.mention_user:
            try:
                a.mention = a.mention + [mention_name(a, key, me, uid) for uid in a.mention_user]
            except RuntimeError as e:
                emit(f'FAIL {e}')
                return 1
    if not a.window:
        emit('FAIL NO_WINDOW_TITLE 방 제목을 DB에서 못 정했다 — --window로 준다')
        return 1
    if not act and not a.send and not a.dry_run:
        return preview(a, a.items)
    if a.twin and (a.twin_same_last or not a.last_text):
        # 창은 제목으로 고르고, 제목이 같은 방은 「이 방에만 있는 최근 글이 창 안에 있는가」로 가린다 — 그런 글이 없으면 가릴 방법이 없다.
        # 2026-12-07 마지막 글 하나만 대조하던 때, 두 방의 마지막 글이 같자 다른 방 창에서도 「같다」고 나와 글이 그 방으로 나갔다
        emit(f'FAIL TWIN_NO_UNIQUE_TEXT 제목이 「{a.window}」인 다른 방과 가릴 글(이 방에만 있는 최근 글자 글)이 없다. 보내지 않았다')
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
            if waited:
                emit('SEND_LOCK_WAITED 앞 전송이 끝나기를 기다렸다 보냄')
            return staged(a, key, me)
    except TimeoutError as e:
        emit(f'FAIL SEND_BUSY {e} — 보내지 않았다(자동 재전송 없음)')
        return 1


def twin_check(a: argparse.Namespace) -> bool:
    """열려 있는 그 제목 창이 이 방의 창인가 — 이 방에만 있는 최근 글(a.last_text)이 창 안에 있는 창이 정확히 하나인가.
    방금 연 창은 글이 조금 늦게 차므로 몇 번 다시 본다."""
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(a.last_text)
    try:
        for _ in range(4):
            if osa('kakao-stage-ui.js', 'prep', a.window, f.name, 'keep', timeout=60).get('open'):
                return True
            time.sleep(0.5)
        return False
    finally:
        os.unlink(f.name)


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
            if not (prof.agent_only and a.last_text):
                return {'ok': False, 'step': 'AMBIGUOUS_TWIN'}
            a.nth = f'{attempt % a.twins}/{a.twins}'
        res = open_window(a)
        if not res.get('ok') or not (a.twin and a.last_text):
            return res
        if twin_check(a):
            return res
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
    os.environ['KAKAO_QUIET_GATE'] = f'{a.quiet_gate:g}'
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
        if not quiet_gate(a, '카톡 켜기'):
            return 1
        pid, step = E.launch(prof)
        emit(f'LAUNCH {step} pid={pid}')
        if step != 'READY':
            emit(f'FAIL APP_{step}' if step == 'APP_NOT_RUNNING' else f'FAIL LAUNCH {step}')
            return 1
        launched = True
    expect = ''
    if a.twin or (prof.agent_only and a.last_text):
        # 창 제목만 믿지 않는다: 제목이 같은 방이 또 있거나 사람이 안 쓰는 계정이면, 열려 있는 그 제목 창이 이 방의 창인지 창 안 글로 대조한다.
        # 사람이 안 쓰는 계정이면 맞지 않는 창은 닫고 목록에서 다시 연다
        with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write(a.last_text)
            expect = f.name
    try:
        prep = osa('kakao-stage-ui.js', 'prep', a.window, *([expect, 'close-others' if prof.agent_only else 'keep'] if expect else []), timeout=60)
    finally:
        if expect:
            os.unlink(expect)
    if not prep.get('ok'):
        emit(json.dumps(prep, ensure_ascii=False))
        emit(f"FAIL STAGE_{prep.get('step')}")
        return 1
    front_safe = False
    if prep.get('front'):
        # 사용자가 이 카톡을 앞에 두고 쓰는 중이다 — 쓰는 방은 건드리지 않고, 다른 방의 열린 창에는 글만 넣는다(2026-12-07 사용자 요청)
        why = front_plan(prep, a)
        if why:
            if not E.wait_not_front(pid, a.front_wait):
                emit(f'FAIL APP_IS_FRONT {why} — 사용자가 이 카톡을 쓰는 중이다({a.front_wait:g}초 기다림). 보내지 않았다')
                return 1
            prep = osa('kakao-stage-ui.js', 'prep', a.window, timeout=60)
            if prep.get('front') or not prep.get('ok'):
                emit('FAIL APP_IS_FRONT 다시 쓰기 시작했다. 보내지 않았다')
                return 1
        else:
            front_safe = True
            emit('FRONT_SAFE 사용자가 이 카톡을 쓰는 중 — 다른 방의 열려 있는 창에 글만 넣는다(창을 열거나 닫지 않고 초점·순서를 건드리지 않는다)')
    if not front_safe and (prep.get('hidden') or prep.get('mainMin')):
        # 숨겨진 앱을 보이거나 최소화된 본창을 펴면 창이 다시 놓인다 — 조용할 때만
        if not quiet_gate(a, '숨겨진 카톡 보이기'):
            return 1
        emit(json.dumps(osa('kakao-stage-ui.js', 'show', timeout=30), ensure_ascii=False))
    rehide = bool(prep.get('hidden')) and not launched
    keep = prof.keep_open or a.keep_open or a.open_only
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
            if not opened.get('ok'):
                emit(f"FAIL WINDOW_OPEN_FAILED {opened.get('step')}")
                return 1
        elif a.open_only:
            emit(json.dumps({'ok': True, 'step': 'ALREADY_OPEN'}))
        return dispatch(a, key, me)
    finally:
        close_now = a.window in OPENED and not keep
        fin = osa('kakao-stage-ui.js', 'finish', a.window, '1' if close_now else '0', '1' if rehide else '0',
                  '1' if '' in OPENED and not keep else '0', f'{a.quiet_gate:g}', timeout=30)
        note = {**fin, 'prep': {k: prep.get(k) for k in ('hidden', 'mainMin', 'covered') if prep.get(k)}}
        if fin.get('step') == 'STILL_COVERED' and not prep.get('covered'):
            # 이번 실행이 올린 창이 아직 위에 있다(키 입력이 이어져 못 내렸다) — 조용해지면 내리는 뒷정리를 따로 띄운다
            subprocess.Popen(['osascript', '-l', 'JavaScript', os.path.join(HERE, 'kakao-stage-ui.js'), 'settle', '180', f'{a.quiet_gate:g}'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            note['settle'] = 'started'
        flush_held('STAGE ' + json.dumps(note, ensure_ascii=False))


def front_plan(prep: dict[str, object], a: argparse.Namespace) -> str:
    """대상 카톡이 맨 앞 앱일 때 지금 보내도 되는가. 되면 '', 기다려야 하면 그 까닭.
    보내도 되는 것은 하나뿐이다: 사용자가 쓰는 방이 아닌 다른 방의, 이미 열려 있는 창에 글만 넣기(값 넣기와 전송 단추는 초점을 옮기지 않는다).
    창을 새로 열기(본창 목록에 초점을 줘야 한다)·사진과 파일(시트가 초점을 가져간다)·답장 메뉴·멘션(그 창을 주 창으로 바꿔야 한다)·공지는
    사용자가 치던 글이 다른 곳으로 가거나 보던 창이 바뀔 수 있어 기다린다."""
    if prep.get('focusIsTarget') is not False:
        return 'SAME_ROOM 사용자가 지금 그 방 창을 쓰고 있다'
    if not prep.get('open') or prep.get('mismatch'):
        return 'ROOM_NOT_OPEN 그 방 창이 닫혀 있어 열려면 초점을 옮겨야 한다'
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
    if not quiet_gate(a, '공지 창 열기'):
        return 1
    res = osa('kakao-notice-ui.js', a.window, timeout=60)
    for part in res.get('texts') or []:
        emit('NOTICE ' + json.dumps(part, ensure_ascii=False))
    if not res.get('ok'):
        emit(f"FAIL {res.get('step')}")
        return 1
    emit(f"NOTICE_OK {a.window} {len(res.get('texts') or [])}칸")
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
    if a.dry_run:
        res = with_window(a, lambda: ui(a.window, path, 'set'), lines)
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
    res = with_window(a, lambda: ui(a.window, path, 'send'), lines)
    emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
    if not res.get('ok'):
        if res.get('step') not in DIRTY_STEPS:
            emit(f"FAIL {res.get('step')}")
            return 1, ''
        # 넣다 만 글이 입력칸에 남아 다음 보내기를 막지 않게 비운다(우리 글일 때만). UI 오류여도 실제로 나갔을 수 있어 DB도 본다.
        emit(json.dumps(ui(a.window, path, 'clear'), ensure_ascii=False))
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
        # 사진 여러 장은 열기 시트에서 함께 골라 「사진 N장」 묶음 하나로 보낸다(파일은 하나씩)
        bundle = kind == 'photo' and n > 1
        if a.dry_run:
            res = with_window(a, lambda: attach_ui(a, 'check', staged, bundle=bundle), lines)
            emit('\n'.join(lines + [json.dumps(res, ensure_ascii=False)]))
            if not res.get('ok'):
                emit(f"FAIL {res.get('step')}")
                return 1, ''
            return 0, ''

        types = TYPES[kind]
        before = max_log(a, key)
        start = int(time.time()) - 2

        def arrived(count: int) -> bool:
            deadline = time.time() + 30
            while time.time() < deadline:
                if len(my_new(a, key, me, before)) >= count:
                    return True
                time.sleep(0.5)
            return False

        res = with_window(a, lambda: attach_ui(a, 'send', staged, arrived, bundle), lines)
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
                emit(f'FAIL TYPE_MISMATCH 보낸 것은 맞다(logId {bad[0][0]}) — type {bad[0][1]}, 기대 {types}')
                return 1, ''
            if any(r[1] == 27 for r in rows) or len(rows) >= n:
                for log_id, typ, sent_at, message in rows:
                    emit(f'{kind.upper()}_OK type={typ} logId={log_id} {kst(sent_at)} {str(message)[:40]}')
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


def attach_ui(a: argparse.Namespace, mode: str, staged: list[str], arrived=None, bundle: bool = False) -> dict[str, object]:
    """사진·파일을 채팅 창에 붙인다(mode: check는 확인 시트까지 갔다 취소, send는 전송).

    기본은 「파일전송」 단추 길(kakao-attach-ui.js): 카톡을 앞으로 띄우지 않고 클립보드를 쓰지 않는다. bundle(사진 여러 장)이면
    이름을 한 번에 넘겨 열기 시트에서 함께 골라 「사진 N장」 묶음 하나로, 아니면 하나씩 보내며 앞 것이 DB에 들어온 뒤에
    다음 것을 보낸다(arrived). 예전 --paste 호출도 이 길을 쓴다.
    """
    if bundle:
        return osa('kakao-attach-ui.js', a.window, mode, *[os.path.basename(p) for p in staged], timeout=150)
    res: dict[str, object] = {'ok': False, 'step': 'NO_FILES'}
    for i, path in enumerate(staged):
        res = osa('kakao-attach-ui.js', a.window, mode, os.path.basename(path))
        if not res.get('ok'):
            return res
        if arrived and i + 1 < len(staged) and not arrived(i + 1):
            return {'ok': False, 'step': f'NOT_IN_DB_AFTER_{i + 1}'}
    return res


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
    time.sleep(3)
    new = my_new(a, key, me, before)
    if new:
        lines.append(f'FAIL LEAKED {new[0][0]} — 보내지 않아야 했는데 내 새 글 {len(new)}개: {str(new[0][5])[:40]!r}')
        return True
    lines.append(f'DB_CHECK my_new=0 (logId>{before})')
    return False


def mention_ui(a: argparse.Namespace, path: str, mode: str) -> dict[str, object]:
    return osa('kakao-mention-ui.js', a.window, path, mode, *a.mention, timeout=30 + 15 * len(a.mention))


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
        res = with_window(a, lambda: mention_ui(a, path, 'send'), lines)
        lines.append(json.dumps(res, ensure_ascii=False))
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
    same = 1 if media else int(Q(key, f"SELECT count(*) FROM NTChatMessage WHERE chatId={a.chat_id} "
                                               f"AND message={sql_str(message)}")[0][0])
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
    return osa('kakao-reply-ui.js', a.window, mode, target_path, *([msg_path] if msg_path else []), timeout=240)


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
        # 말풍선 메뉴는 창을 위로 올린다 — 조용할 때 띄워야 메뉴를 고른 직후 다시 내릴 수 있다
        if not quiet_gate(a, '답장 메뉴'):
            return False, lines + ['FAIL QUIET_TIMEOUT']
        if a.mention:
            res = with_window(a, lambda: reply_ui(a, 'open', tpath), lines)
            lines.append(json.dumps(res, ensure_ascii=False))
            if res.get('ok'):
                res = mention_ui(a, mpath, mode)
                lines.append(json.dumps(res, ensure_ascii=False))
                if res.get('ok') and not a.dry_run:  # 돋보기로 옛 글 묶음을 불렀으면 최신 글로 돌려놓는다
                    lines.append(json.dumps(reply_ui(a, 'restore', tpath), ensure_ascii=False))
        else:
            res = with_window(a, lambda: reply_ui(a, mode, tpath, mpath), lines)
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
                if a.reply_fallback:
                    # 답장을 닫고 입력칸 0자·내 새 글 0개를 방금 확인했다
                    return reply_fallback(a, text, key, me, str(res.get('step')), lines)
                lines.append(f"FAIL {res.get('step')}")
                return False, lines
            lines.append('DRYRUN_OK')
            return True, lines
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
                lines.append(f'REPLY_OK logId={row[0]} to={a.reply_to}')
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
