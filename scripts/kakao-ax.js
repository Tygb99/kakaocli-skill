// 카톡 화면 스크립트(kakao-*-ui.js)가 함께 쓰는 접근성 도우미. System Events를 거치지 않고 접근성 C 호출로 카톡에 직접 묻는다.
// 까닭(2026-12-08·09 실측, references/send-details.md): System Events는 요소를 돌려줄 때 참조를 만들려고 앱의 창들을 앞에서부터 훑어
// 목록·말풍선이 많은 계정에서 한 번에 수십 초가 걸렸고, 맨 앞 앱 하나 묻는 데도 0.5초였다. 직접 물으면 계정 크기와 상관없이 수 ms다.
// 각 스크립트가 머리에서 이 파일을 읽어 들인다(같은 폴더, 또는 환경변수 KAKAO_AX_LIB). 따로 실행하는 파일이 아니다.
// 읽어 들인 쪽에서 보이도록 맨 위 이름은 function·var로만 둔다(const·let은 밖에서 안 보인다).
ObjC.import('Foundation');
ObjC.import('AppKit');
ObjC.import('ApplicationServices');
ObjC.import('CoreGraphics');

function envGet(k) {
  const v = $.NSProcessInfo.processInfo.environment.objectForKey(k);
  return v.isNil() ? '' : ObjC.unwrap(v);
}

function nfc(s) { return String(s === null || s === undefined ? '' : s).normalize('NFC'); }

function waitFor(fn, tries, step) {
  for (let i = 0; i < tries; i++) { const v = fn(); if (v) return v; delay(step || 0.25); }
  return null;
}

