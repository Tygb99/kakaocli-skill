// 카카오톡 본창 채팅 목록에서 닫힌 채팅 창을 연다. 마우스·클립보드를 쓰지 않고 카톡을 앞으로 띄우지 않는다
// (System Events 접근성 + Return 키 하나를 카톡 PID에만).
// 사용: osascript -l JavaScript kakao-open-ui.js <창 제목> <find|open> [hint] [via] [side] [near] [nth]
//  find : 목록에서 그 방 줄을 찾기까지만 한다(창을 열지 않는다)
//  open : 창을 연다. 그 제목의 창이 이미 있으면 아무것도 누르지 않고 ALREADY_OPEN
//  hint : 같은 이름의 방 줄이 여럿일 때, 줄의 미리보기 글이나 줄 배지 설명에 든 말로 하나를 고른다.
//         나와의 채팅 줄 이름은 내 이름이라 내 오픈프로필 줄과 겹친다 — 배지가 나와의 채팅은 「badge me」,
//         오픈채팅은 「badge openchat room」이므로 hint 「badge me」로 나와의 채팅을 고른다.
//  via  : 오픈프로필로 온 1:1 대화. 본창 줄 이름은 내 오픈프로필 이름(via)이고, 그 줄을 열면 대화 창이 아니라
//         제목 없는 「오픈프로필 대화 목록」 창이 열린다. 진짜 대화 창 제목은 상대 이름(<창 제목>)이라 목록 창의 상대 줄을 한 번 더 연다.
//         목록 창 줄도 본창과 같이 줄 선택 → Return으로 연다(2026-11-27 전엔 우클릭 메뉴라 목록 창이 보던 창 위로 올라왔다).
// 우클릭(AXShowMenu) 메뉴는 쓰지 않는다 — 메뉴를 띄우면 카톡 창이 사용자가 보던 창 위로 올라온다(2026-11-18 실측).
// 줄 선택 → Return이 안 되면 그 이유(RETURN_<단계>)로 멈춘다(2026-11-27 사용자 요청: 우클릭 메뉴를 쓰지 않는다).
//  side : 「오픈채팅 목록 분리」가 켜져 있을 때 그 방이 있는 쪽(open|chat). 주면 그쪽부터 찾는다(kakao-send.py가 DB linkId로 정해 넘긴다).
//  near : 그 방이 그쪽 목록에서 몇 번째 줄쉼인지(0부터, 쉼표로 여럿). 주면 그 근처 줄만 읽어 찾고, 못 찾으면 예전처럼 목록을 다 읽는다
//         (kakao-send.py가 DB 순서로 세어 넘긴다 — 목록을 다 읽으면 655줄에 약 80초, 근처만 읽으면 1초 안팎).
//  nth  : 같은 이름의 방 줄이 여럿이고 hint로도 못 가릴 때 「k/n」 — 같은 이름 줄이 정확히 n개면 위에서 k번째(0부터)를 고른다
//         (kakao-send.py가 DB의 마지막 글 시각 순서로 정해 넘긴다).
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
// 순서(실측): 메뉴 「창 → 채팅」 AXPress(본창을 채팅 탭으로) → 본창 목록에서 첫 글자칸이 창 제목과 같은 줄을 찾는다
//   → 카톡 설정 「오픈채팅 목록 분리」(DB NTSetting `openchatlist_issperated`)가 켜져 있으면 채팅 탭에 「채팅」·「오픈채팅」 단추가 있고
//     두 쪽 중 한쪽 목록만 보인다. side 쪽(없으면 지금 쪽)에서 먼저 찾고, 없으면 다른 쪽 단추를 AXPress해 한 번 더 찾는다.
//     끝나면(열었든 못 찾았든) 처음 쪽으로 되돌린다(출력 listSide·listSwitched·listRestored).
//     분리가 꺼져 있으면 「오픈채팅」 단추 없이 한 목록에 다 있어 누르지 않는다(listSide 「none」).
//     보이는 쪽은 목록 이름 옆 ▼ 그림(설명 「common icon triangledown …」)의 x로 판정한다 — 「오픈채팅」 단추보다 오른쪽이면 오픈채팅.
//     단추의 AXHelp(「채팅 목록 전환」)는 목록을 바꿔도 그대로 남을 때가 있어 쓰지 않는다(2026-11-18 실측).
//   → 그 줄을 선택하고 Return을 카톡 PID에만 보낸다(rowReturnOpen) → 그 제목의 창이 생겼는지 확인. 각 단계는 한 번만 누른다.
//     선택·초점 확인이 안 되면 키를 보내지 않고 RETURN_<단계>로 멈춘다.
// 다른 앱의 창을 올리거나 그 앱의 입력 초점을 복구하는 동작은 하지 않는다.
// 대상 카톡이 맨 앞 앱이면(사용자가 이 카톡을 쓰는 중) — 줄 선택 → Return은 본창을 주 창으로 만들어야 해서 사용자가 쓰던 창의 초점을 잠깐 가져간다.
//   그래서 초점을 가져가기 직전에(userGuard) 사용자가 지금 쓰는 창을 읽는다. 부른 쪽이 미리 읽어 넘기지 않는 것은, 키 입력이 멎기를 기다리는 동안
//   (최대 2분) 사용자가 다른 방 창으로 옮길 수 있어서다 — 옛 창으로 초점을 돌리면 치던 글이 그 방 입력칸으로 간다.
//   아무것도 건드리지 않고 멈추는 경우(step에 FRONT_<까닭>): 환경변수 KAKAO_FRONT_OPEN=1이 없다(NOT_ALLOWED — 부른 쪽이 「다른 방 창은 열어도 된다」고
//   정하지 않았다), 사용자가 쓰는 창이 본창(USER_ON_MAIN)·그 방 창(USER_IN_ROOM)·대화 목록 창(USER_ON_LIST)이다, 쓰는 창을 못 읽었다(FOCUS_UNKNOWN),
//   본창이 채팅 탭이 아니다(MAIN_NOT_CHAT_TAB — 「창 → 채팅」은 본창을 맨 위로 올린다).
//   끝날 때(열었든 못 열었든) 카톡이 여전히 맨 앞 앱이면 카톡 안에서만 그 창을 다시 주 창으로 올리고, 입력칸이 초점이었으면 그 입력칸에 초점을 돌린 뒤
//   확인한다(출력 refocus). 그사이 사용자가 다른 앱으로 갔으면 건드리지 않는다(LEFT — 뒤에 있는 카톡 창을 주 창으로 만들면 앞 앱 창 위로 올라올 수 있다).
// 열면 그 방의 안 읽은 글이 읽음 처리된다(상대 화면의 숫자 1이 사라진다). 남의 1:1 방을 시험으로 열지 않는다.
// 창·메뉴 이름(카카오톡, 창, 채팅)은 한국어 UI에서 확인한 값이다.
// 출력: 한 줄 JSON {ok, step, front0, front1, ...}
ObjC.import('Foundation');
ObjC.import('CoreGraphics');

