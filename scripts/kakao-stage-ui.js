// 카카오톡 창이 사용자가 보던 창을 가리지 않게 준비·정리한다. 대상 카톡 앱의 창만 다루고 다른 앱 창·앞 앱은 건드리지 않는다.
// 사용: osascript -l JavaScript kakao-stage-ui.js <ready|prep|show|closeall|duck|finish|rest> …
//  ready                      : 방금 켠 앱을 조작할 수 있는가(본창과 채팅 목록이 있는가). {ok, step: READY|NO_WINDOW|NO_MAIN|NO_LIST}
//  prep <창 제목> [확인 자료 파일] [close-others]
//                             : 보내기 전 상태를 읽는다. {ok, front, hidden, mainMin, open, covered, spill(spillIn)}
//                               확인 자료(JSON {text, room, twins} — kakao-send.py check_file)를 주면 이 방의 창으로 보는 창은 둘 중 하나다:
//                               ① 창 안에 text(그 방에만 있는 최근 글)와 똑같은 말풍선이 있다, ② 창 표시(readMarks)가 room과 어긋나지 않고
//                               제목이 같은 다른 방(twins)마다 다른 표시가 하나 이상 있다(judge). 근거는 why(예: ["text"], ["kind","times"]).
//                               (match·mismatch). close-others면 맞지 않는 같은 제목 창을 닫는다(사람이 안 쓰는 계정에서만 준다).
//                               front: 대상 카톡이 맨 앞 앱(사용자가 쓰는 중 — 이때 focusIsTarget: 초점 창이 그 채팅 창인가,
//                               focusWin: 사용자가 쓰는 창 {title, frame, main(본창인가), role, desc} — 부른 쪽이 다른 방 창을 열어도 되는지 정하는 데만 쓴다.
//                               초점을 돌려놓을 창은 kakao-open-ui.js가 초점을 가져가기 직전에 다시 읽는다),
//                               hidden: 앱이 숨겨져 있음, mainMin: 본창이 최소화돼 있음,
//                               open: 그 채팅 창이 열려 있음, covered: 지금 보던 창 위에 겹쳐 있는 카톡 창 수.
//                               prior: 대상 카톡이 뒤에 있을 때 그 카톡의 「다음 앞 창」 {focus, main} — AXFocusedWindow·AXMainWindow 각각
//                               {id(화면 창 번호), title, frame}. finish가 보낸 뒤 이 창으로 되돌린다(restoreFront).
//                               otherSpace: 채팅 창이 지금 보이는 화면 공간에 없다(kakao-ax.js onOtherSpace — 창을 읽을 수 없다).
//  show                       : 숨겨진 앱을 보이게 하고 최소화된 본창을 편다(둘 다 창을 다시 놓는 동작이다 — 놓이는 자리는 아래 근거).
//  closeall <창 제목>          : 그 제목의 채팅 창을 모두 닫는다(이름이 같은 방이 둘일 때). {ok, closed}
//  duck <lower 0|1>           : 화면 조작 한 단계가 끝난 직후. 카톡 창이 보던 창 위에 겹쳐 있으면 내린다: lower=1(마지막 누름이 보통 창)이면
//                               앱을 숨겼다 바로 보여 아래로 내리고, lower=0이거나 그래도 겹쳐 있으면 앱을 숨겨 둔다.
//                               {ok, step: CLEAR|LOWERED|HIDDEN_COVERED|STILL_COVERED(숨기지 못함)|APP_IS_FRONT, covered}
//  finish <창 제목> <close 0|1> <rehide 0|1|2> <list 0|1> <lower 0|1> [prior JSON] [보내기 전 spill]
//                             : 보낸 뒤. close=1이면 그 채팅 창을, list=1이면 오픈프로필 대화 목록 창(제목 없는 표 창)을 닫는다.
//                               prior(prep이 준 값)를 주면 창을 닫은 뒤 그 카톡의 「다음 앞 창」을 그 창으로 되돌린다(restore — restoreFront).
//                               rehide=1이면 앱을 다시 숨긴다(REHIDDEN — 그사이 사용자가 이 카톡을 앞에 두고 쓰면 숨기지 않는다).
//                               rehide=2면 숨기지 않고 뒤에 보이는 채로 둔다(에이전트 전용 계정). 보내기 전 spill을 준 실행(창을 앞으로 낸
//                               실행)만 겹침을 풀고, 그래도 다른 앱 창을 보내기 전보다 많이 덮고 있을 때만 숨긴다(HIDDEN_COVERED).
//                               rehide=0이면 duck과 같이 겹침을 푼다.
//  rest                       : 숨겨 둔 앱을 뒤에 보이게 되돌린다. 보이면 놓일 자리(맨 앞 앱 창 바로 아래)에서 다른 앱 창을 덮게 되면 그대로
//                               두고, 보인 뒤에 덮고 있으면 다시 숨긴다. 마지막 누름이 보통 창일 때만 부른다(kakao_engine.rest_loop).
//                               {ok, step: RESTED|VISIBLE(이미 보임)|APP_IS_FRONT|WOULD_COVER|BOUNCED(보였다 다시 숨김), spill}
// 근거(2026-12-08 실측, SKILL.md §8-6 — 손쉬운 사용 화면 키보드로 입력하는 맥, 복제한 카톡 앱의 창과 시험용 창, 초당 20~60번 창 순서 기록):
//   - 뒤에 있는 앱이 창을 앞으로 내면(새 창·시트·숨겼다 보이기·이미 주 창인 창에 AXMain 다시 넣기) 그 창은 사용자의 마지막 왼쪽 누름이
//     화면 키보드 판 위였으면 보던 창 **위**에, 보통 창이었으면 보던 창 바로 **아래**에 놓인다(시험용 창 위 134번·아래 25번, 카톡 창
//     올라옴 3번·안 올라옴 20번). 시간이 지나도 그대로이고 보통 창을 한 번 누르면 바뀐다. 2026-12-07의 「마지막 키 입력 뒤 9초 안이면
//     위」(27건)는 키 입력이 곧 화면 키보드 누름이라 그렇게 보인 것이었다.
//   - 그래서 숨겼다 바로 보이기는 마지막 누름이 보통 창일 때만 창을 내린다. 화면 키보드 판 위였으면 보이는 순간 다시 위로 온다
//     (12-08 00:31 두 번) — 그때는 숨겨 둔다(엔진이 스스로 다시 보이지 않는다 — SKILL.md §8-6). 마지막 누름이 어디였는지는
//     부른 쪽이 kakao_click.py로 판정해 lower 인자로 준다.
//   - 이미 열려 있는 채팅 창에 글을 넣고 보내는 일과 창 닫기는 창을 앞으로 내지 않는다. 맨 위 창을 닫으면 본창이 그 자리로 올라온다.
//   - 말풍선 메뉴(AXShowMenu)와 본창 최소화 풀기는 창을 위로 올린다. 최소화는 쓰지 않는다.
//   - 못 쓰는 길: 창을 화면 구석·밖으로 옮기기(사용자가 원하지 않는다 — 조각이 남고 시트가 뜨면 끌려온다), 숨긴 채 조작(창 열기·시트가 안 된다),
//     최소화한 창에 조작(시트를 열면 스스로 펴진다), 카톡 프로세스에만 보내는 마우스 클릭(먹지 않는다).
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
// 출력: 한 줄 JSON.
ObjC.import('Foundation');
// 접근성 도우미(kakao-ax.js)를 이 파일 옆에서 읽어 들인다. 다른 곳에 두었으면 환경변수 KAKAO_AX_LIB.
// 읽어 들이는 데 약 0.05초가 들어, 인자만 보고 끝나는 경우에는 읽지 않게 run이 화면을 다루기 직전에 부른다.
function loadAx() {
  if (typeof kakaoProcess === 'function') return;
  const env = $.NSProcessInfo.processInfo.environment.objectForKey('KAKAO_AX_LIB');
  const self = ObjC.deepUnwrap($.NSProcessInfo.processInfo.arguments).find((a) => /kakao-[a-z]+-ui\.js$/.test(a)) || '';
  const path = env.isNil() ? self.replace(/[^/]*$/, 'kakao-ax.js') : ObjC.unwrap(env);
  const src = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
  if (src.isNil()) throw new Error('kakao-ax.js를 못 읽음: ' + path);
  (0, eval)(ObjC.unwrap(src));
}

