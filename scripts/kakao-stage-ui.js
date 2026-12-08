// 카카오톡 창이 사용자가 보던 창을 가리지 않게 준비·정리한다. 대상 카톡 앱의 창만 다루고 다른 앱 창·앞 앱은 건드리지 않는다.
// 사용: osascript -l JavaScript kakao-stage-ui.js <ready|prep|show|closeall|duck|finish> …
//  ready                      : 방금 켠 앱을 조작할 수 있는가(본창과 채팅 목록이 있는가). {ok, step: READY|NO_WINDOW|NO_MAIN|NO_LIST}
//  prep <창 제목> [확인 자료 파일] [close-others]
//                             : 보내기 전 상태를 읽는다. {ok, front, hidden, mainMin, open, covered}
//                               확인 자료(JSON {text, room, twins} — kakao-send.py check_file)를 주면 이 방의 창으로 보는 창은 둘 중 하나다:
//                               ① 창 안에 text(그 방에만 있는 최근 글)와 똑같은 말풍선이 있다, ② 창 표시(readMarks)가 room과 어긋나지 않고
//                               제목이 같은 다른 방(twins)마다 다른 표시가 하나 이상 있다(judge). 근거는 why(예: ["text"], ["kind","times"]).
//                               (match·mismatch). close-others면 맞지 않는 같은 제목 창을 닫는다(사람이 안 쓰는 계정에서만 준다).
//                               front: 대상 카톡이 맨 앞 앱(사용자가 쓰는 중 — 이때 focusIsTarget: 초점 창이 그 채팅 창인가,
//                               focusWin: 사용자가 쓰는 창 {title, frame, main(본창인가), role, desc} — 부른 쪽이 다른 방 창을 열어도 되는지 정하는 데만 쓴다.
//                               초점을 돌려놓을 창은 kakao-open-ui.js가 초점을 가져가기 직전에 다시 읽는다),
//                               hidden: 앱이 숨겨져 있음, mainMin: 본창이 최소화돼 있음,
//                               open: 그 채팅 창이 열려 있음, covered: 지금 보던 창 위에 겹쳐 있는 카톡 창 수.
//  show                       : 숨겨진 앱을 보이게 하고 최소화된 본창을 편다(둘 다 창을 다시 놓는 동작이다 — 놓이는 자리는 아래 근거).
//  closeall <창 제목>          : 그 제목의 채팅 창을 모두 닫는다(이름이 같은 방이 둘일 때). {ok, closed}
//  duck <lower 0|1>           : 화면 조작 한 단계가 끝난 직후. 카톡 창이 보던 창 위에 겹쳐 있으면 내린다: lower=1(마지막 누름이 보통 창)이면
//                               앱을 숨겼다 바로 보여 아래로 내리고, lower=0이거나 그래도 겹쳐 있으면 앱을 숨겨 둔다.
//                               {ok, step: CLEAR|LOWERED|HIDDEN_COVERED|STILL_COVERED(숨기지 못함)|APP_IS_FRONT, covered}
//  finish <창 제목> <close 0|1> <rehide 0|1> <list 0|1> <lower 0|1>
//                             : 보낸 뒤. close=1이면 그 채팅 창을, list=1이면 오픈프로필 대화 목록 창(제목 없는 표 창)을 닫는다.
//                               rehide=1이면 앱을 다시 숨긴다(REHIDDEN — 그사이 사용자가 이 카톡을 앞에 두고 쓰면 숨기지 않는다).
//                               아니면 duck과 같이 겹침을 푼다.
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
ObjC.import('CoreGraphics');

function envGet(k) {
  const v = $.NSProcessInfo.processInfo.environment.objectForKey(k);
  return v.isNil() ? '' : ObjC.unwrap(v);
}

