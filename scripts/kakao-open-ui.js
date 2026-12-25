// 카카오톡 본창 채팅 목록에서 닫힌 채팅 창을 연다. 마우스·클립보드를 쓰지 않고 카톡을 앞으로 띄우지 않는다
// (접근성으로 직접 읽고 고르기 — kakao-ax.js — + Return 키 하나를 카톡 PID에만).
// 사용: osascript -l JavaScript kakao-open-ui.js <창 제목> <find|open> [hint] [via] [side] [near] [nth]
//  find : 목록에서 그 방 줄을 찾기까지만 한다(창을 열지 않는다)
//  open : 창을 연다. 그 제목의 창이 이미 있으면 아무것도 누르지 않고 ALREADY_OPEN
//  index: 지금 보이는 쪽 목록의 줄 이름을 끝까지 읽어 적어 둔다(아래 「줄 찾기」). 아무것도 누르지 않는다. <창 제목>은 ''.
//  hint : 같은 이름의 방 줄이 여럿일 때, 줄의 미리보기 글이나 줄 배지 설명에 든 말로 하나를 고른다.
//         나와의 채팅 줄 이름은 내 이름이라 내 오픈프로필 줄과 겹친다 — 배지가 나와의 채팅은 「badge me」,
//         오픈채팅은 「badge openchat room」이므로 hint 「badge me」로 나와의 채팅을 고른다.
//  via  : 오픈프로필로 온 1:1 대화. 본창 줄 이름은 내 오픈프로필 이름(via)이고, 그 줄을 열면 대화 창이 아니라
//         제목 없는 「오픈프로필 대화 목록」 창이 열린다. 진짜 대화 창 제목은 상대 이름(<창 제목>)이라 목록 창의 상대 줄을 한 번 더 연다.
//         목록 창 줄도 본창과 같이 줄 선택 → Return으로 연다(2026-11-27 전엔 우클릭 메뉴라 목록 창이 보던 창 위로 올라왔다).
// 우클릭(AXShowMenu) 메뉴는 쓰지 않는다 — 메뉴를 띄우면 카톡 창이 사용자가 보던 창 위로 올라온다(2026-11-18 실측).
// 줄 선택 → Return이 안 되면 그 이유(RETURN_<단계>)로 멈춘다(2026-11-27 사용자 요청: 우클릭 메뉴를 쓰지 않는다).
//  side : 「오픈채팅 목록 분리」가 켜져 있을 때 그 방이 있는 쪽(open|chat). 주면 그쪽부터 찾는다(kakao-send.py가 DB linkId로 정해 넘긴다).
//  near : 그 방이 그쪽 목록에서 몇 번째 줄쯤인지(0부터, 쉼표로 여럿 — kakao-send.py가 DB 순서로 세어 넘긴다).
//  nth  : 같은 이름의 방 줄이 여럿이고 hint로도 못 가릴 때 「k/n」 — 같은 이름 줄이 정확히 n개면 위에서 k번째(0부터)를 고른다
//         (kakao-send.py가 DB의 마지막 글 시각 순서로 정해 넘긴다).
// 줄 찾기: 목록을 처음부터 다 읽지 않는다. 느린 것은 카톡이 화면 밖 줄을 처음 만들어 내주는 쪽이라 줄 하나에 약 14ms다
//   (2026-12-09 실측: 661줄을 다 읽으면 9.0초, 예전 System Events 길은 약 80초). 그래서 출발점 — near(DB 짐작)와 지난번에 적어 둔 그 방의 줄 번호 —
//   에서 위아래로 한 줄씩 넓혀 가며 읽고, 찾을 만큼 찾으면 멈춘다: hint까지 맞는 줄이 나오면 그 줄 하나,
//   near만 있으면 1개(DB로는 이름이 하나뿐이다 — 찾은 줄 위아래 2줄에 같은 이름이 또 있는지만 더 본다). nth로 고를 때와 출발점이
//   없을 때는 끝까지 읽는다 — 같은 이름 줄을 다 세어야 「정확히 n개」인지, 하나뿐인지 안다(n개를 찾은 데서 멈추면 DB가 세지 않은
//   같은 이름 줄이 더 있을 때 엉뚱한 줄을 고른다. 적어 둔 기록은 낡을 수 있어 개수의 근거로 쓰지 않고 출발점으로만 쓴다). hint는 같은 이름 줄이 여럿일 때 고르는 데만 쓴다 — hint가 안 맞아도 그 이름 줄이
//   하나뿐이면 그 줄이다. 출발점이 빗나가도 넓혀 가다 보면 결국 다 읽으므로 따로 「다시 다 읽기」가 없다. 읽은 결과는 적어 둔다(환경변수 KAKAO_LIST_CACHE, 없으면 ~/.cache/kakaocli-skill/list-rows.json —
//   방 이름이 아니라 이름의 지문과 줄 번호만): 찾은 방은 그 줄 번호를, 끝까지 읽었으면 모든 줄을. index는 이것만 미리 해 둔다.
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