// 창 목록(모든 층). 50×50보다 작은 것과 거의 투명한 덮개는 뺀다.
function windowList(options) {
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(options | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  return ws.filter((w) => w.kCGWindowBounds.Width >= 50 && w.kCGWindowBounds.Height >= 50 && !(w.kCGWindowAlpha < 0.05))
    .map((w) => ({ pid: w.kCGWindowOwnerPID, layer: w.kCGWindowLayer, b: [w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height].map(Math.round) }));
}
// 화면에 보이는 창을 앞에서 뒤 순서로.
function stack() { return windowList($.kCGWindowListOptionOnScreenOnly); }

function overlap(a, b) {
  return Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
}

// 사용자가 보던 창 = 대상 앱이 아닌 맨 위 보통 창(층 0) — 맨 앞 앱이 무엇이든 같다(보통 창이 없는 노치 앱·덮개 앱이 앞이어도
// 그 아래 디스코드 창이 보던 창이다). 그 창보다 위에 있고 겹치는 대상 앱 창의 수를 층과 상관없이 센다 — 방마다 켜는 「항상 위에 유지」
// 창(층 3)도 가림이다(2026-12-08 20:25 에이전트 계정의 한 1:1 방 창이 디스코드 위에 떠 있었다). 보던 보통 창이 하나도 없으면 0.
function coveringIn(ws, pid) {
  const si = ws.findIndex((w) => w.pid !== pid && w.layer === 0);
  if (si < 0) return 0;
  return ws.slice(0, si).filter((w) => w.pid === pid && w.layer < 20 && overlap(w.b, ws[si].b) > 400).length;
}

function covering(pid) { return coveringIn(stack(), pid); }

// 네모 r에서 by에 가린 곳을 뺀 나머지 네모들.
function cut(r, by) {
  const x1 = Math.max(r[0], by[0]), y1 = Math.max(r[1], by[1]);
  const x2 = Math.min(r[0] + r[2], by[0] + by[2]), y2 = Math.min(r[1] + r[3], by[1] + by[3]);
  if (x1 >= x2 || y1 >= y2) return [r];
  return [[r[0], r[1], r[2], y1 - r[1]], [r[0], y2, r[2], r[1] + r[3] - y2], [r[0], y1, x1 - r[0], y2 - y1], [x2, y1, r[0] + r[2] - x2, y2 - y1]]
    .filter((p) => p[2] > 0 && p[3] > 0);
}

// 눈에 보이는 부분이 그 아래 다른 앱의 보통 창을 덮고 있는 대상 앱 창의 수. coveringIn은 맨 위 보통 창만 보므로, 맨 앞이 작은 창이고
// 그 바로 아래에 놓인 카톡 창이 사용자가 보던 더 뒤의 큰 창을 덮는 경우를 놓친다. 다른 앱 창에 다 가려진 카톡 창은 세지 않는다.
function spillIn(ws, pid) {
  return ws.filter((w, i) => {
    if (w.pid !== pid || w.layer >= 20) return false;
    let parts = [w.b];
    for (const up of ws.slice(0, i)) if (up.pid !== pid && up.layer < 20) parts = [].concat(...parts.map((p) => cut(p, up.b)));
    return ws.slice(i + 1).some((low) => low.pid !== pid && low.layer === 0 && parts.some((p) => overlap(p, low.b) > 400));
  }).length;
}

// 숨긴 앱을 지금 보이면 spillIn이 몇이 될까. 보이는 창은 맨 앞 앱의 맨 위 보통 창 바로 아래에 놓인다(위 근거 — 마지막 누름이 보통 창일 때),
// 「항상 위에 유지」 창(층 1 이상)은 맨 위에 놓인다. 놓일 자리를 모르면 null: 맨 앞 앱에 보통 창이 없거나(덮개 앱이 맨 앞이면 전부 위로 간
// 적이 있다) 전체 화면이다(전체 화면에서도 위로 간 적이 있다). ws: 지금 보이는 창, mine: 숨은 창.
function landingSpill(ws, mine, pid, frontPid, screenHeight) {
  const at = ws.findIndex((w) => w.pid === frontPid && w.layer === 0);
  if (at < 0 || (ws[at].b[1] <= 0 && ws[at].b[3] >= screenHeight)) return null;
  const lifted = mine.filter((w) => w.layer > 0);
  const normal = mine.filter((w) => w.layer <= 0);
  return spillIn([].concat(lifted, ws.slice(0, at + 1), normal, ws.slice(at + 1)), pid);
}

// 마지막 키 누름 뒤 지난 초(0 = 로그인 세션 전체, 10 = 키 누름). 키 내용은 읽지 않는다.
function quietSeconds() { return $.CGEventSourceSecondsSinceLastEventType(0, 10); }

function lower(pid) {
  setVisible(pid, false);
  return setVisible(pid, true);
}

// 카톡 창이 보던 창 위에 겹쳐 있으면 내린다(머리말 duck). 끝 단계 이름을 돌려주고 out에 covered·lowered·hidden을 적는다.
function uncover(pid, canLower, out) {
  if (appIsFront(pid)) return 'APP_IS_FRONT';
  out.covered = covering(pid);
  if (!out.covered) return 'CLEAR';
  if (canLower) {
    out.lowered = lower(pid);
    delay(0.15);
    if (!covering(pid)) return 'LOWERED';
  }
  out.hidden = setVisible(pid, false);
  return out.hidden ? 'HIDDEN_COVERED' : 'STILL_COVERED';
}

// 창 번호(화면 창 목록 CGWindowList의 번호와 같다 — 2026-12-12 카톡 창 4개에서 대조). 못 읽으면 null.
var winIdBound = false;
function winId(w) {
  if (!winIdBound) { ObjC.bindFunction('_AXUIElementGetWindow', ['int', ['id', 'void *']]); winIdBound = true; }
  const d = $.NSMutableData.dataWithLength(4);
  if ($._AXUIElementGetWindow(w, d.mutableBytes) !== 0) return null;
  const b = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(d, $.NSISOLatin1StringEncoding));
  let n = 0;
  for (let i = 3; i >= 0; i--) n = n * 256 + (b.charCodeAt(i) & 255);
  return n;
}
function winKey(w) { return w ? { id: winId(w), title: winTitle(w), frame: axFrame(w) } : null; }
// 적어 둔 창(winKey)을 지금 창들 가운데서 찾는다 — 번호를 읽었으면 번호로, 못 읽었으면 제목·자리·크기로. 없으면(닫혔으면) null.
function findWin(p, key) {
  const same = (w) => (key.id !== null && key.id !== undefined ? winId(w) === key.id
    : nfc(winTitle(w)) === nfc(key.title) && JSON.stringify(axFrame(w)) === JSON.stringify(key.frame));
  return appWindows(p).find(same) || null;
}

