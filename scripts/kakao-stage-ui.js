// 카카오톡 창이 사용자가 보던 창 위로 올라오지 않게 준비·정리한다. 대상 카톡 앱의 창만 다루고 다른 앱 창·앞 앱은 건드리지 않는다.
// 사용: osascript -l JavaScript kakao-stage-ui.js <ready|prep|closeall|finish|settle> …
//  ready                      : 방금 켠 앱을 조작할 수 있는가(본창과 채팅 목록이 있는가). {ok, step: READY|NO_WINDOW|NO_MAIN|NO_LIST}
//  prep <창 제목> [확인할 글 파일] [close-others]
//                             : 보내기 전 상태를 읽는다. {ok, front, hidden, mainMin, open, covered}
//                               글 파일을 주면(제목이 같은 방이 또 있을 때, 그 방에만 있는 최근 글) 창 안에 그 글과 똑같은 말풍선이 있는 창만 이 방의 창으로 본다
//                               (match·mismatch). close-others면 맞지 않는 같은 제목 창을 닫는다(사람이 안 쓰는 계정에서만 준다).
//                               front: 대상 카톡이 맨 앞 앱(사용자가 쓰는 중 — 이때 focusIsTarget: 초점 창이 그 채팅 창인가),
//                               hidden: 앱이 숨겨져 있음, mainMin: 본창이 최소화돼 있음,
//                               open: 그 채팅 창이 열려 있음, covered: 지금 보던 창 위에 겹쳐 있는 카톡 창 수.
//  show                       : 숨겨진 앱을 보이게 하고 최소화된 본창을 편다(둘 다 창을 다시 놓는 동작이라 부른 쪽이 조용할 때만 부른다).
//  closeall <창 제목>          : 그 제목의 채팅 창을 모두 닫는다(이름이 같은 방이 둘일 때). {ok, closed}
//  finish <창 제목> <close 0|1> <rehide 0|1> <list 0|1> <gate 초>
//                             : 보낸 뒤. close=1이면 그 채팅 창을, list=1이면 오픈프로필 대화 목록 창(제목 없는 표 창)을 닫는다.
//                               rehide=1이면 앱을 다시 숨긴다. 카톡 창이 보던 창 위에 겹쳐 있고 지금 조용하면(마지막 키 입력 뒤 gate초 넘음)
//                               앱을 숨겼다 바로 보여 창을 아래로 내린다. {ok, step: CLEAR|LOWERED|STILL_COVERED|REHIDDEN, covered, quiet}
//  settle <초> <gate 초>       : 끝났는데 아직 겹쳐 있을 때 따로 띄워 두는 뒷정리. 조용해질 때까지 기다렸다가 숨겼다 보여 내린다.
// 근거(2026-12-07 실측 27건, 복제한 카톡 앱의 창만 조작, 초당 20~60번 창 순서 기록):
//   - 뒤에 있는 카톡이 새 창을 열면, 사용자가 마지막 키를 누른 지 9초 안이었던 10건은 모두 보던 창 **위**에 떴고(1.3~8.8초),
//     13초 넘게 키 입력이 없던 17건은 모두 보던 창 바로 **아래**에 떴다(13~883초). 앞 앱이 무엇인지와는 상관없었다.
//   - 앱을 숨겼다 보이는 동작도 같다: 조용할 때 하면 창이 보던 창 아래로 내려가고, 타자 중에 하면 그대로 위다.
//   - 보던 창 아래에 이미 열려 있는 채팅 창에는 글 전송·파일 시트·확인 시트·닫기를 해도 아무것도 위로 올라오지 않았다.
//   - 말풍선 메뉴(AXShowMenu)와 본창 최소화 풀기는 조용해도 창을 위로 올린다. 맨 위 창을 닫으면 본창이 그 자리로 올라온다.
//   - 그래서 창을 여는 일은 조용할 때만 하고(kakao-send.py가 기다린다), 답장 메뉴 뒤에는 바로 숨겼다 보여 내린다. 최소화는 쓰지 않는다.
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