// 본창 목록 줄 이름이 창 제목인지. 카톡 26.10.0부터 줄 첫 글자칸에 방 종류가 붙는다(「오픈채팅, <방 이름>」·「나와의 채팅, <내 이름>」,
// 2026-11-25 복제본 카톡 26.8.0 → 26.10.0 뒤 실측). 26.8.0까지는 방 이름만 있었다. 확인한 종류 말만 떼고 비교한다.
const ROW_KIND = ['오픈채팅', '나와의 채팅'];
function sameRowName(t, title) {
  const a = nfc(t), b = nfc(title);
  return a === b || ROW_KIND.some((k) => a === k + ', ' + b);
}
// 26.8까지는 줄에 배지 그림(「badge me」·「badge openchat room」)이 있었고 hint로 그 설명을 줬다. 26.10은 배지 그림 없이 이름 앞 종류 말만 있다
// (2026-12-09 사람이 쓰는 계정 목록: 줄 안에 그림 요소가 없고 나와의 채팅 줄 이름이 「나와의 채팅, <이름>」) — 종류 말을 옛 배지 설명으로도 친다.
const KIND_BADGE = { '나와의 채팅': 'badge me', '오픈채팅': 'badge openchat room' };
function kindBadge(name) { const k = ROW_KIND.find((x) => nfc(name).indexOf(x + ', ') === 0); return k ? KIND_BADGE[k] : ''; }

// 목록 줄 하나(첫 칸)의 글자칸들 texts, 미리보기 글 preview(줄 안 글 상자), 배지 그림 설명 badges.
// nameOnly면 첫 글자칸(방 이름)만 읽고 멈춘다 — 줄을 찾을 때는 이름만 있으면 된다.
function rowInfo(row, nameOnly) {
  const info = { texts: [], preview: '', badges: [] };
  const cell = axKids(row)[0];
  if (!cell) return info;
  for (const el of axKids(cell)) {
    const [role, value, desc] = axMany(el, ['AXRole', 'AXValue', 'AXDescription']);
    if (role === 'AXStaticText') { info.texts.push(String(value === null ? '' : value)); if (nameOnly) break; }
    else if (role === 'AXImage') info.badges.push(String(desc || ''));
    else if (role === 'AXScrollArea' && !nameOnly) { const ta = axKids(el, 'AXTextArea')[0]; info.preview = ta ? String(axStr(ta, 'AXValue') || '') : ''; }
  }
  return info;
}
function rowName(row) { return rowInfo(row, true).texts[0] || ''; }

// 출발점들에서 위아래로 한 줄씩 넓혀 가는 읽기 차례(0..n-1을 한 번씩). 출발점이 없으면 위에서부터.
function scanOrder(n, seeds) {
  const seen = new Uint8Array(n);
  const out = [];
  const push = (i) => { if (i >= 0 && i < n && !seen[i]) { seen[i] = 1; out.push(i); } };
  for (let d = 0; seeds.length && out.length < n && d < n; d++) for (const s of seeds) { push(s - d); push(s + d); }
  for (let i = 0; i < n; i++) push(i);
  return out;
}