// 보낸 뒤 그 카톡의 「다음 앞 창」(AXFocusedWindow·AXMainWindow)을 보내기 전 창(prior.focus, 없으면 prior.main)으로 되돌린다(SKILL.md §8-6).
// 엔진이 뒤에서 본창 목록 줄을 고르고 창을 열고 시트를 쓰면 이 두 값이 엔진이 다룬 창으로 바뀌어 남고, 사용자가 Dock으로 카톡을 꺼내면
// 그 창에 초점이 간다(2026-12-12 확인 시험). 카톡 안 창 차례만 바꾸고 다른 앱은 건드리지 않는다.
// 이미 주 창인 창에는 AXMain을 다시 넣지 않는다(다시 넣자 앞 앱 위로 올라온 적이 있다). 주 창으로 만들어도 초점 창이 안 따라오면 AXFocused를 넣는다.
// 그사이 사용자가 이 카톡을 앞에 꺼냈으면(APP_IS_FRONT — 사용자가 고른 창이다) 숨겨져 있으면(HIDDEN) 건드리지 않는다.
// 채팅 창이 다른 화면 공간에 있으면(OTHER_SPACE — kakao-ax.js onOtherSpace) 창을 읽지 못해 건드리지 않는다.
// 돌려주는 값 {step: RESTORED|ALREADY|NOT_RESTORED|GONE|NO_PRIOR|APP_IS_FRONT|HIDDEN|OTHER_SPACE, want, focus, main, covered}.
function restoreFront(p, prior) {
  const key = prior.focus || prior.main;
  const r = { want: key ? key.title : null };
  if (!key) return Object.assign(r, { step: 'NO_PRIOR' });
  if (appIsFront(p.pid)) return Object.assign(r, { step: 'APP_IS_FRONT' });
  if (appHidden(p.pid)) return Object.assign(r, { step: 'HIDDEN' });
  if (onOtherSpace(p)) return Object.assign(r, { step: 'OTHER_SPACE' });
  const w = findWin(p, key);
  if (!w) return Object.assign(r, { step: 'GONE' });
  const now = () => ({ f: focusedWindow(p), m: axEl(p.app, 'AXMainWindow') });
  const back = () => { const n = now(); return axSame(n.f, w) && axSame(n.m, w); };
  let step = 'ALREADY';
  if (!back()) {
    if (!isMainWin(w)) r.mainSet = axSet(w, 'AXMain', true);
    waitFor(back, 10, 0.05);
    if (!back()) { r.focusSet = axSet(w, 'AXFocused', true); waitFor(back, 10, 0.05); }
    step = back() ? 'RESTORED' : 'NOT_RESTORED';
  }
  const n = now();
  return Object.assign(r, { step, focus: n.f ? winTitle(n.f) : null, main: n.m ? winTitle(n.m) : null, covered: covering(p.pid) });
}