function envGet(k) {
  const v = $.NSProcessInfo.processInfo.environment.objectForKey(k);
  return v.isNil() ? '' : ObjC.unwrap(v);
}

function kakaoProcess(se) {
  const get = envGet;
  const bundle = get('KAKAO_BUNDLE_ID') || 'com.kakao.KakaoTalkMac';
  const pid = Number(get('KAKAO_PID') || 0);
  if (pid) {
    const ps = se.processes.whose({ unixId: pid })();
    if (!ps.length) return { err: 'NO_APP', pid };
    const b = ps[0].bundleIdentifier();
    if (b !== bundle) return { err: 'WRONG_APP', pid, bundle: b, want: bundle };
    return { p: ps[0] };
  }
  const ps = se.processes.whose({ bundleIdentifier: bundle })();
  if (!ps.length) return { err: 'NO_APP', bundle };
  if (ps.length > 1) return { err: 'APP_COUNT', bundle, n: ps.length };
  return { p: ps[0] };
}

// 본창 목록 줄 이름이 창 제목인지. 카톡 26.10.0부터 줄 첫 글자칸에 방 종류가 붙는다(「오픈채팅, <방 이름>」·「나와의 채팅, <내 이름>」,
// 2026-11-25 복제본 카톡 26.8.0 → 26.10.0 뒤 실측). 26.8.0까지는 방 이름만 있었다. 확인한 종류 말만 떼고 비교한다.
const ROW_KIND = ['오픈채팅', '나와의 채팅'];
function sameRowName(t, title) {
  const a = String(t).normalize('NFC'), b = String(title).normalize('NFC');
  return a === b || ROW_KIND.some((k) => a === k + ', ' + b);
}

function frontName(se) {
  try { return se.processes.whose({ frontmost: true })()[0].name(); } catch (e) { return null; }
}

function waitFor(fn, tries, step) {
  for (let i = 0; i < tries; i++) { const v = fn(); if (v) return v; delay(step || 0.25); }
  return null;
}

function frontPid(se) {
  try { return se.processes.whose({ frontmost: true })()[0].unixId(); } catch (e) { return -1; }
}

// 사용자가 쓰는 창(spec)에서 초점을 잠깐 가져가도 되는가. 되면 '', 안 되면 까닭. 본창과 대화 목록 창은 이 스크립트가 줄을 고르고 Return을 넣는 창이라
// 사용자가 거기서 쓰는 중이면 건드리지 않는다. 그 방 창이면 사용자가 그 방을 쓰는 중이다.
function frontStop(spec, title, listWin) {
  const nfc = (s) => String(s).normalize('NFC');
  if (spec.main) return 'FRONT_USER_ON_MAIN';
  if (nfc(spec.title) === nfc(title)) return 'FRONT_USER_IN_ROOM';
  if (listWin && spec.title === '') return 'FRONT_USER_ON_LIST';
  return '';
}