// 목록에서 title 줄을 찾는 계산(머리말 「줄 찾기」). 화면을 모르고 줄 이름을 읽는 함수만 받는다 — 가짜 목록으로 시험할 수 있게 떼어 뒀다.
//   n: 줄 수, nameAt(i): i번째 줄 이름, hintedAt(i): 그 줄이 hint에 맞는가,
//   o: {title, hint, nth: [k, n] 또는 null, guesses: DB로 짐작한 줄 번호들, cached: 적어 둔 줄 번호들}
// 돌려주는 값: {hits: 찾은 줄 번호들(위에서부터), read: 읽은 줄 수, seen: 줄 번호 → 읽은 이름, hinted: hint로 정했는가}
function pickRows(n, nameAt, hintedAt, o) {
  const NEAR_MORE = 2;
  const want = o.guesses.length && !o.nth ? 1 : Infinity;
  const byHint = !!o.hint && !o.nth;
  const seen = new Array(n);
  let hits = [];
  let read = 0;
  let hinted = false;
  const isHit = (i) => {
    if (seen[i] === undefined) { seen[i] = nameAt(i); read++; }
    return sameRowName(seen[i], o.title);
  };
  for (const i of scanOrder(n, o.cached.concat(o.guesses))) {
    if (!isHit(i)) continue;
    // hint까지 맞는 줄이면 그 줄로 정하고 멈춘다. hint가 있는데 안 맞는 줄은 후보로 두고 계속 찾는다(다른 같은 이름 줄이 hint에 맞을 수 있다)
    if (byHint && hintedAt(i)) { hits = [i]; hinted = true; break; }
    hits.push(i);
    if (!byHint && hits.length >= want) break;
  }
  // 이름이 하나뿐이라 믿고 한 줄만 찾았는데 짐작한 바로 그 줄이 아니면, 위아래 NEAR_MORE줄에 같은 이름이 또 있는지 본다(있으면 줄 번호만으로는 못 가린다).
  // hint가 있으면 그 줄이 hint까지 맞은 것이라 보지 않는다.
  if (hits.length === 1 && want === 1 && !o.hint && o.guesses.indexOf(hits[0]) < 0) {
    for (let d = 1; d <= NEAR_MORE; d++) for (const i of [hits[0] - d, hits[0] + d]) if (i >= 0 && i < n && hits.indexOf(i) < 0 && isHit(i)) hits.push(i);
  }
  hits.sort((a, b) => a - b);
  return { hits, read, seen, hinted };
}

// 적어 둔 줄 번호(머리말 「줄 찾기」). 파일 꼴: {<번들 ID>: {<쪽>: {at, rows, idx: {<이름 지문>: [줄 번호…]}}}}.
function nameMark(s) { const t = nfc(s); let h = 5381; for (let i = 0; i < t.length; i++) h = ((h * 33) ^ t.charCodeAt(i)) >>> 0; return h.toString(36) + '.' + t.length; }
function cachePath() { return envGet('KAKAO_LIST_CACHE') || ObjC.unwrap($('~/.cache/kakaocli-skill/list-rows.json').stringByExpandingTildeInPath); }
function cacheLoad() {
  const s = $.NSString.stringWithContentsOfFileEncodingError(cachePath(), $.NSUTF8StringEncoding, null);
  if (s.isNil()) return {};
  try { const o = JSON.parse(ObjC.unwrap(s)); return o && typeof o === 'object' ? o : {}; } catch (e) { return {}; }
}
function cacheSave(all) {
  const path = cachePath();
  $.NSFileManager.defaultManager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError($(path).stringByDeletingLastPathComponent, true, $(), null);
  return $(JSON.stringify(all)).writeToFileAtomicallyEncodingError(path, true, $.NSUTF8StringEncoding, null);
}
// 그 쪽 목록에서 이 이름(「오픈채팅, 」 같은 종류 말이 붙은 꼴 포함)으로 적어 둔 줄 번호들.
function cacheSeeds(side, title, bundle) {
  const idx = ((cacheLoad()[bundle] || {})[side] || {}).idx || {};
  const seeds = [];
  for (const name of [title].concat(ROW_KIND.map((k) => k + ', ' + title))) for (const i of idx[nameMark(name)] || []) if (seeds.indexOf(i) < 0) seeds.push(i);
  return seeds;
}
// names: 줄 번호 → 읽은 이름(안 읽은 줄은 undefined). 다 읽었으면(full) 그쪽 기록을 통째로 바꾸고, 아니면 읽은 이름의 줄 번호만 고친다.
function cacheStore(side, bundle, names, full) {
  const all = cacheLoad();
  const app = all[bundle] || (all[bundle] = {});
  const rec = full || !app[side] ? (app[side] = { idx: {} }) : app[side];
  const touched = {};
  names.forEach((name, i) => {
    if (name === undefined) return;
    const m = nameMark(name);
    if (!touched[m]) { touched[m] = true; rec.idx[m] = []; }
    rec.idx[m].push(i);
  });
  rec.at = Math.round(Date.now() / 1000);
  rec.rows = names.length;
  return cacheSave(all);
}