function minimized(w) { return axVal(w, 'AXMinimized') === true; }
function chatWindows(p, title) { return windowsTitled(p, title).filter((w) => winIdent(w) !== 'Main Window'); }
const norm = (x) => String(x || '').replace(/\r\n?/g, '\n').trim();

// 채팅 창 대화 표를 한 번 훑어 줄마다 {areas: 말풍선 글, texts: 글자칸(이름·시각), btns: 단추 설명}으로. 표가 없으면 [].
function rowOf(cells) {
  const els = [].concat.apply([], cells.map((c) => c.els));
  return { areas: els.filter((e) => e.role === 'AXTextArea').map((e) => e.value), texts: els.filter((e) => e.role === 'AXStaticText').map((e) => e.value),
    btns: els.filter((e) => e.role === 'AXButton').map((e) => e.desc) };
}
function chatRows(w) {
  const ct = chatTable(w);
  return ct ? tableCells(ct.table).map(rowOf) : [];
}
// 그 창의 대화에 이 글과 똑같은 글자 글 말풍선이 있는가(입장 안내·날짜 줄이 끼어도 되게 마지막 줄만 보지 않는다).
// 찾는 글은 그 방의 최근 글이라 끝 줄부터 읽다가 찾으면 멈춘다 — 늘 열어 둔 바쁜 방 창은 다 읽으면 30초가 넘는다(2026-12-12 실측).
// 못 찾으면 다 읽은 줄들(chatRows와 같은 꼴·순서)을 rows로 돌려줘 readMarks가 다시 읽지 않게 한다.
function findText(w, want) {
  const ct = chatTable(w);
  const all = ct ? axArr(ct.table, 'AXRows') : [];
  const rows = [];
  for (let i = all.length - 1; i >= 0; i--) {
    const r = rowOf(rowCells(all[i]));
    if (want && r.areas.some((v) => v && norm(v) === want)) return { hit: true, rows: null };
    rows.unshift(r);
  }
  return { hit: false, rows };
}
// 창에 보이는, 방을 가를 수 있는 표시(2026-12-08 실측 — 카톡 26.10). DB 값은 kakao_engine.room_marks가 같은 꼴로 만든다.
//   kind: 머리글 단추 — 「페이스톡」(보통 1:1) normal, 「댓글」(오픈채팅·오픈프로필 1:1) open, 「채팅방 서랍」(나와의 채팅) self, 없으면 null.
//   members: 「대화상대 N명」 단추. names: 프로필 단추가 있는 말풍선 줄의 보낸 사람 이름.
//   times: 날짜 줄(「2026년 12월 8일 화요일」)과 그 아래 말풍선 시각(「오후 8:37」, 「, 안읽음 1」은 뺀다)을 붙인 것 — 날짜 줄을 아직 못 본 줄은 뺀다.
// head: 머리글 단추들 {descs, titles}, rows: chatRows가 준 줄들.
function marksFrom(head, rows) {
  const r = { kind: null, members: null, names: [], times: [] };
  if (head.descs.indexOf('페이스톡') >= 0) r.kind = 'normal';
  else if (head.descs.indexOf('댓글') >= 0) r.kind = 'open';
  else if (head.descs.indexOf('채팅방 서랍') >= 0) r.kind = 'self';
  for (const t of head.titles) { const m = /^대화상대 (\d+)명$/.exec(t || ''); if (m) r.members = Number(m[1]); }
  let day = '';
  for (const row of rows) {
    const dm = row.btns.map((b) => /^\d{4}년 \d{1,2}월 \d{1,2}일/.exec(b || '')).find(Boolean);
    if (dm) { day = dm[0]; continue; }
    const tm = row.texts.map((s) => /^(오전|오후) \d{1,2}:\d{2}/.exec(s || '')).find(Boolean);
    if (tm && day) r.times.push(day + ' ' + tm[0]);
    if (row.btns.indexOf('프로필') >= 0) { const n = row.texts.find((s) => s && !/^(오전|오후) \d/.test(s)); if (n) r.names.push(String(n).normalize('NFC')); }
  }
  return r;
}
function readMarks(w, rows) {
  const head = axKids(w, 'AXButton').map((b) => axMany(b, ['AXDescription', 'AXTitle']));
  return marksFrom({ descs: head.map((h) => h[0]), titles: head.map((h) => h[1]) }, rows);
}