// 초점을 가져가기 직전에 읽은, 사용자가 쓰던 창 {title, frame, main, role, desc}. 끝날 때 이 창으로 초점을 돌려놓고 비운다.
let USER = null;

// 대상 카톡이 맨 앞 앱인지 보고, 맨 앞이면 초점을 가져가도 되는지 정한다. 되면 ''(peek가 아니면 쓰던 창을 USER에 적는다), 안 되면 FRONT_<까닭>.
function userGuard(se, p, title, listWin, peek) {
  if (frontPid(se) !== p.unixId()) return '';
  if (envGet('KAKAO_FRONT_OPEN') !== '1') return 'FRONT_NOT_ALLOWED';
  let spec = null;
  try {
    const fw = p.attributes.byName('AXFocusedWindow').value();
    const name = fw.name();
    let id = '';
    try { id = fw.attributes.byName('AXIdentifier').value() || ''; } catch (e) {}
    spec = { title: name == null ? '' : String(name), frame: fw.position().concat(fw.size()).map(Math.round), main: id === 'Main Window' };
    const fe = focusedEl(p);
    if (fe) { spec.role = fe.role; spec.desc = fe.desc; }
  } catch (e) { return 'FRONT_FOCUS_UNKNOWN'; }
  const stop = frontStop(spec, title, listWin);
  if (!stop && !peek) USER = spec;
  return stop;
}

// 본창 목록의 줄을 선택하고 Return을 카톡 PID에만 보내 연다(카톡을 앞으로 띄우지 않는다).
// PID로 보낸 키는 그 앱의 주 창·초점 요소로 간다. 채팅 창 입력칸에 들어가면 치던 글이 보내질 수 있어, 선택된 줄이 그 방 하나이고
// 본창이 주 창이며 초점이 본창 목록에 있는 것을 확인한 뒤에만 보낸다. 하나라도 아니면 키를 보내지 않고 그 이유를 돌려준다.
function rowReturnOpen(se, p, main, list, row, title, winName = '카카오톡') {
  const nfc = (s) => String(s).normalize('NFC');
  // 선택된 줄 전체(줄을 다 훑어 고르라 수백 줄에 0.4초쯤) — 키를 보내기 직전에 한 번만 본다. 표의 AXSelectedRows는 JXA로 안 읽힌다.
  const picked = () => { try { return list.rows.whose({ selected: true })().map((r) => { try { return nfc(r.uiElements[0].staticTexts[0].value()); } catch (e) { return ''; } }); } catch (e) { return []; } };
  const only = () => { const s = picked(); return s.length === 1 && sameRowName(s[0], title); };
  // 사용자가 이 카톡을 쓰는 중이면 줄을 고르기 전에 지금 쓰는 창을 읽는다(열면 안 되는 경우면 아무것도 건드리지 않는다)
  const stop = userGuard(se, p, title, winName === '');
  if (stop) return { step: stop };
  // 사용자가 줄을 찾는 동안 다시 치기 시작했으면 초점을 가져가기 전에 멈춘다 — 예전엔 본창을 주 창으로 만든 뒤 Return 직전에야 봐서,
  // 사람이 쓰는 계정에서 접근성 응답이 느릴 때 치던 글이 본창 목록으로 간 채 초점이 수십 초 떠나 있었다(2026-12-08 23:25, 돌려놓기만 48초)
  const gate = Number(envGet('KAKAO_QUIET_GATE') || 0);
  const loud = () => gate && $.CGEventSourceSecondsSinceLastEventType(0, 10) < gate;
  if (USER && loud()) return { step: 'NOT_QUIET' };
  try { row.selected = true; } catch (e) { return { step: 'NO_SELECT' }; }
  if (!waitFor(() => { try { return row.selected() === true; } catch (e) { return false; } }, 10, 0.1)) return { step: 'SELECT_NOT_CONFIRMED' };
  const isMain = () => { try { return main.attributes.byName('AXMain').value() === true; } catch (e) { return false; } };
  // 이미 주 창이면 다시 넣지 않는다 — 뒤에 있는 앱의 이미 주 창인 창에 AXMain을 또 넣자 그 창이 앞 앱 창 위까지 올라온 적이
  // 두 번 있다(2026-12-07, 어떤 때 그러는지는 가리지 못했다 — SKILL.md §8-6). 주 창이 아닌 창을 주 창으로 만들면 앞 앱 창 바로 아래까지만 왔다.
  if (!isMain()) { try { main.attributes.byName('AXMain').value = true; } catch (e) {} }
  try { list.focused = true; } catch (e) {}
  const focused = () => {
    try {
      const role = (focusedEl(p) || {}).role;
      return isMain() && p.attributes.byName('AXFocusedWindow').value().name() === winName && ['AXTable', 'AXOutline', 'AXRow', 'AXCell'].indexOf(role) >= 0;
    } catch (e) { return false; }
  };
  if (!waitFor(focused, 10, 0.1)) return { step: 'FOCUS_NOT_CONFIRMED' };
  if (!only()) return { step: 'SELECT_CHANGED' };
  // 사용자가 방금 키를 눌렀으면 새 창이 보던 창 위에 뜬다(kakao-stage-ui.js 머리말) — KAKAO_QUIET_GATE초가 안 지났으면 누르지 않는다.
  // 부른 쪽이 이미 기다렸지만 줄을 찾는 1초쯤 사이에 다시 타자를 시작했을 수 있어 Return 직전에 한 번 더 본다(0 = 로그인 세션, 10 = 키 누름).
  if (loud()) return { step: 'NOT_QUIET' };
  const pid = p.unixId();
  for (const down of [true, false]) $.CGEventPostToPid(pid, $.CGEventCreateKeyboardEvent($(), 36, down)); // 36 = Return
  return { step: 'PRESSED' };
}