// 사용자가 쓰는 창(spec)에서 초점을 잠깐 가져가도 되는가. 되면 '', 안 되면 까닭. 본창과 대화 목록 창은 이 스크립트가 줄을 고르고 Return을 넣는 창이라
// 사용자가 거기서 쓰는 중이면 건드리지 않는다. 그 방 창이면 사용자가 그 방을 쓰는 중이다.
function frontStop(spec, title, listWin) {
  if (spec.main) return 'FRONT_USER_ON_MAIN';
  if (nfc(spec.title) === nfc(title)) return 'FRONT_USER_IN_ROOM';
  if (listWin && spec.title === '') return 'FRONT_USER_ON_LIST';
  return '';
}

// 초점을 가져가기 직전에 읽은, 사용자가 쓰던 창 {title, frame, main, role, desc}. 끝날 때 이 창으로 초점을 돌려놓고 비운다.
let USER = null;

// 대상 카톡이 맨 앞 앱인지 보고, 맨 앞이면 초점을 가져가도 되는지 정한다. 되면 ''(peek가 아니면 쓰던 창을 USER에 적는다), 안 되면 FRONT_<까닭>.
function userGuard(p, title, listWin, peek) {
  if (!appIsFront(p.pid)) return '';
  if (envGet('KAKAO_FRONT_OPEN') !== '1') return 'FRONT_NOT_ALLOWED';
  const fw = focusedWindow(p);
  const frame = fw && axFrame(fw);
  if (!frame) return 'FRONT_FOCUS_UNKNOWN';
  const spec = { title: winTitle(fw), frame, main: winIdent(fw) === 'Main Window' };
  const fe = focusedEl(p);
  if (fe) { spec.role = fe.role; spec.desc = fe.desc; }
  const stop = frontStop(spec, title, listWin);
  if (!stop && !peek) USER = spec;
  return stop;
}

// 본창 목록의 줄을 선택하고 Return을 카톡 PID에만 보내 연다(카톡을 앞으로 띄우지 않는다).
// PID로 보낸 키는 그 앱의 주 창·초점 요소로 간다. 채팅 창 입력칸에 들어가면 치던 글이 보내질 수 있어, 선택된 줄이 그 방 하나이고
// 본창이 주 창이며 초점이 본창 목록에 있는 것을 확인한 뒤에만 보낸다. 하나라도 아니면 키를 보내지 않고 그 이유를 돌려준다.
function rowReturnOpen(p, main, list, row, title, winName = '카카오톡') {
  // 선택된 줄 전체 — 키를 보내기 직전에 한 번만 본다
  const picked = () => axArr(list, 'AXSelectedRows').map(rowName);
  const only = () => { const s = picked(); return s.length === 1 && sameRowName(s[0], title); };
  // 사용자가 이 카톡을 쓰는 중이면 줄을 고르기 전에 지금 쓰는 창을 읽는다(열면 안 되는 경우면 아무것도 건드리지 않는다)
  const stop = userGuard(p, title, winName === '');
  if (stop) return { step: stop };
  // 사용자가 줄을 찾는 동안 다시 치기 시작했으면 초점을 가져가기 전에 멈춘다 — 예전엔 본창을 주 창으로 만든 뒤 Return 직전에야 봐서,
  // 사람이 쓰는 계정에서 접근성 응답이 느릴 때 치던 글이 본창 목록으로 간 채 초점이 수십 초 떠나 있었다(2026-12-08 23:25, 돌려놓기만 48초)
  const gate = Number(envGet('KAKAO_QUIET_GATE') || 0);
  const loud = () => gate && $.CGEventSourceSecondsSinceLastEventType(0, 10) < gate;
  if (USER && loud()) return { step: 'NOT_QUIET' };
  const setCode = axSet(row, 'AXSelected', true);
  if (!waitFor(() => axVal(row, 'AXSelected') === true, 10, 0.1)) return { step: setCode === 0 ? 'SELECT_NOT_CONFIRMED' : 'NO_SELECT' };
  // 이미 주 창이면 다시 넣지 않는다 — 뒤에 있는 앱의 이미 주 창인 창에 AXMain을 또 넣자 그 창이 앞 앱 창 위까지 올라온 적이
  // 두 번 있다(2026-12-07, 어떤 때 그러는지는 가리지 못했다 — references/onscreen-keyboard.md). 주 창이 아닌 창을 주 창으로 만들면 앞 앱 창 바로 아래까지만 왔다.
  if (!isMainWin(main)) axSet(main, 'AXMain', true);
  axSet(list, 'AXFocused', true);
  const focused = () => {
    const role = (focusedEl(p) || {}).role;
    const fw = focusedWindow(p);
    return isMainWin(main) && !!fw && winTitle(fw) === winName && ['AXTable', 'AXOutline', 'AXRow', 'AXCell'].indexOf(role) >= 0;
  };
  if (!waitFor(focused, 10, 0.1)) return { step: 'FOCUS_NOT_CONFIRMED' };
  if (!only()) return { step: 'SELECT_CHANGED' };
  // 사용자가 방금 키를 눌렀으면 새 창이 보던 창 위에 뜬다(kakao-stage-ui.js 머리말) — KAKAO_QUIET_GATE초가 안 지났으면 누르지 않는다.
  // 부른 쪽이 이미 기다렸지만 줄을 찾는 1초쯤 사이에 다시 타자를 시작했을 수 있어 Return 직전에 한 번 더 본다(0 = 로그인 세션, 10 = 키 누름).
  if (loud()) return { step: 'NOT_QUIET' };
  for (const down of [true, false]) $.CGEventPostToPid(p.pid, $.CGEventCreateKeyboardEvent($(), 36, down)); // 36 = Return
  return { step: 'PRESSED' };
}