function axGet(el, attr) { const r = Ref(); return $.AXUIElementCopyAttributeValue(el, $(attr), r) === 0 ? r[0] : null; }
function axEl(el, attr) { const v = axGet(el, attr); return v ? ObjC.castRefToObject(v) : null; }
// 배열 속성. 못 읽었으면 null(빈 배열과 구분한다 — 창 목록을 못 읽은 것을 「창이 없다」로 보지 않게).
function axList(el, attr) {
  const v = axGet(el, attr);
  if (!v) return null;
  const a = ObjC.castRefToObject(v);
  const out = [];
  for (let i = 0; i < Number(a.count); i++) out.push(a.objectAtIndex(i));
  return out;
}
function axArr(el, attr) { return axList(el, attr) || []; }
// 글자·숫자·참거짓 값. 없거나 요소·구조체 값이면 null.
function axVal(el, attr) {
  const v = axGet(el, attr);
  if (!v) return null;
  try { const u = ObjC.unwrap(ObjC.castRefToObject(v)); return typeof u === 'string' || typeof u === 'number' || typeof u === 'boolean' ? u : null; } catch (e) { return null; }
}
function axStr(el, attr) { const u = axVal(el, attr); return typeof u === 'string' ? u : null; }
// 한 요소의 속성 여럿을 한 번에(왕복 한 번). 글자·숫자·참거짓이 아닌 값과 없는 속성은 null.
function axMany(el, attrs) {
  const r = Ref();
  if ($.AXUIElementCopyMultipleAttributeValues(el, $(attrs), 0, r) !== 0) return attrs.map(() => null);
  const a = ObjC.castRefToObject(r[0]);
  const out = [];
  for (let i = 0; i < Number(a.count); i++) {
    let u = null;
    try { u = ObjC.unwrap(a.objectAtIndex(i)); } catch (e) {}
    out.push(typeof u === 'string' || typeof u === 'number' || typeof u === 'boolean' ? u : null);
  }
  return out;
}
function axKids(el, role) {
  const all = axArr(el, 'AXChildren');
  return role ? all.filter((k) => axStr(k, 'AXRole') === role) : all;
}
function axSame(a, b) { return !!a && !!b && !!$.CFEqual(a, b); }
// 값 넣기. 0이면 됐다(카톡은 실제로 바꾸고도 오류 값을 돌려줄 때가 있어, 됐는지는 다시 읽어 본다).
function axSet(el, attr, v) {
  const cf = typeof v === 'boolean' ? $.NSNumber.numberWithBool(v) : typeof v === 'number' ? $.NSNumber.numberWithDouble(v) : typeof v === 'string' ? $(v) : v;
  return $.AXUIElementSetAttributeValue(el, $(attr), cf);
}
function axDo(el, action) { return $.AXUIElementPerformAction(el, $(action)); }
function axPress(el) { return axDo(el, 'AXPress'); }
// 「전송」처럼 글이 있어야 켜지는 단추를 켜진 뒤에 누른다. 카톡은 입력칸 값이 바뀐 뒤 단추를 조금 늦게 켜고(2026-12-09 실측: 값을 넣고
// 0.1초 뒤 꺼져 있다가 약 0.05초 뒤 켜짐), 꺼진 단추를 누르면 오류 없이 아무 일도 안 일어난다 — 예전 System Events 길은 호출이 느려 우연히 피했다.
// 켜짐을 못 읽는 단추는 바로 누른다. sec초 안에 안 켜지면 누르지 않는다. {pressed, code, waitMs}.
// ime: 글을 보내는 「전송」이면 true — 켜진 뒤 사용자가 조합 중이 아닐 때까지 기다렸다 곧바로 누른다(waitImeQuiet). 못 기다렸으면
// 누르지 않고 {pressed: false, ime: {ok: false, why, waitMs}}.
// recheck: 기다리는 동안 바뀔 수 있는 것(사용자가 카톡에 손을 대었나, 답장 상태, 입력칸 글)을 누르기 바로 앞에서 다시 본다 —
// 문제가 있으면 그 단계 이름을 돌려주고 {pressed: false, recheck: <이름>}. 조합 기다림은 최대 수십 초라 그 앞에서 한 확인은 낡는다.
function pressWhenEnabled(btn, sec, ime, recheck) {
  const t0 = Date.now();
  const on = waitFor(() => axVal(btn, 'AXEnabled') !== false, Math.ceil(sec / 0.05), 0.05);
  const waitMs = Date.now() - t0;
  if (!on) return { pressed: false, waitMs };
  // 일반 글은 원고 대조와 앞 방 조합 검사를 한 묶음으로 실행한다.
  if (ime && recheck && recheck.beforePress) {
    const q = recheck.beforePress();
    if (!q.ok) return { pressed: false, waitMs, ime: q, recheck: q.recheck };
    return { pressed: true, code: axPress(btn), waitMs, ime: q };
  }
  const q = ime ? waitImeQuiet() : null;
  if (q && !q.ok) return { pressed: false, waitMs, ime: q };
  const bad = recheck ? recheck() : '';
  if (bad) return { pressed: false, waitMs, ime: q, recheck: bad };
  return { pressed: true, code: axPress(btn), waitMs, ime: q };
}