// 사용자가 쓰던 카톡 창(userGuard가 읽어 둔 것)으로 초점을 돌려놓는다. 창은 제목과 자리·크기가 모두 같은 것 하나만 고른다.
// 초점이 떠난 적이 없으면 아무것도 누르지 않는다(KEPT). 사용자가 그사이 다른 앱으로 갔으면 건드리지 않는다(LEFT).
// {step: KEPT|RESTORED|LEFT|NO_WINDOW|NOT_RESTORED|FIELD_NOT_RESTORED, ms}
function refocus(se, p, spec) {
  const t0 = Date.now();
  const nfc = (s) => String(s).normalize('NFC');
  const frameOf = (w) => { try { return w.position().concat(w.size()).map(Math.round).join(','); } catch (e) { return ''; } };
  const same = (w) => { try { return !!w && nfc(w.name()) === nfc(spec.title) && frameOf(w) === spec.frame.join(','); } catch (e) { return false; } };
  const focusedWin = () => { try { return p.attributes.byName('AXFocusedWindow').value(); } catch (e) { return null; } };
  const fieldBack = () => {
    if (spec.role !== 'AXTextArea') return true;
    const fe = focusedEl(p);
    return !!fe && fe.role === spec.role && fe.desc === spec.desc;
  };
  const res = (step) => ({ step, ms: Date.now() - t0 });
  const front = frontPid(se);
  if (front > 0 && front !== p.unixId()) return res('LEFT');
  if (same(focusedWin()) && fieldBack()) return res('KEPT');
  let w = null;
  try { w = p.windows().find(same) || null; } catch (e) {}
  if (!w) return res('NO_WINDOW');
  try { w.attributes.byName('AXMain').value = true; } catch (e) {}
  try { w.actions.byName('AXRaise').perform(); } catch (e) {}
  if (!waitFor(() => same(focusedWin()), 20, 0.05)) return res('NOT_RESTORED');
  if (!fieldBack()) {
    try {
      const box = w.scrollAreas().map((s) => { try { return s.textAreas().find((x) => String(x.description()) === spec.desc); } catch (e) { return null; } }).find((x) => x);
      if (box) box.focused = true;
    } catch (e) {}
    if (!waitFor(fieldBack, 10, 0.05)) return res('FIELD_NOT_RESTORED');
  }
  return res('RESTORED');
}