// 사용자가 쓰던 카톡 창(userGuard가 읽어 둔 것)으로 초점을 돌려놓는다. 창은 제목과 자리·크기가 모두 같은 것 하나만 고른다.
// 초점이 떠난 적이 없으면 아무것도 누르지 않는다(KEPT). 사용자가 그사이 다른 앱으로 갔으면 건드리지 않는다(LEFT).
// {step: KEPT|RESTORED|LEFT|NO_WINDOW|NOT_RESTORED|FIELD_NOT_RESTORED, ms}
function refocus(p, spec) {
  const t0 = Date.now();
  const same = (w) => { const f = w && axFrame(w); return !!f && nfc(winTitle(w)) === nfc(spec.title) && f.join(',') === spec.frame.join(','); };
  const fieldBack = () => {
    if (spec.role !== 'AXTextArea') return true;
    const fe = focusedEl(p);
    return !!fe && fe.role === spec.role && fe.desc === spec.desc;
  };
  const res = (step) => ({ step, ms: Date.now() - t0 });
  if (!appIsFront(p.pid)) return res('LEFT');
  if (same(focusedWindow(p)) && fieldBack()) return res('KEPT');
  const w = appWindows(p).find(same) || null;
  if (!w) return res('NO_WINDOW');
  axSet(w, 'AXMain', true);
  axDo(w, 'AXRaise');
  if (!waitFor(() => same(focusedWindow(p)), 20, 0.05)) return res('NOT_RESTORED');
  if (!fieldBack()) {
    const boxes = [].concat.apply([], axKids(w, 'AXScrollArea').map((s) => axKids(s, 'AXTextArea')));
    const box = boxes.find((x) => String(axStr(x, 'AXDescription') || '') === spec.desc);
    if (box) axSet(box, 'AXFocused', true);
    if (!waitFor(fieldBack, 10, 0.05)) return res('FIELD_NOT_RESTORED');
  }
  return res('RESTORED');
}

// 새 창이 생긴 것을 몇 밀리초 간격으로 알아챈다. before에 없던 창 가운데 제목이 wanted(제목 없는 대화 목록 창은 '')인 창이 생길 때까지 기다린다.
// 새 창이 보던 창 위에 뜨는지는 사용자의 마지막 누름에 달려 있다(kakao-stage-ui.js 머리말) — 이 스크립트는 열기만 하고,
// 조용할 때를 기다리는 일은 부른 쪽(kakao-send.py)이 한다.
function awaitNewWindow(p, wanted, before, ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const fresh = appWindows(p).filter((e) => !before.some((b) => axSame(b, e)));
    if (fresh.some((e) => nfc(winTitle(e)) === nfc(wanted))) return { found: true };
    delay(0.004);
  }
  return { found: false };
}

// 연 창이 보던 창을 가리면 바로 숨긴다. 뒤에 할 일이 숨긴 채 되는 때만(KAKAO_HIDE_OPENED=1 — kakao-send.py open_window). 창이 자리를
// 잡기까지 0.3초 지켜본다(2026-12-25 기록: 가리기 시작한 때가 이 스크립트가 끝나기 0.05~0.13초 전이었다, 7번).
function hideOpened(p, out) { if (envGet('KAKAO_HIDE_OPENED') === '1' && hideCover(p.pid, 0.3)) out.hid = true; }