// 사용자의 입력기 조합을 끊지 않기(references/send-details.md §8-9, 2026-12-09 실측). 카톡은 뒤에 있어도 「전송」을 처리하는 순간 입력기를 카톡 입력칸에
// 잠깐 붙였다 떼고(4~12ms), 사용자가 다른 앱에서 단어를 조합하던 중이면 그 조합이 끊긴다. 멘션의 키(카톡 PID로 보낸 키)도 카톡 입력칸의
// 입력기를 거친다. 그래서 그런 동작 바로 앞에서 조합 기록기(kakao-ime-watch.py)의 상태 파일과 마지막 키·누름 시각을 본다.
// 막는 까닭: COMPOSING(조합 중 — 기록기가 모르는 상태도 여기에 넣는다), TYPING(마지막 입력기 기록이나 키·누름 뒤 IME_SETTLE초가
// 안 지났다 — 단어를 막 확정하고 다음 글자를 치려는 참일 수 있다), NO_WATCH(기록기가 멈춤 — 키·누름이 IME_BLIND초 멎어야 지나간다). 지나가면 ''.
// 키·누름 시각만으로는 모자라다: 화면 키보드를 머물러 누르기로 누르면 누름·키 시각이 실제보다 약 0.5초 앞서 찍힌다(2026-12-09 실측 —
// 조합 확정 0.044초 뒤에 「마지막 키 뒤 0.8초」를 통과했다). 그래서 기록기가 적은 마지막 입력기 기록 시각(t — 입력기가 실제로 처리한 때)도 본다.
var IME_SETTLE = 2;
var IME_BLIND = 60;
function imeBlocker(markedOnly) {
  const idle = Math.min($.CGEventSourceSecondsSinceLastEventType(0, 10), $.CGEventSourceSecondsSinceLastEventType(0, 1));
  const path = envGet('KAKAO_IME_STATE') || ObjC.unwrap($.NSHomeDirectory()) + '/.cache/kakaocli-skill/ime.json';
  let st = null;
  try { st = JSON.parse(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null))); } catch (e) { st = null; }
  if (markedOnly) {
    const age = st && Date.now() - Number(st.t) * 1000;
    return st && st.ev === 'Setting marked text' && age >= 0 && age < 300 ? 'COMPOSING' : '';
  }
  if (!st || Date.now() / 1000 - Number(st.beat || 0) > 3) return idle >= IME_BLIND ? '' : 'NO_WATCH';
  if (st.composing !== false) return 'COMPOSING';
  return idle >= IME_SETTLE && Date.now() / 1000 - Number(st.t || 0) >= IME_SETTLE ? '' : 'TYPING';
}
// 막는 까닭이 없어질 때까지 KAKAO_IME_WAIT초(기본 90)까지 0.05초마다 본다. 지나가는 즉시 돌아온다 — 부른 쪽은 곧바로 누른다.
// KAKAO_IME_GATE=0이면 보지 않는다. {ok, why, waitMs}.
function waitImeQuiet() {
  if (envGet('KAKAO_IME_GATE') === '0') return { ok: true, why: '', waitMs: 0 };
  const limit = Number(envGet('KAKAO_IME_WAIT') || 90) * 1000;
  const t0 = Date.now();
  let why = imeBlocker();
  while (why && Date.now() - t0 < limit) { delay(0.05); why = imeBlocker(); }
  return { ok: !why, why, waitMs: Date.now() - t0 };
}
// 이 프로세스의 접근성 호출이 대답을 기다리는 시간(초). 카톡이 멈춰도 스크립트가 끝없이 기다리지 않게 머리에서 한 번 건다.
function axTimeout(sec) { return $.AXUIElementSetMessagingTimeout($.AXUIElementCreateSystemWide(), sec); }

// 자리·크기: AXValue 구조체(CGPoint 1·CGSize 2·CGRect 3)를 실수 배열로 푼다. 못 읽으면 null.
// JXA가 아는 AXValueGetValue는 셋째 인자 형을 못 맞춰(「Ref has incompatible type」) 형을 다시 알려 준다.
ObjC.bindFunction('AXValueGetValue', ['bool', ['id', 'int', 'void *']]);
function axNumbers(el, attr, type, count) {
  const v = axGet(el, attr);
  if (!v) return null;
  const data = $.NSMutableData.dataWithLength(8 * count);
  if (!$.AXValueGetValue(ObjC.castRefToObject(v), type, data.mutableBytes)) return null;
  const bin = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(data, $.NSISOLatin1StringEncoding));
  const view = new DataView(new ArrayBuffer(8 * count));
  for (let i = 0; i < 8 * count; i++) view.setUint8(i, bin.charCodeAt(i) & 255);
  const out = [];
  // CFRange(4)의 길이는 실수가 아닌 64비트 정수다.
  for (let i = 0; i < count; i++) out.push(type === 4
    ? view.getUint32(8 * i, true) + 4294967296 * view.getInt32(8 * i + 4, true)
    : view.getFloat64(8 * i, true));
  return out;
}
function axPos(el) { return axNumbers(el, 'AXPosition', 1, 2); }
function axSize(el) { return axNumbers(el, 'AXSize', 2, 2); }
// [x, y, 폭, 높이]를 정수로.
function axFrame(el) {
  const f = axNumbers(el, 'AXFrame', 3, 4) || (() => { const p = axPos(el), s = axSize(el); return p && s ? p.concat(s) : null; })();
  return f ? f.map(Math.round) : null;
}