// 새 창이 생긴 것을 접근성 C 호출로 몇 밀리초 간격으로 알아챈다(System Events로 물으면 한 번에 수십 ms다).
// 새 창이 보던 창 위에 뜨는지는 사용자가 방금 키를 눌렀는지에 달려 있다(kakao-stage-ui.js 머리말) — 이 스크립트는 열기만 하고,
// 조용할 때를 기다리는 일은 부른 쪽(kakao-send.py)이 한다.
ObjC.import('ApplicationServices');
function axGet(el, attr) { const r = Ref(); return $.AXUIElementCopyAttributeValue(el, $(attr), r) === 0 ? r[0] : null; }
function axArr(el, attr) {
  const v = axGet(el, attr);
  if (!v) return [];
  const a = ObjC.castRefToObject(v);
  const out = [];
  for (let i = 0; i < Number(a.count); i++) out.push(a.objectAtIndex(i));
  return out;
}
function axStr(el, attr) { const v = axGet(el, attr); if (!v) return null; try { return ObjC.unwrap(ObjC.castRefToObject(v)); } catch (e) { return null; } }
// 초점 요소의 역할·설명 {role, desc}. System Events로 AXFocusedUIElement를 읽으면 그 요소를 가리킬 참조를 만들려고 창들을 앞에서부터
// 하나씩 훑어(본창 목록 줄·말풍선까지) 사람이 쓰는 계정에서 한 번에 수십 초 걸렸다(2026-12-08 실측 47.5초, 직접 물으면 수십 ms).
function focusedEl(p) {
  const v = axGet($.AXUIElementCreateApplication(p.unixId()), 'AXFocusedUIElement');
  if (!v) return null;
  const el = ObjC.castRefToObject(v);
  return { role: axStr(el, 'AXRole'), desc: String(axStr(el, 'AXDescription') || '') };
}
function axWindowsNow(p) { return axArr($.AXUIElementCreateApplication(p.unixId()), 'AXWindows'); }
// before에 없던 창 가운데 제목이 wanted(제목 없는 대화 목록 창은 '')인 창이 생길 때까지 기다린다.
function awaitNewWindow(p, wanted, before, ms) {
  const app = $.AXUIElementCreateApplication(p.unixId());
  const nfc = (s) => String(s).normalize('NFC');
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const fresh = axArr(app, 'AXWindows').filter((e) => !before.some((b) => $.CFEqual(b, e)));
    if (fresh.some((e) => nfc(axStr(e, 'AXTitle') || '') === nfc(wanted))) return { found: true };
    delay(0.004);
  }
  return { found: false };
}

function profileRows(p, title) {
  // 제목 없는 창 가운데 표 줄 첫 글자칸이 title인 줄을 모두 찾는다(오픈프로필 대화 목록 창).
  const hits = [];
  let wins = [];
  try { wins = p.windows(); } catch (e) { return hits; }
  for (const w of wins) {
    let n = null;
    try { n = w.name(); } catch (e) { continue; }
    if (n !== '') continue;
    let rows = [];
    try { rows = w.scrollAreas[0].tables[0].rows(); } catch (e) { continue; }
    for (const r of rows) {
      try {
        const c = r.uiElements[0];
        const t = c.staticTexts.value();
        if (t.length && String(t[0]).normalize('NFC') === title.normalize('NFC')) hits.push({ r, w, list: w.scrollAreas[0].tables[0], texts: t.slice(0, 3).map((s) => String(s).slice(0, 30)) });
      } catch (e) {}
    }
  }
  return hits;
}