// 창에서 읽은 것(read: {text, kind, members, names, times})이 이 방(spec.room)의 창이고 제목이 같은 다른 방(spec.twins) 어느 것의 창도 아닌가.
// 맞으면 근거 목록, 아니면 null. 표시는 창에서 읽힌 것만 본다 — 읽은 표시가 하나라도 이 방 DB 값과 어긋나면 이 방이 아니고,
// 다른 방마다 그 방 DB 값과 다른 표시가 하나라도 있어야 한다(못 가리면 보내지 않는다 — 잘못 보내기보다 안 보내기).
function judge(read, spec) {
  if (spec.text && read.text) return ['text'];
  const R = spec.room, Ts = spec.twins || [];
  if (!R || !Ts.length) return null;
  const has = (list, x) => (list || []).indexOf(x) >= 0;
  if (read.kind && read.kind !== R.kind) return null;
  if (read.members && R.members && read.members !== R.members) return null;
  if (read.names.some((n) => !has(R.names, n)) || read.times.some((t) => !has(R.times, t))) return null;
  const why = [];
  for (const T of Ts) {
    const hit = [];
    if (read.kind && read.kind !== T.kind) hit.push('kind');
    if (read.members && T.members && read.members !== T.members) hit.push('members');
    if (read.names.some((n) => !has(T.names, n))) hit.push('names');
    if (read.times.some((t) => !has(T.times, t))) hit.push('times');
    if (!hit.length) return null;
    for (const h of hit) if (why.indexOf(h) < 0) why.push(h);
  }
  return why;
}