// 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac)·KAKAO_PID로 대상 카톡을 하나로 정한다. 접근성 호출 제한 시간(10초)도 여기서 건다.
// {p: {pid, app(접근성 앱 요소), bundle}} 또는 {err: NO_APP|WRONG_APP|APP_COUNT|NO_AX_PERMISSION, …}.
// NO_AX_PERMISSION: 이 스크립트를 띄운 프로그램(터미널·감시 프로그램)에 손쉬운 사용 권한이 없다 — 권한 없이는 창이 하나도 안 읽혀
// 「창이 닫혀 있다」로 잘못 보이므로 먼저 가린다(예전에는 System Events가 그 권한을 대신 갖고 있었다).
function kakaoProcess() {
  const bundle = envGet('KAKAO_BUNDLE_ID') || 'com.kakao.KakaoTalkMac';
  const pid = Number(envGet('KAKAO_PID') || 0);
  if (!$.AXIsProcessTrusted()) return { err: 'NO_AX_PERMISSION' };
  axTimeout(10);
  const target = (n) => ({ p: { pid: n, app: $.AXUIElementCreateApplication(n), bundle } });
  if (pid) {
    const a = $.NSRunningApplication.runningApplicationWithProcessIdentifier(pid);
    if (a.isNil()) return { err: 'NO_APP', pid };
    const b = ObjC.unwrap(a.bundleIdentifier);
    if (b !== bundle) return { err: 'WRONG_APP', pid, bundle: b, want: bundle };
    return target(pid);
  }
  const as = $.NSRunningApplication.runningApplicationsWithBundleIdentifier($(bundle));
  const n = Number(as.count);
  if (!n) return { err: 'NO_APP', bundle };
  if (n > 1) return { err: 'APP_COUNT', bundle, n };
  return target(as.objectAtIndex(0).processIdentifier);
}

// 실행 중인 앱 정보는 물을 때마다 새로 받는다(들고 있는 객체는 런루프가 돌아야 바뀐다 — 이 스크립트에는 런루프가 없다).
function runningApp(pid) { const a = $.NSRunningApplication.runningApplicationWithProcessIdentifier(pid); return a.isNil() ? null : a; }
function appIsFront(pid) { const a = runningApp(pid); return !!a && !!a.active; }
function appHidden(pid) { const a = runningApp(pid); return !!a && !!a.hidden; }
// 맨 앞 앱. NSWorkspace가 들고 있는 값은 이 스크립트 안에서 낡는다(2026-12-09 실측: 런루프를 한 번씩 돌려도 271번 중 35번이 System Events와 달랐다) —
// 화면에 창을 가진 앱들을 새로 받아 「맨 앞인가」를 묻는다. 창이 없는 앱이 맨 앞이면 NSWorkspace 값으로 대신한다.
function frontApp() {
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  const tried = {};
  for (const w of ws) {
    const pid = w.kCGWindowOwnerPID;
    if (tried[pid]) continue;
    tried[pid] = true;
    const a = runningApp(pid);
    if (a && a.active) return a;
  }
  const a = $.NSWorkspace.sharedWorkspace.frontmostApplication;
  return a.isNil() ? null : a;
}
function frontPid() { const a = frontApp(); return a ? a.processIdentifier : -1; }
function frontName() { const a = frontApp(); return a ? ObjC.unwrap(a.localizedName) : null; }
// 앱 숨기기·보이기(다른 앱을 활성화하지 않는다). 바뀐 것이 읽힐 때까지 0.5초까지 기다리고 됐는지 돌려준다.
// 사람이 안 쓰는 계정(KAKAO_AGENT_ONLY=1 — kakao-send.py가 프로필 agent_only로 정한다)의 앱은 이번 실행이 창을 올려 다른 창을 가렸을 때만
// 숨긴다. 앱을 숨기는 코드는 모두 여기를 지난다.
function setVisible(pid, on) {
  if (!on && agentOnly() && !coverGrew(pid)) return false;
  const a = runningApp(pid);
  if (!a) return false;
  if (on) a.unhide; else a.hide;
  for (let i = 0; i < 25 && appHidden(pid) === on; i++) delay(0.02);
  return appHidden(pid) !== on;
}
function agentOnly() { return envGet('KAKAO_AGENT_ONLY') === '1'; }