function run(argv) {
  const [title, mode, hint, via, side, nearArg, nthArg] = argv;
  const nearRows = /^\d+(,\d+)*$/.test(nearArg || '') ? nearArg.split(',').map(Number) : [];
  const se = Application('System Events');
  const t0 = Date.now();
  const out = { ok: false, step: '', title, front0: frontName(se), ms: {} };
  const lap = (k) => { out.ms[k] = Date.now() - t0; }; // 단계별 누적 시간(ms)
  let restoreList = null; // 목록 쪽을 바꿨으면 처음 쪽으로 되돌리는 함수
  const done = (o) => {
    Object.assign(out, o);
    if (USER && !out.refocus) {
      const spec = USER;
      USER = null;
      out.user = spec;
      try { out.refocus = refocus(se, kakaoProcess(se).p, spec); } catch (e) { out.refocus = { step: 'AX_ERROR', err: String(e).slice(0, 120) }; }
    }
    if (restoreList) { const r = restoreList; restoreList = null; try { out.listRestored = r(); } catch (e) { out.listRestored = false; } }
    out.front1 = frontName(se);
    lap('end');
    return JSON.stringify(out);
  };
  // focus·refocus: 사진·파일·답장·멘션처럼 초점을 가져가는 일을 사용자가 이 카톡을 쓰는 중에 할 때(kakao-send.py FRONT_BORROW),
  // 그 일 직전에 쓰던 창을 읽고(focus — <창 제목>은 보낼 방, 그 방·본창·대화 목록 창을 쓰는 중이면 FRONT_<까닭>) 끝난 뒤 돌려놓는다
  // (refocus — 셋째 인자가 focus가 준 user JSON). 창 열기와 같은 userGuard·refocus를 쓴다.
  if (mode === 'focus' || mode === 'refocus') {
    const k = kakaoProcess(se);
    if (k.err) return done(Object.assign({ step: k.err }, k));
    if (mode === 'refocus') {
      let spec = null;
      try { spec = JSON.parse(hint); } catch (e) { return done({ step: 'BAD_SPEC' }); }
      const r = refocus(se, k.p, spec);
      return done({ ok: ['KEPT', 'RESTORED', 'LEFT'].indexOf(r.step) >= 0, step: r.step, refocus: r });
    }
    const stop = userGuard(se, k.p, title || '', false, false);
    const spec = USER;
    USER = null;
    if (stop) return done({ step: stop });
    if (!spec) return done({ step: 'NOT_FRONT' });
    return done({ ok: true, step: 'FOCUS', user: spec });
  }
  // openlist: via 길 안에서만 쓴다 — 본창 줄의 Return까지만 누르고 그 제목의 창을 기다리지 않는다.
  if (mode !== 'find' && mode !== 'open' && mode !== 'openlist') return done({ step: 'BAD_MODE' });
  if (!title) return done({ step: 'NO_TITLE' });
  let phase = 'start';
  try {
    const k = kakaoProcess(se);
    if (k.err) return done(Object.assign({ step: k.err }, k));
    const p = k.p;
    const names = () => { try { return p.windows.name(); } catch (e) { return []; } };
    const nfc = (s) => String(s).normalize('NFC');
    const count = (t) => names().filter((n) => nfc(n) === nfc(t)).length;
    // 사용자가 이 카톡을 쓰는 중인데 열면 안 되는 경우는 아무것도 건드리기 전에 멈춘다(초점을 가져가기 직전에 rowReturnOpen이 한 번 더 본다)
    const early = userGuard(se, p, title, !!via, true);
    if (early) return done({ step: early });
    const same = count(title);
    if (same > 1) return done({ step: 'AMBIGUOUS_WINDOWS', count: same });
    if (same === 1) return done({ ok: true, step: 'ALREADY_OPEN' });
    if (via) {
      out.via = via;
      phase = 'via-list';
      let ph = profileRows(p, title);
      if (!ph.length) {
        const sub = JSON.parse(run([via, mode === 'find' ? 'find' : 'openlist', hint || '']));
        out.viaStep = sub.step;
        // 대화 목록 창을 연 뒤 사용자가 쓰던 창으로 초점을 못 돌렸으면 더 가지 않는다(부른 쪽이 refocus를 보고 멈춘다)
        if (sub.refocus && ['KEPT', 'RESTORED', 'LEFT'].indexOf(sub.refocus.step) < 0) return done({ step: 'VIA_REFOCUS', refocus: sub.refocus });
        if (mode === 'find') return done({ ok: !!sub.ok, step: sub.ok ? 'FOUND_VIA' : sub.step, viaRow: sub.rowTexts });
        if (!sub.ok) return done({ step: 'VIA_' + sub.step });
        ph = waitFor(() => { const h = profileRows(p, title); return h.length ? h : null; }, 16) || [];
      }
      if (ph.length !== 1) return done({ step: ph.length ? 'AMBIGUOUS_PROFILE_ROW' : 'NOT_IN_PROFILE_LIST', count: ph.length });
      out.profileRow = ph[0].texts;
      if (mode === 'find') return done({ ok: true, step: 'FOUND_IN_PROFILE_LIST' });
      phase = 'via-return';
      const axBeforeChat = axWindowsNow(p);
      const vr = rowReturnOpen(se, p, ph[0].w, ph[0].list, ph[0].r, title, '');
      if (vr.step !== 'PRESSED') return done({ step: 'RETURN_' + vr.step });
      const got = awaitNewWindow(p, title, axBeforeChat, 6000);
      return done({ ok: got.found, step: got.found ? 'OPENED' : 'NOT_OPENED_AFTER_PRESS' });
    }

    phase = 'tab';
    const winMenu = p.menuBars[0].menuBarItems.byName('창').menus[0];
    const chatItem = winMenu.menuItems().find((m) => { try { return m.name() === '채팅'; } catch (e) { return false; } });
    if (!chatItem) return done({ step: 'NO_CHAT_MENU_ITEM' });
    const chatTab = () => {
      const w = p.windows().find((x) => { try { return x.name() === '카카오톡'; } catch (e) { return false; } });
      if (!w) return null;
      try { if (w.staticTexts.value().indexOf('채팅') >= 0) return w; } catch (e) {}
      // 채팅 탭 머리글이 글자칸이 아니라 단추(설명 「채팅」)로 나오는 화면도 있다(2026-11-11 실측: 글자칸은 안 읽은 수 하나뿐). 「채팅방 추가」 단추는 채팅 탭에만 있다.
      try { const d = w.buttons.description(); return (d.indexOf('채팅') >= 0 && d.indexOf('채팅방 추가') >= 0) ? w : null; } catch (e) { return null; }
    };
    // 「창 → 채팅」은 본창을 보던 창 위(맨 앞 앱 창 위까지)로 올린다(2026-11-27 09:47 실측: 다른 앱이 앞일 때 본창이 약 2초 맨 위).
    // 본창이 이미 채팅 탭이면 누르지 않는다. 다른 앱의 창은 건드리지 않는다.
    let main = chatTab();
    out.tabPressed = !main;
    if (!main) {
      if (frontPid(se) === p.unixId()) return done({ step: 'FRONT_MAIN_NOT_CHAT_TAB' });
      chatItem.actions.byName('AXPress').perform();
      main = waitFor(chatTab, 20);
    }
    if (!main) return done({ step: 'NO_CHAT_TAB' });
    // 본창 검색 칸이 열려 있으면 목록이 검색어로 걸러져 방 줄이 없다(2026-12-07: 다른 도구가 넣은 검색어가 남아 33줄 목록이 1줄이었다).
    // 칸 값을 비워도 목록은 그대로라 「검색」 단추를 눌러 칸을 닫는다.
    try {
      if (main.textFields().some((f) => { try { return String(f.description()).indexOf('검색') >= 0; } catch (e) { return false; } })) {
        const sb = main.buttons().find((b) => { try { return b.description() === '검색'; } catch (e) { return false; } });
        if (sb) { sb.actions.byName('AXPress').perform(); out.searchClosed = !!waitFor(() => { try { return main.textFields.length === 0; } catch (e) { return false; } }, 12, 0.1); }
      }
    } catch (e) {}
    lap('tab');

    phase = 'rows';
    const list = main.scrollAreas[0].uiElements[0];
    let texts = [];
    let rowCount = 0;
    // 미리보기 글은 정적 글자가 아니라 줄 안 글칸(textArea)에 있다. hint는 줄의 나머지 글자칸·미리보기·배지 설명에 맞춰 본다.
    const preview = (i) => { try { return list.rows[i].uiElements[0].scrollAreas[0].textAreas[0].value() || ''; } catch (e) { return ''; } };
    const badges = (i) => { try { return list.rows[i].uiElements[0].images.description().map(String); } catch (e) { return []; } };
    const hinted = (i, t) => t.slice(1).concat([preview(i)], badges(i)).some((x) => nfc(x).indexOf(nfc(hint)) >= 0);
    // 빠른 길: 줄을 다 읽지 않고(655줄에 약 80초 — 카톡이 화면 밖 줄 내용을 내주는 것이 느리다), kakao-send.py가 DB 순서로 짐작한
    // 줄 번호(near) 근처만 한 줄씩 읽는다. 줄 하나 읽기는 화면 안 약 0.03초, 화면 밖 0.1~0.4초다(2026-11-18 실측).
    // 앱 목록 순서와 DB 순서를 맞춰 보니 이름이 하나뿐인 방 539개 중 514개가 줄 번호까지 같고 가장 큰 차이가 14줄이었다
    // (최근 순으로만 센 값 — 어긋난 곳은 안 읽은 방이 먼저 오는 맨 위 20여 줄이라, 지금은 그 경우의 줄 번호도 같이 받는다).
    // 짐작한 줄에서 위아래로 넓혀 가며 찾고, 찾은 줄 위아래에 이름이 같은 줄이 또 있으면 쓰지 않는다(예전 길이 AMBIGUOUS로 가린다).
    // 짐작은 여럿일 수 있다(목록 정렬이 「안 읽은 방 먼저」인지 「최근 순」인지는 DB 설정 표에 값이 없어 둘 다 넘겨받는다) — 각 짐작에서 같은 거리씩 번갈아 넓힌다.
    const NEAR = 20, NEAR_MORE = 2;
    const findNear = (guesses) => {
      let n = 0;
      try { n = list.rows.length; } catch (e) { return null; }
      if (!n) return null;
      rowCount = n;
      const gs = guesses.map((g) => Math.min(n - 1, Math.max(0, g)));
      const seen = {};
      let read = 0;
      const match = (i) => {
        if (i < 0 || i >= n || seen[i]) return false;
        seen[i] = true;
        let t = null;
        try { t = list.rows[i].uiElements[0].staticTexts.value(); } catch (e) { t = null; }
        read++;
        return !!t && !!t.length && sameRowName(t[0], title) && (!hint || hinted(i, t));
      };
      let hit = -1;
      for (let d = 0; d <= NEAR && hit < 0; d++) {
        for (const g of gs) for (const i of d ? [g - d, g + d] : [g]) if (hit < 0 && match(i)) hit = i;
      }
      // 짐작한 바로 그 줄이 아니라 넓혀서 찾았으면, 위아래 NEAR_MORE줄에 같은 이름이 또 있는지 본다(있으면 줄 번호만으로는 못 가린다).
      // hint가 있으면 그 줄이 hint까지 맞은 것이라 보지 않는다.
      let twin = false;
      const exact = hit >= 0 && gs.indexOf(hit) >= 0;
      for (let d = 1; hit >= 0 && !exact && !hint && d <= NEAR_MORE; d++) for (const i of [hit - d, hit + d]) if (match(i)) twin = true;
      out.near = { guess: gs, read, hits: hit < 0 ? 0 : twin ? 2 : 1 };
      return hit >= 0 && !twin ? [hit] : null;
    };
    // 느린 길: 한 번에 다 읽는다(줄마다 따로 읽으면 더 느리다).
    // 목록을 못 읽었거나 비었으면 기다린다. 줄이 있는데 이름이 없으면 한 번만 더 읽고 그쪽엔 없다고 본다
    // (한 번 읽기가 49줄에도 수 초라, 없는 쪽을 12번 읽으면 1분을 넘긴다 — 2026-11-18 실측 85초).
    const findRows = () => {
      let seen = 0;
      for (let i = 0; i < 12; i++) {
        try { texts = list.rows.uiElements[0].staticTexts.value(); } catch (e) { texts = []; }
        if (texts.length) {
          const hits = [];
          texts.forEach((t, j) => { if (t && t.length && sameRowName(t[0], title)) hits.push(j); });
          if (hits.length) return hits;
          if (++seen >= 2) return null;
        }
        delay(0.25);
      }
      return null;
    };
    const sideBtn = (s) => main.buttons.whose({ description: s === 'open' ? '오픈채팅' : '채팅' })[0];
    const listSide = () => {
      try {
        const tri = main.images().find((i) => { try { return String(i.description()).indexOf('common icon triangledown') === 0; } catch (e) { return false; } });
        if (!tri) return '';
        return tri.position()[0] > sideBtn('open').position()[0] ? 'open' : 'chat';
      } catch (e) { return ''; }
    };
    const showSide = (s) => { sideBtn(s).actions.byName('AXPress').perform(); return !!waitFor(() => listSide() === s, 20); };
    const was = listSide();
    out.listSide = was || 'none';
    const order = !was ? [''] : (side === 'open' || side === 'chat') && side !== was ? [side, was] : [was, was === 'open' ? 'chat' : 'open'];
    let found = null;
    for (const s of order) {
      if (s && s !== listSide()) {
        phase = 'list-side';
        if (!showSide(s)) return done({ step: 'LIST_NOT_SWITCHED', rowCount });
        out.listSwitched = s;
        restoreList = s === was ? null : () => showSide(was);
        phase = 'rows';
      }
      // 짐작한 줄 번호는 그 방이 있는 쪽 목록 기준이다(분리가 꺼져 있으면 한 목록 기준)
      if (nearRows.length && (!s || s === side)) found = findNear(nearRows);
      if (found) { if (hint) out.hint = hint; break; }
      found = findRows();
      rowCount = texts.length;
      if (found) break;
    }
    out.rowCount = rowCount;
    lap('find');
    if (!found) return done({ step: 'NOT_IN_LIST' });
    if (found.length > 1 && hint) {
      const narrowed = found.filter((i) => hinted(i, texts[i]));
      if (narrowed.length === 1) { out.hint = hint; found.splice(0, found.length, narrowed[0]); }
    }
    if (found.length > 1 && /^\d+\/\d+$/.test(nthArg || '')) {
      // 이름이 같은 방이 여럿일 때 부른 쪽이 DB 순서로 정한 「같은 이름 줄 중 k번째(전체 n줄)」 — 줄 수가 n과 같을 때만 믿는다
      const [k, n] = nthArg.split('/').map(Number);
      if (found.length === n && k < n) { out.nth = nthArg; found.splice(0, found.length, found[k]); }
    }
    if (found.length > 1) return done({ step: 'AMBIGUOUS', rows: found });
    out.row = found[0];
    if (mode === 'find') return done({ ok: true, step: 'FOUND' });

    const row = list.rows[found[0]];
    const before = names().map(nfc);
    // 줄을 선택하고 Return(목록에서 한 번 클릭 → Return과 같은 길). 화면 밖 줄도 선택되어 스크롤이 필요 없고,
    // 본창이 다른 앱 창 위로 올라오지 않는다.
    phase = 'return';
    const axBefore = axWindowsNow(p);
    const viaReturn = rowReturnOpen(se, p, main, list, row, title);
    lap('pressed');
    if (viaReturn.step !== 'PRESSED') return done({ step: 'RETURN_' + viaReturn.step });
    if (mode === 'openlist') return done({ ok: true, step: 'PRESSED_LIST' });
    const got = awaitNewWindow(p, title, axBefore, 6000);
    if (got.found) { lap('opened'); return done({ ok: true, step: 'OPENED' }); }
    // 다른 방 창이 열렸으면 이름을 알린다(2026-11-18 704줄 목록에서 다른 방 창이 열린 일이 있다).
    const extra = names().map(nfc).filter((n) => n && before.indexOf(n) < 0);
    return done({ step: extra.length ? 'OPENED_OTHER_WINDOW' : 'NOT_OPENED_AFTER_PRESS', other: extra });
  } catch (e) {
    return done({ step: 'AX_ERROR', phase, err: String(e).slice(0, 200) });
  }
}