function stack() {
  const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  return ws.filter((w) => w.kCGWindowLayer === 0 && w.kCGWindowBounds.Width >= 50 && w.kCGWindowBounds.Height >= 50)
    .map((w) => ({ pid: w.kCGWindowOwnerPID, b: [w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height].map(Math.round) }));
}

function overlap(a, b) {
  return Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
}

function frontPid(se) {
  try { return se.processes.whose({ frontmost: true })()[0].unixId(); } catch (e) { return -1; }
}

// 앞 앱의 맨 위 창 위에 겹쳐 있는 대상 앱 창의 수. 앞 앱에 보이는 창이 없으면 0.
function covering(pid, front) {
  const ws = stack();
  const fi = ws.findIndex((w) => w.pid === front);
  if (fi < 0) return 0;
  return ws.slice(0, fi).filter((w) => w.pid === pid && overlap(w.b, ws[fi].b) > 400).length;
}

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

function ident(w) { try { return w.attributes.byName('AXIdentifier').value() || ''; } catch (e) { return ''; } }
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
        // 제목이 같은 방이 또 있다 — 이 방에만 있는 최근 글(a2 파일)이 창 안에 있는 창만 이 방의 창으로 본다
        const want = norm(ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(a2, $.NSUTF8StringEncoding, null)) || '');
        const match = wins.filter((w) => want && hasText(w, want));
        out.match = match.length;
        out.mismatch = wins.length - match.length;
        out.open = match.length === 1 && out.mismatch === 0;
        if (a3 === 'close-others' && match.length <= 1 && out.mismatch) {
          for (const w of wins) { if (match.indexOf(w) < 0 && closeWindow(w)) { out.closedOthers = (out.closedOthers || 0) + 1; delay(0.2); } }
          out.mismatch -= out.closedOthers || 0;
          out.open = match.length === 1 && out.mismatch === 0;
        }
      }
      out.covered = out.front ? 0 : covering(pid, front);
      out.quiet = Math.round(quietSeconds() * 10) / 10;
      if (out.front && a1) {
        // 사용자가 이 카톡을 쓰는 중이다 — 지금 초점이 있는 창이 보내려는 방의 창인지 알려 준다(그 방이면 부른 쪽이 기다린다)
        try { out.focusIsTarget = String(p.attributes.byName('AXFocusedWindow').value().name()).normalize('NFC') === String(a1).normalize('NFC'); } catch (e) { out.focusIsTarget = null; }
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
    if (mode === 'finish') {
      const gate = Number(a5 || 15);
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
      if (a3 === '1') { out.rehidden = setVisible(p, false); return done({ ok: true, step: 'REHIDDEN' }); }
      const front = frontPid(se);
      if (front === pid) return done({ ok: true, step: 'APP_IS_FRONT' });
      out.covered = covering(pid, front);
      out.quiet = Math.round(quietSeconds() * 10) / 10;
      if (out.covered && out.quiet >= gate) {
        out.lowered = lower(p);
        delay(0.15);
        out.covered = covering(pid, frontPid(se));
      }
      return done({ ok: !out.covered, step: out.covered ? 'STILL_COVERED' : out.lowered ? 'LOWERED' : 'CLEAR' });
    }
    if (mode === 'settle') {
      const end = Date.now() + Number(a1 || 180) * 1000;
      const gate = Number(a2 || 15);
      while (Date.now() < end) {
        const front = frontPid(se);
        if (front === pid || !covering(pid, front)) return done({ ok: true, step: 'CLEAR' });
        if (quietSeconds() >= gate) { lower(p); delay(0.2); } else delay(1);
      }
      return done({ step: 'SETTLE_TIMEOUT' });
    }
    return done({ step: 'BAD_MODE' });
  } catch (e) {
    return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