// 화면에 보이는 창을 앞에서 뒤 순서로(모든 층). 50×50보다 작은 것과 거의 투명한 덮개는 뺀다.
function stack() { return windowList($.kCGWindowListOptionOnScreenOnly); }
function windowList(options) {
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(options | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  return ws.filter((w) => w.kCGWindowBounds.Width >= 50 && w.kCGWindowBounds.Height >= 50 && !(w.kCGWindowAlpha < 0.05))
    .map((w) => ({ id: w.kCGWindowNumber, pid: w.kCGWindowOwnerPID, layer: w.kCGWindowLayer, b: [w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height].map(Math.round) }));
}

function overlap(a, b) {
  return Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
}

// 사용자가 보던 창 = 대상 앱이 아닌 맨 위 보통 창(층 0) — 맨 앞 앱이 무엇이든 같다(보통 창이 없는 노치 앱·덮개 앱이 앞이어도
// 그 아래의 보통 창이 보던 창이다). 그 창보다 위에 있고 겹치는 대상 앱 창의 수를 층과 상관없이 센다 — 방마다 켜는 「항상 위에 유지」
// 창(층 3)도 가림이다(2026-12-08 실측). 보던 보통 창이 하나도 없으면 0.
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

// 이번 실행이 창을 앞으로 내기 전(KAKAO_COVER_BEFORE = 「<covering>,<spillIn>」, 창을 앞으로 낸 실행만 있다)보다 카톡 창이 다른 앱 창을 더 가리는가.
function coverGrew(pid) {
  const before = envGet('KAKAO_COVER_BEFORE');
  if (!before) return false;
  const [covered, spill] = before.split(',').map(Number);
  const ws = stack();
  return coveringIn(ws, pid) > covered || spillIn(ws, pid) > spill;
}

// 사람이 안 쓰는 계정: 방금 올린 창이 가리면 바로 숨긴다. sec초까지 몇 밀리초마다 보며 가리는 순간 숨기고, 안 가리면 그대로 둔다.
// 부른 쪽(파이썬)이 따로 확인하려면 화면 스크립트를 새로 켜야 해 0.2초쯤 늦다. 숨겼으면 true.
function hideCover(pid, sec) {
  if (!agentOnly() || !envGet('KAKAO_COVER_BEFORE') || appIsFront(pid)) return false;
  const end = Date.now() + sec * 1000;
  while (!coverGrew(pid)) {
    if (Date.now() >= end) return false;
    delay(0.01);
  }
  return setVisible(pid, false);
}
// 「전송」을 누른 뒤: 카톡이 전송을 처리한 것(taken — 입력칸이 비거나 시트가 닫힘)을 보자마자, 늦어도 0.5초에 가리는지 보고 숨긴다.
function hideSent(pid, taken) {
  if (!agentOnly() || !envGet('KAKAO_COVER_BEFORE')) return false;
  waitFor(() => taken() || null, 25, 0.02);
  return hideCover(pid, 0);
}

// 창을 앞으로 내기 바로 앞에서, 그 창이 보던 창 아래에 놓이는 때를 KAKAO_LOW_UNTIL(epoch 초)까지 기다려 본다(kakao_click.py --until).
// 부른 쪽도 스크립트를 켜기 전에 기다리지만, 원글을 찾는 몇 초 사이에 사용자가 화면 키보드를 누를 수 있다(2026-12-18 답장: 켠 지 15초 뒤에
// 메뉴가 떴고 위로 갔다). 값이 없으면 보지 않는다. 돌려주는 값: 남은 까닭 또는 ''.
function awaitLow() {
  const until = envGet('KAKAO_LOW_UNTIL');
  if (!until) return '';
  const app = Application.currentApplication();
  app.includeStandardAdditions = true;
  const path = envGet('KAKAO_CLICK_PY').replace(/'/g, "'\\''");
  return JSON.parse(app.doShellScript("/usr/bin/python3 '" + path + "' --until " + Number(until))).why;
}

// 이 카톡의 채팅 창이 지금 보이는 화면 공간에 하나도 없는가 — 사용자가 다른 앱을 전체 화면으로 쓰는 중 등(references/window-behavior.md).
// 2026-12-12 실측: 다른 앱이 전체 화면인 동안 카톡 접근성 창 목록(AXWindows)은 0개였고, 화면 밖까지 담는
// 창 목록(CGWindowList)에는 채팅 창이 그대로 있었다. 그걸 「창이 닫혔다」로 보면 창 열기가 메뉴 「창 → 채팅」만 누르고 실패하며 다음 앞 창까지 바꾼다.
// 숨긴 앱도 접근성 창이 사라지므로(references/window-behavior.md 「해 봤지만 안 되는 것」) 빼고, 본창(「카카오톡」)·안쪽 창(「Window」)도 센다 — 본창만 닫아 둔
// 카톡도 접근성 창이 0개일 수 있는데 그때는 예전처럼 열어야 한다. 채팅 창 제목을 못 읽으면(화면 기록 권한 없음) false.
// axCount: AXWindows 개수(못 읽었으면 null), cgWindows: CGWindowListCopyWindowInfo(화면 밖 포함) 항목들.
function otherSpaceFrom(hidden, axCount, cgWindows, pid) {
  if (hidden || axCount !== 0) return false;
  const chats = cgWindows.filter((w) => w.kCGWindowOwnerPID === pid && w.kCGWindowLayer === 0 && w.kCGWindowName
    && ['카카오톡', 'Window'].indexOf(w.kCGWindowName) < 0);
  return chats.length > 0 && !chats.some((w) => w.kCGWindowIsOnscreen);
}
function onOtherSpace(p) {
  const ax = axList(p.app, 'AXWindows');
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListExcludeDesktopElements, 0))) || [];
  return otherSpaceFrom(appHidden(p.pid), ax ? ax.length : null, ws, p.pid);
}