function run(argv) {
  const [mode, a1, a2, a3, a4, a5, a6, a7] = argv;
  const out = { ok: false, step: '' };
  const done = (o) => JSON.stringify(Object.assign(out, o));
  let p;
  try {
    loadAx();
    const k = kakaoProcess();
    if (k.err) return done(Object.assign({ step: k.err }, k));
    p = k.p;
  } catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  try {
    const pid = p.pid;
    if (mode === 'ready') {
      const wins = axList(p.app, 'AXWindows');
      if (!wins || !wins.length) return done({ step: 'NO_WINDOW' });
      const main = mainWindow(p);
      if (!main) return done({ step: 'NO_MAIN' });
      const area = axKids(main, 'AXScrollArea')[0];
      const hasList = !!area && axKids(area).length > 0;
      return done({ ok: hasList, step: hasList ? 'READY' : 'NO_LIST' });
    }
    if (mode === 'prep') {
      const main = mainWindow(p);
      out.front = appIsFront(pid);
      out.hidden = appHidden(pid);
      out.mainMin = !!main && minimized(main);
      const wins = a1 ? chatWindows(p, a1) : [];
      out.open = wins.length > 0;
      if (a2 && wins.length) {
        // 제목이 같은 방이 또 있거나 사람이 안 쓰는 계정이다 — 확인 자료(a2 파일)에 맞는 창만 이 방의 창으로 본다(judge)
        const spec = JSON.parse(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(a2, $.NSUTF8StringEncoding, null)) || '{}');
        const want = norm(spec.text);
        const match = [];
        for (const w of wins) {
          const { hit, rows } = findText(w, want);
          const why = judge(Object.assign({ text: hit }, hit || !spec.room ? { names: [], times: [] } : readMarks(w, rows)), spec);
          if (why) { match.push(w); out.why = why; }
        }
        out.match = match.length;
        out.mismatch = wins.length - match.length;
        out.open = match.length === 1 && out.mismatch === 0;
        if (a3 === 'close-others' && match.length <= 1 && out.mismatch) {
          for (const w of wins) { if (match.indexOf(w) < 0 && closeWindow(w)) { out.closedOthers = (out.closedOthers || 0) + 1; delay(0.2); } }
          out.mismatch -= out.closedOthers || 0;
          out.open = match.length === 1 && out.mismatch === 0;
        }
      }
      out.covered = out.front ? 0 : covering(pid);
      out.spill = out.front ? 0 : spillIn(stack(), pid);
      // 뒤에 있는 카톡이면 지금 「다음 앞 창」을 적어 둔다 — 보낸 뒤 finish가 되돌린다
      if (!out.front) out.prior = { focus: winKey(focusedWindow(p)), main: winKey(axEl(p.app, 'AXMainWindow')) };
      // 채팅 창이 다른 화면 공간에 있다(사용자가 다른 앱을 전체 화면으로 쓰는 중) — 부른 쪽이 아무것도 건드리지 않고 기다린다
      if (!out.front) out.otherSpace = onOtherSpace(p);
      out.quiet = Math.round(quietSeconds() * 10) / 10;
      if (out.front && a1) {
        // 사용자가 이 카톡을 쓰는 중이다 — 지금 초점이 있는 창이 보내려는 방의 창인지 알려 준다(그 방이면 부른 쪽이 기다린다)
        const fw = focusedWindow(p);
        out.focusIsTarget = fw ? nfc(winTitle(fw)) === nfc(a1) : null;
        const frame = fw && axFrame(fw);
        if (frame) {
          const fe = focusedEl(p);
          out.focusWin = { title: winTitle(fw), frame, main: winIdent(fw) === 'Main Window' };
          if (fe) { out.focusWin.role = fe.role; out.focusWin.desc = fe.desc; }
        }
      }
      return done({ ok: true, step: 'READY' });
    }
    if (mode === 'show') {
      if (appHidden(pid)) out.shown = setVisible(pid, true);
      const main = mainWindow(p);
      if (main && minimized(main)) {
        axSet(main, 'AXMinimized', false);
        for (let i = 0; i < 20 && minimized(main); i++) delay(0.05);
        out.mainUnmin = !minimized(main);
      }
      return done({ ok: true, step: 'SHOWN' });
    }
    if (mode === 'closeall') {
      let n = 0;
      for (const w of chatWindows(p, a1)) { if (closeWindow(w)) { n += 1; delay(0.2); } }
      return done({ ok: true, step: 'CLOSED_ALL', closed: n });
    }
    if (mode === 'duck') {
      const step = uncover(pid, a1 === '1', out);
      return done({ ok: step !== 'STILL_COVERED', step });
    }
    if (mode === 'finish') {
      if (a2 === '1' && a1) {
        for (const w of chatWindows(p, a1)) { if (closeWindow(w)) { out.closed = (out.closed || 0) + 1; delay(0.25); } }
      }
      if (a4 === '1') {
        for (const w of appWindows(p)) {
          const isList = winTitle(w) === '' && !!chatTable(w);
          if (isList && closeWindow(w)) { out.listClosed = (out.listClosed || 0) + 1; delay(0.25); }
        }
      }
      // 엔진이 연 창을 닫은 다음에 되돌린다(닫으면 다음 앞 창이 또 바뀐다). 되돌리다 창이 보던 창 위로 오면 아래 숨기기·겹침 풀기가 치운다
      if (a6) out.restore = restoreFront(p, JSON.parse(a6));
      if (a3 === '1') {
        // 그사이 사용자가 이 카톡을 앞으로 꺼내 쓰고 있으면 숨기지 않는다
        if (appIsFront(pid)) return done({ ok: true, step: 'APP_IS_FRONT' });
        out.rehidden = setVisible(pid, false);
        return done({ ok: true, step: 'REHIDDEN' });
      }
      if (a3 === '2') {
        out.spill = spillIn(stack(), pid);
        const before = Number(a7);
        // 창을 앞으로 내지 않은 실행이면 덮고 있어도 사용자가 다른 창을 치워 드러난 것이라 그대로 둔다
        if (!a7 || out.spill <= before) return done({ ok: true, step: appIsFront(pid) ? 'APP_IS_FRONT' : 'CLEAR' });
        const lowered = uncover(pid, a5 === '1', out);
        if (lowered === 'CLEAR' || lowered === 'LOWERED') {
          out.spill = spillIn(stack(), pid);
          if (out.spill <= before) return done({ ok: true, step: lowered });
          out.hidden = setVisible(pid, false);
          return done({ ok: out.hidden, step: out.hidden ? 'HIDDEN_COVERED' : 'STILL_COVERED' });
        }
        return done({ ok: lowered !== 'STILL_COVERED', step: lowered });
      }
      const step = uncover(pid, a5 === '1', out);
      return done({ ok: step !== 'STILL_COVERED', step });
    }
    if (mode === 'rest') {
      if (appIsFront(pid)) return done({ ok: true, step: 'APP_IS_FRONT' });
      if (!appHidden(pid)) return done({ ok: true, step: 'VISIBLE' });
      const mine = windowList($.kCGWindowListOptionAll).filter((w) => w.pid === pid);
      out.spill = landingSpill(stack(), mine, pid, frontPid(), $.NSScreen.mainScreen.frame.size.height);
      if (out.spill !== 0) return done({ step: 'WOULD_COVER' });
      setVisible(pid, true);
      for (let i = 0; i < 6; i++) {
        out.spill = spillIn(stack(), pid);
        if (out.spill && !appIsFront(pid)) { setVisible(pid, false); return done({ step: 'BOUNCED' }); }
        delay(0.05);
      }
      return done({ ok: true, step: 'RESTED' });
    }
    return done({ step: 'BAD_MODE' });
  } catch (e) {
    return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