function kakaoProcess(se) {
  const bundle = envGet('KAKAO_BUNDLE_ID') || 'com.kakao.KakaoTalkMac';
  const pid = Number(envGet('KAKAO_PID') || 0);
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

// 화면에 보이는 창을 앞에서 뒤 순서로(모든 층). 50×50보다 작은 것과 거의 투명한 덮개는 뺀다.
function stack() {
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  return ws.filter((w) => w.kCGWindowBounds.Width >= 50 && w.kCGWindowBounds.Height >= 50 && !(w.kCGWindowAlpha < 0.05))
    .map((w) => ({ pid: w.kCGWindowOwnerPID, layer: w.kCGWindowLayer, b: [w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height].map(Math.round) }));
}

function overlap(a, b) {
  return Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
}

function frontPid(se) {
  try { return se.processes.whose({ frontmost: true })()[0].unixId(); } catch (e) { return -1; }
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

// 마지막 키 누름 뒤 지난 초(0 = 로그인 세션 전체, 10 = 키 누름). 키 내용은 읽지 않는다.
function quietSeconds() { return $.CGEventSourceSecondsSinceLastEventType(0, 10); }

function setVisible(p, on) {
  p.visible = on;
  for (let i = 0; i < 25 && p.visible() !== on; i++) delay(0.02);
  return p.visible() === on;
}

function lower(p) {
  setVisible(p, false);
  return setVisible(p, true);
}

// 카톡 창이 보던 창 위에 겹쳐 있으면 내린다(머리말 duck). 끝 단계 이름을 돌려주고 out에 covered·lowered·hidden을 적는다.
function uncover(se, p, canLower, out) {
  const pid = p.unixId();
  const front = frontPid(se);
  if (front === pid) return 'APP_IS_FRONT';
  out.covered = covering(pid);
  if (!out.covered) return 'CLEAR';
  if (canLower) {
    out.lowered = lower(p);
    delay(0.15);
    if (!covering(pid)) return 'LOWERED';
  }
  out.hidden = setVisible(p, false);
  return out.hidden ? 'HIDDEN_COVERED' : 'STILL_COVERED';
}

function ident(w) { try { return w.attributes.byName('AXIdentifier').value() || ''; } catch (e) { return ''; } }
// 초점 요소의 역할·설명을 접근성 C 호출로 직접 읽는다. System Events로 AXFocusedUIElement를 읽으면 참조를 만들려고 창들을 앞에서부터 훑어
// 사람이 쓰는 계정에서 수십 초 걸렸다(kakao-open-ui.js focusedEl과 같음, 2026-12-08 실측 47.5초).
ObjC.import('ApplicationServices');
function focusedEl(pid) {
  const get = (el, attr) => { const r = Ref(); return $.AXUIElementCopyAttributeValue(el, $(attr), r) === 0 ? r[0] : null; };
  const str = (el, attr) => { const v = get(el, attr); if (!v) return null; try { return ObjC.unwrap(ObjC.castRefToObject(v)); } catch (e) { return null; } };
  const v = get($.AXUIElementCreateApplication(pid), 'AXFocusedUIElement');
  if (!v) return null;
  const el = ObjC.castRefToObject(v);
  return { role: str(el, 'AXRole'), desc: String(str(el, 'AXDescription') || '') };
}
function mainWindow(p) { try { return p.windows().find((w) => ident(w) === 'Main Window') || null; } catch (e) { return null; } }
function minimized(w) { try { return w.attributes.byName('AXMinimized').value() === true; } catch (e) { return false; } }
function chatWindows(p, title) {
  const nfc = (s) => String(s).normalize('NFC');
  try { return p.windows().filter((w) => { try { return nfc(w.name()) === nfc(title) && ident(w) !== 'Main Window'; } catch (e) { return false; } }); } catch (e) { return []; }
}
const norm = (x) => String(x || '').replace(/\r\n?/g, '\n').trim();
// 채팅 창 대화 표에서 마지막 글자 말풍선의 글(사진·입장 안내처럼 글칸이 없는 줄은 건너뛴다)
// 그 창의 대화에 이 글과 똑같은 글자 글 말풍선이 있는가(입장 안내·날짜 줄이 끼어도 되게 마지막 줄만 보지 않는다)
function hasText(w, want) {
  try {
    const rows = w.scrollAreas[0].tables[0].rows.uiElements.textAreas.value();
    for (let i = rows.length - 1; i >= 0; i--) {
      const flat = [].concat.apply([], rows[i] || []);
      for (const v of flat) if (v && norm(v) === want) return true;
    }
  } catch (e) {}
  return false;
}
// 창에 보이는, 방을 가를 수 있는 표시(2026-12-08 실측 — 카톡 26.10). DB 값은 kakao_engine.room_marks가 같은 꼴로 만든다.
//   kind: 머리글 단추 — 「페이스톡」(보통 1:1) normal, 「댓글」(오픈채팅·오픈프로필 1:1) open, 「채팅방 서랍」(나와의 채팅) self, 없으면 null.
//   members: 「대화상대 N명」 단추. names: 프로필 단추가 있는 말풍선 줄의 보낸 사람 이름.
//   times: 날짜 줄(「2026년 12월 8일 화요일」)과 그 아래 말풍선 시각(「오후 8:37」, 「, 안읽음 1」은 뀝)을 붙인 것 — 날짜 줄을 아직 못 본 줄은 뺀다.
function readMarks(w) {
  const r = { kind: null, members: null, names: [], times: [] };
  let descs = [], titles = [];
  try { descs = w.buttons.description(); } catch (e) {}
  try { titles = w.buttons.title(); } catch (e) {}
  if (descs.indexOf('페이스톡') >= 0) r.kind = 'normal';
  else if (descs.indexOf('댓글') >= 0) r.kind = 'open';
  else if (descs.indexOf('채팅방 서랍') >= 0) r.kind = 'self';
  for (const t of titles) { const m = /^대화상대 (\d+)명$/.exec(t || ''); if (m) r.members = Number(m[1]); }
  try {
    const rows = w.scrollAreas[0].tables[0].rows;
    const st = rows.uiElements.staticTexts.value();
    const bd = rows.uiElements.buttons.description();
    let day = '';
    for (let i = 0; i < st.length; i++) {
      const texts = [].concat.apply([], st[i] || []), btns = [].concat.apply([], bd[i] || []);
      const dm = btns.map((b) => /^\d{4}년 \d{1,2}월 \d{1,2}일/.exec(b || '')).find(Boolean);
      if (dm) { day = dm[0]; continue; }
      const tm = texts.map((s) => /^(오전|오후) \d{1,2}:\d{2}/.exec(s || '')).find(Boolean);
      if (tm && day) r.times.push(day + ' ' + tm[0]);
      if (btns.indexOf('프로필') >= 0) { const n = texts.find((s) => s && !/^(오전|오후) \d/.test(s)); if (n) r.names.push(String(n).normalize('NFC')); }
    }
  } catch (e) {}
  return r;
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

function closeWindow(w) {
  let busy = false;
  try { busy = w.sheets.length > 0; } catch (e) {}
  if (busy) return false;
  const btn = w.buttons().find((b) => { try { return b.subrole() === 'AXCloseButton'; } catch (e) { return false; } });
  if (!btn) return false;
  btn.actions.byName('AXPress').perform();
  return true;
}

function run(argv) {
  const [mode, a1, a2, a3, a4, a5] = argv;
  const se = Application('System Events');
  const out = { ok: false, step: '' };
  const done = (o) => JSON.stringify(Object.assign(out, o));
  let p;
  try {
    const k = kakaoProcess(se);
    if (k.err) return done(Object.assign({ step: k.err }, k));
    p = k.p;
  } catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  try {
    const pid = p.unixId();
    if (mode === 'ready') {
      let names = [];
      try { names = p.windows.name(); } catch (e) { return done({ step: 'NO_WINDOW' }); }
      if (!names.length) return done({ step: 'NO_WINDOW' });
      const main = mainWindow(p);
      if (!main) return done({ step: 'NO_MAIN' });
      let hasList = false;
      try { hasList = main.scrollAreas.length > 0 && main.scrollAreas[0].uiElements.length > 0; } catch (e) {}
      return done({ ok: hasList, step: hasList ? 'READY' : 'NO_LIST' });
    }
    if (mode === 'prep') {
      const front = frontPid(se);
      const main = mainWindow(p);
      out.front = front === pid;
      out.hidden = !p.visible();
      out.mainMin = !!main && minimized(main);
      const wins = a1 ? chatWindows(p, a1) : [];
      out.open = wins.length > 0;
      if (a2 && wins.length) {
        // 제목이 같은 방이 또 있거나 사람이 안 쓰는 계정이다 — 확인 자료(a2 파일)에 맞는 창만 이 방의 창으로 본다(judge)
        const spec = JSON.parse(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(a2, $.NSUTF8StringEncoding, null)) || '{}');
        const want = norm(spec.text);
        const match = [];
        for (const w of wins) {
          const hit = want && hasText(w, want);
          const why = judge(Object.assign({ text: hit }, hit || !spec.room ? { names: [], times: [] } : readMarks(w)), spec);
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
      out.quiet = Math.round(quietSeconds() * 10) / 10;
      if (out.front && a1) {
        // 사용자가 이 카톡을 쓰는 중이다 — 지금 초점이 있는 창이 보내려는 방의 창인지 알려 준다(그 방이면 부른 쪽이 기다린다)
        try { out.focusIsTarget = String(p.attributes.byName('AXFocusedWindow').value().name()).normalize('NFC') === String(a1).normalize('NFC'); } catch (e) { out.focusIsTarget = null; }
        try {
          const fw = p.attributes.byName('AXFocusedWindow').value();
          const fe = focusedEl(p.unixId());
          out.focusWin = { title: String(fw.name()), frame: fw.position().concat(fw.size()).map(Math.round), main: ident(fw) === 'Main Window' };
          if (fe) { out.focusWin.role = fe.role; out.focusWin.desc = fe.desc; }
        } catch (e) {}
      }
      return done({ ok: true, step: 'READY' });
    }
    if (mode === 'show') {
      if (!p.visible()) out.shown = setVisible(p, true);
      const main = mainWindow(p);
      if (main && minimized(main)) {
        main.attributes.byName('AXMinimized').value = false;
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
      const step = uncover(se, p, a1 === '1', out);
      return done({ ok: step !== 'STILL_COVERED', step });
    }
    if (mode === 'finish') {
      if (a2 === '1' && a1) {
        for (const w of chatWindows(p, a1)) { if (closeWindow(w)) { out.closed = (out.closed || 0) + 1; delay(0.25); } }
      }
      if (a4 === '1') {
        for (const w of p.windows()) {
          let isList = false;
          try { isList = w.name() === '' && w.scrollAreas[0].tables.length > 0; } catch (e) {}
          if (isList && closeWindow(w)) { out.listClosed = (out.listClosed || 0) + 1; delay(0.25); }
        }
      }
      if (a3 === '1') {
        // 그사이 사용자가 이 카톡을 앞으로 꺼내 쓰고 있으면 숨기지 않는다
        if (frontPid(se) === pid) return done({ ok: true, step: 'APP_IS_FRONT' });
        out.rehidden = setVisible(p, false);
        return done({ ok: true, step: 'REHIDDEN' });
      }
      const step = uncover(se, p, a5 === '1', out);
      return done({ ok: step !== 'STILL_COVERED', step });
    }
    return done({ step: 'BAD_MODE' });
  } catch (e) {
    return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