function appWindows(p) { return axArr(p.app, 'AXWindows'); }
function winTitle(w) { return axStr(w, 'AXTitle') || ''; }
function winIdent(w) { return axStr(w, 'AXIdentifier') || ''; }
function windowsTitled(p, title) { return appWindows(p).filter((w) => nfc(winTitle(w)) === nfc(title)); }
function mainWindow(p) { return appWindows(p).find((w) => winIdent(w) === 'Main Window') || null; }
function focusedWindow(p) { return axEl(p.app, 'AXFocusedWindow'); }
function isMainWin(w) { return axVal(w, 'AXMain') === true; }
// 초점 요소의 역할·설명 {role, desc}. 없으면 null.
function focusedEl(p) {
  const el = axEl(p.app, 'AXFocusedUIElement');
  return el ? { role: axStr(el, 'AXRole'), desc: String(axStr(el, 'AXDescription') || '') } : null;
}
// 메뉴 막대의 항목(예: menuItem(p, '창', '채팅')). 없으면 null. 하위 메뉴가 달린 항목은 누르면 메뉴가 펼쳐진 채 남는다(references/unsupported.md) — 부르는 쪽이 가린다.
function menuItem(p, top, name) {
  const bar = axEl(p.app, 'AXMenuBar');
  const head = bar && axArr(bar, 'AXChildren').find((m) => axStr(m, 'AXTitle') === top);
  const menu = head && axArr(head, 'AXChildren')[0];
  return (menu && axArr(menu, 'AXChildren').find((m) => axStr(m, 'AXTitle') === name)) || null;
}