// 제목 없는 창 가운데 표 줄 첫 글자칸이 title인 줄을 모두 찾는다(오픈프로필 대화 목록 창).
function profileRows(p, title) {
  const hits = [];
  for (const w of appWindows(p)) {
    if (winTitle(w) !== '') continue;
    const ct = chatTable(w);
    if (!ct) continue;
    for (const r of axArr(ct.table, 'AXRows')) {
      const t = rowInfo(r, false).texts;
      if (t.length && nfc(t[0]) === nfc(title)) hits.push({ r, w, list: ct.table, texts: t.slice(0, 3).map((s) => String(s).slice(0, 30)) });
    }
  }
  return hits;
}

function run(argv) {
  const [title, mode, hint, via, side, nearArg, nthArg] = argv;
  const nearRows = /^\d+(,\d+)*$/.test(nearArg || '') ? nearArg.split(',').map(Number) : [];
  const nth = /^\d+\/\d+$/.test(nthArg || '') ? nthArg.split('/').map(Number) : null;
  if (['find', 'open', 'openlist', 'index', 'focus', 'refocus'].indexOf(mode) < 0) return JSON.stringify({ ok: false, step: 'BAD_MODE', title });
  if (!title && ['find', 'open', 'openlist'].indexOf(mode) >= 0) return JSON.stringify({ ok: false, step: 'NO_TITLE', title });
  loadAx();
  const t0 = Date.now();
  const out = { ok: false, step: '', title, front0: frontName(), ms: {} };
  const lap = (k) => { out.ms[k] = Date.now() - t0; }; // 단계별 누적 시간(ms)
  let restoreList = null; // 목록 쪽을 바꿨으면 처음 쪽으로 되돌리는 함수
  const done = (o) => {
    Object.assign(out, o);
    if (USER && !out.refocus) {
      const spec = USER;
      USER = null;
      out.user = spec;
      try { out.refocus = refocus(kakaoProcess().p, spec); } catch (e) { out.refocus = { step: 'AX_ERROR', err: String(e).slice(0, 120) }; }
    }
    if (restoreList) { const r = restoreList; restoreList = null; try { out.listRestored = r(); } catch (e) { out.listRestored = false; } }
    out.front1 = frontName();
    lap('end');
    return JSON.stringify(out);
  };
  // focus·refocus: 사진·파일·답장·멘션처럼 초점을 가져가는 일을 사용자가 이 카톡을 쓰는 중에 할 때(kakao-send.py FRONT_BORROW),
  // 그 일 직전에 쓰던 창을 읽고(focus — <창 제목>은 보낼 방, 그 방·본창·대화 목록 창을 쓰는 중이면 FRONT_<까닭>) 끝난 뒤 돌려놓는다
  // (refocus — 셋째 인자가 focus가 준 user JSON). 창 열기와 같은 userGuard·refocus를 쓴다.
  if (mode === 'focus' || mode === 'refocus') {
    const k = kakaoProcess();
    if (k.err) return done(Object.assign({ step: k.err }, k));
    if (mode === 'refocus') {
      let spec = null;
      try { spec = JSON.parse(hint); } catch (e) { return done({ step: 'BAD_SPEC' }); }
      const r = refocus(k.p, spec);
      return done({ ok: ['KEPT', 'RESTORED', 'LEFT'].indexOf(r.step) >= 0, step: r.step, refocus: r });
    }
    const stop = userGuard(k.p, title || '', false, false);
    const spec = USER;
    USER = null;
    if (stop) return done({ step: stop });
    if (!spec) return done({ step: 'NOT_FRONT' });
    return done({ ok: true, step: 'FOCUS', user: spec });
  }
  // openlist: via 길 안에서만 쓴다 — 본창 줄의 Return까지만 누르고 그 제목의 창을 기다리지 않는다.
  let phase = 'start';
  try {
    const k = kakaoProcess();
    if (k.err) return done(Object.assign({ step: k.err }, k));
    const p = k.p;
    const names = () => appWindows(p).map(winTitle);
    const count = (t) => names().filter((n) => nfc(n) === nfc(t)).length;
    const chatTab = () => {
      const w = windowsTitled(p, '카카오톡')[0];
      if (!w) return null;
      if (axKids(w, 'AXStaticText').some((x) => axStr(x, 'AXValue') === '채팅')) return w;
      // 채팅 탭 머리글이 글자칸이 아니라 단추(설명 「채팅」)로 나오는 화면도 있다(2026-11-11 실측: 글자칸은 안 읽은 수 하나뿐). 「채팅방 추가」 단추는 채팅 탭에만 있다.
      const d = axKids(w, 'AXButton').map((b) => axStr(b, 'AXDescription'));
      return d.indexOf('채팅') >= 0 && d.indexOf('채팅방 추가') >= 0 ? w : null;
    };
    const listOf = (w) => { const area = axKids(w, 'AXScrollArea')[0]; return area ? axKids(area)[0] || null : null; };
    const sideBtn = (w, s) => buttonDescribed(w, s === 'open' ? '오픈채팅' : '채팅');
    const listSideOf = (w) => {
      const tri = axKids(w, 'AXImage').find((i) => String(axStr(i, 'AXDescription') || '').indexOf('common icon triangledown') === 0);
      const btn = tri && sideBtn(w, 'open');
      const tx = tri && axPos(tri), bx = btn && axPos(btn);
      if (!tx || !bx) return '';
      return tx[0] > bx[0] ? 'open' : 'chat';
    };
    if (mode === 'index') {
      const w = chatTab();
      const list = w && listOf(w);
      if (!list) return done({ step: 'NO_CHAT_TAB' });
      const rows = axArr(list, 'AXRows');
      const all = rows.map(rowName);
      lap('read');
      return done({ ok: cacheStore(listSideOf(w) || 'none', p.bundle, all, true), step: 'INDEXED', rowCount: rows.length });
    }
    // 사용자가 이 카톡을 쓰는 중인데 열면 안 되는 경우는 아무것도 건드리기 전에 멈춘다(초점을 가져가기 직전에 rowReturnOpen이 한 번 더 본다)
    const early = userGuard(p, title, !!via, true);
    if (early) return done({ step: early });
    // 채팅 창이 다른 화면 공간에 있으면(사용자가 다른 앱을 전체 화면으로 쓰는 중) 창 목록이 비어 닫힌 것처럼 보인다 — 메뉴를 누르기 전에 멈춘다(2026-12-12 실측)
    if (onOtherSpace(p)) return done({ step: 'OTHER_SPACE' });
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
      const axBeforeChat = appWindows(p);
      const vr = rowReturnOpen(p, ph[0].w, ph[0].list, ph[0].r, title, '');
      if (vr.step !== 'PRESSED') return done({ step: 'RETURN_' + vr.step });
      const got = awaitNewWindow(p, title, axBeforeChat, 6000);
      if (got.found) hideOpened(p, out);
      return done({ ok: got.found, step: got.found ? 'OPENED' : 'NOT_OPENED_AFTER_PRESS' });
    }

    phase = 'tab';
    const chatItem = menuItem(p, '창', '채팅');
    if (!chatItem) return done({ step: 'NO_CHAT_MENU_ITEM' });
    // 「창 → 채팅」은 본창을 보던 창 위(맨 앞 앱 창 위까지)로 올린다(2026-11-27 09:47 실측: 다른 앱이 앞일 때 본창이 약 2초 맨 위).
    // 본창이 이미 채팅 탭이면 누르지 않는다. 다른 앱의 창은 건드리지 않는다.
    let main = chatTab();
    out.tabPressed = !main;
    if (!main) {
      if (appIsFront(p.pid)) return done({ step: 'FRONT_MAIN_NOT_CHAT_TAB' });
      axPress(chatItem);
      main = waitFor(chatTab, 20);
    }
    if (!main) return done({ step: 'NO_CHAT_TAB' });
    // 본창 검색 칸이 열려 있으면 목록이 검색어로 걸러져 방 줄이 없다(2026-12-07: 다른 도구가 넣은 검색어가 남아 33줄 목록이 1줄이었다).
    // 칸 값을 비워도 목록은 그대로라 「검색」 단추를 눌러 칸을 닫는다.
    if (searchFieldOf(main)) {
      const sb = buttonDescribed(main, '검색');
      if (sb) { axPress(sb); out.searchClosed = !!waitFor(() => !searchFieldOf(main), 12, 0.1); }
    }
    lap('tab');

    phase = 'rows';
    let list = null;
    let rows = [];
    // hint는 줄의 나머지 글자칸·미리보기 글·배지 설명(또는 이름 앞 종류 말)에 맞춰 본다(미리보기 글은 글자칸이 아니라 줄 안 글 상자에 있다).
    const hinted = (i) => {
      const f = rowInfo(rows[i], false);
      return f.texts.slice(1).concat([f.preview, kindBadge(f.texts[0] || '')], f.badges).some((x) => nfc(x).indexOf(nfc(hint)) >= 0);
    };
    // 머리말 「줄 찾기」. seeds: 이쪽 목록 기준 줄 번호 짐작(없으면 []). 찾은 줄 번호들(위에서부터) 또는 null.
    const findRows = (sideKey, seeds) => {
      list = listOf(main);
      // 목록을 못 읽었거나 비었으면 잠깐 기다린다(탭·쪽을 막 바꾼 직후)
      rows = (list && waitFor(() => { const r = axArr(list, 'AXRows'); return r.length ? r : null; }, 12, 0.25)) || [];
      const n = rows.length;
      if (!n) return null;
      const guesses = seeds.map((g) => Math.min(n - 1, Math.max(0, g)));
      const cached = cacheSeeds(sideKey, title, p.bundle).filter((i) => i < n);
      const t1 = Date.now();
      const r = pickRows(n, (i) => rowName(rows[i]), hinted, { title, hint, nth, guesses, cached });
      if (r.hinted) out.hint = hint;
      out.near = { guess: guesses, cached: cached.length, read: r.read, hits: r.hits.length, ms: Date.now() - t1 };
      if (r.read === n || r.hits.length) cacheStore(sideKey, p.bundle, r.seen, r.read === n);
      return r.hits.length ? r.hits : null;
    };
    const listSide = () => listSideOf(main);
    const showSide = (s) => { const b = sideBtn(main, s); if (!b) return false; axPress(b); return !!waitFor(() => listSide() === s, 20); };
    const was = listSide();
    out.listSide = was || 'none';
    const order = !was ? [''] : (side === 'open' || side === 'chat') && side !== was ? [side, was] : [was, was === 'open' ? 'chat' : 'open'];
    let found = null;
    for (const s of order) {
      if (s && s !== listSide()) {
        phase = 'list-side';
        if (!showSide(s)) return done({ step: 'LIST_NOT_SWITCHED', rowCount: rows.length });
        out.listSwitched = s;
        restoreList = s === was ? null : () => showSide(was);
        phase = 'rows';
      }
      // 짐작한 줄 번호는 그 방이 있는 쪽 목록 기준이다(분리가 꺼져 있으면 한 목록 기준)
      found = findRows(s || 'none', !s || s === side ? nearRows : []);
      if (found) break;
    }
    out.rowCount = rows.length;
    lap('find');
    if (!found) return done({ step: 'NOT_IN_LIST' });
    if (found.length > 1 && hint) {
      const narrowed = found.filter((i) => hinted(i));
      if (narrowed.length === 1) { out.hint = hint; found.splice(0, found.length, narrowed[0]); }
    }
    if (found.length > 1 && nth) {
      // 이름이 같은 방이 여럿일 때 부른 쪽이 DB 순서로 정한 「같은 이름 줄 중 k번째(전체 n줄)」 — 줄 수가 n과 같을 때만 믿는다
      const [kth, n] = nth;
      if (found.length === n && kth < n) { out.nth = nthArg; found.splice(0, found.length, found[kth]); }
    }
    if (found.length > 1) return done({ step: 'AMBIGUOUS', rows: found });
    out.row = found[0];
    if (mode === 'find') return done({ ok: true, step: 'FOUND' });

    const row = rows[found[0]];
    const before = names().map(nfc);
    // 줄을 선택하고 Return(목록에서 한 번 클릭 → Return과 같은 길). 화면 밖 줄도 선택되어 스크롤이 필요 없고,
    // 본창이 다른 앱 창 위로 올라오지 않는다.
    phase = 'return';
    const axBefore = appWindows(p);
    const viaReturn = rowReturnOpen(p, main, list, row, title);
    lap('pressed');
    if (viaReturn.step !== 'PRESSED') return done({ step: 'RETURN_' + viaReturn.step });
    if (mode === 'openlist') return done({ ok: true, step: 'PRESSED_LIST' });
    const got = awaitNewWindow(p, title, axBefore, 6000);
    if (got.found) { lap('opened'); hideOpened(p, out); return done({ ok: true, step: 'OPENED' }); }
    // 다른 방 창이 열렸으면 이름을 알린다(2026-11-18 704줄 목록에서 다른 방 창이 열린 일이 있다).
    const extra = names().map(nfc).filter((n) => n && before.indexOf(n) < 0);
    return done({ step: extra.length ? 'OPENED_OTHER_WINDOW' : 'NOT_OPENED_AFTER_PRESS', other: extra });
  } catch (e) {
    return done({ step: 'AX_ERROR', phase, err: String(e).slice(0, 200) });
  }
}