// 단추 이름: 제목이 있으면 제목, 없으면 설명(「전송」·「취소」·「열기」 같은 단추를 이름으로 찾을 때).
function axName(el) { const [t, d] = axMany(el, ['AXTitle', 'AXDescription']); return t || d || ''; }
function buttonNamed(parent, name) { return axKids(parent, 'AXButton').find((b) => axName(b) === name) || null; }
function buttonDescribed(parent, desc) { return axKids(parent, 'AXButton').find((b) => axStr(b, 'AXDescription') === desc) || null; }
// 메시지 입력칸 {el, desc}(설명에 「메시지 입력」이 든 글 상자 — 답장 상태면 「답장 메시지 입력」). 없으면 null.
function chatBox(w) {
  for (const sa of axKids(w, 'AXScrollArea')) {
    for (const t of axKids(sa, 'AXTextArea')) { const d = String(axStr(t, 'AXDescription') || ''); if (/메시지 입력/.test(d)) return { el: t, desc: d }; }
  }
  return null;
}
// 입력칸 글(줄바꿈은 \n으로). 못 읽었으면 null — 빈 칸('')과 다르다. 못 읽은 칸을 빈 칸으로 보면 사용자가 치던 글을 덮어쓴다.
function boxText(el) { const v = axStr(el, 'AXValue'); return v === null ? null : v.replace(/\r\n?/g, '\n'); }
// 못 읽으면 오류를 던진다(부른 쪽의 AX_ERROR 갈래로 간다).
function mustText(el) { const v = boxText(el); if (v === null) throw new Error('입력칸 값을 못 읽음'); return v; }
// 대화 표(창의 첫 스크롤 영역 안 표)와 그 스크롤 영역·세로 막대. 없으면 null.
function chatTable(w) {
  const area = axKids(w, 'AXScrollArea')[0];
  const table = area && axKids(area, 'AXTable')[0];
  return table ? { area, table, bar: axKids(area, 'AXScrollBar')[0] || null } : null;
}
// 표의 줄 하나를 칸들 [{cell, els: [{el, role, value, desc}]}]로 읽는다. 말풍선·시각·단추를 한 번에 다 얻는다.
// 줄 하나에 수십 ms가 든다 — 늘 열어 둔 바쁜 방 창은 1,279줄을 다 읽는 데 40.8초가 걸렸다(2026-12-12 실측). 필요한 만큼만 부른다.
function rowCells(row) {
  return axKids(row).map((cell) => ({ cell, els: axKids(cell).map((el) => {
    const [role, value, desc] = axMany(el, ['AXRole', 'AXValue', 'AXDescription']);
    return { el, role, value, desc };
  }) }));
}
// 표·목록을 한 번 훑어 줄마다 rowCells를 읽는다.
function tableCells(table) { return axArr(table, 'AXRows').map(rowCells); }
// 돋보기로 여는 검색 칸(본창의 방 검색, 채팅 창의 대화 내 검색). 없으면 null.
// 이 칸은 접근성 「설명」이 비어 있고 종류가 검색 칸(AXSearchField, 종류 이름 「텍스트 필드 검색」)이다 — 2026-12-09 실측.
// 예전 System Events의 description은 설명이 없으면 종류 이름을 돌려줘서 「검색」이 든 설명으로 찾을 수 있었다.
function searchFieldOf(w) {
  return axKids(w, 'AXTextField').find((f) => {
    const [sub, kind, desc] = axMany(f, ['AXSubrole', 'AXRoleDescription', 'AXDescription']);
    return sub === 'AXSearchField' || /검색/.test(String(kind || '') + String(desc || ''));
  }) || null;
}
function sheetsOf(w) { return axKids(w, 'AXSheet'); }
// 창의 닫기 단추를 누른다. 시트가 떠 있으면(무언가 하는 중) 닫지 않는다.
function closeWindow(w) {
  if (sheetsOf(w).length) return false;
  const btn = axEl(w, 'AXCloseButton');
  return !!btn && axPress(btn) === 0;
}

// 사용자가 이 카톡을 쓰는 중에 초점을 빌려 쓰는 동안(부른 쪽이 KAKAO_FRONT_T0에 시작 시각을 준다) 사용자가 키나 마우스를 눌렀는가.
// 시트·메뉴·답장 칸은 키를 받는다 — 눌렀으면 그 단계를 누르지 않고 닫는다. 카톡 PID로 보낸 키는 이 시계에 안 잡힌다(2026-12-08 실측).
function userActed() {
  const t0 = Number(envGet('KAKAO_FRONT_T0') || 0);
  if (!t0) return false;
  const since = Date.now() / 1000 - t0;
  return $.CGEventSourceSecondsSinceLastEventType(0, 10) < since || $.CGEventSourceSecondsSinceLastEventType(0, 1) < since;
}
