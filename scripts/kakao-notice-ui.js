// 열린 카카오톡 채팅 창의 공지(톡게시판)를 읽는다. 공지 본문은 로컬 DB에 없고 화면에만 있다.
// 평소 방 열기에서는 부르지 않는다 — 공지를 확인하라고 할 때만(kakao-send.py --notice).
// 사용: osascript -l JavaScript kakao-notice-ui.js <창 제목>
// 순서: 그 채팅 창을 카톡의 주 창(AXMain)으로 → 메뉴 「채팅 → 공지」(옛 판은 「톡게시판」) AXPress → 새로 생긴 공지 창(방 이름과 같은 제목, 속은 웹 화면)의
//   글자 값을 AX C API로 모두 읽기 → 공지 창만 닫기. 공지가 없으면 「현재 등록된 공지가 없습니다.」 같은 안내 글이 읽힌다.
//   메뉴는 카톡의 주 창에 대해 동작하므로 주 창이 그 채팅 창인지 확인한 뒤에만 누른다(아니면 WINDOW_NOT_MAIN).
//   채팅 창을 AXRaise로 올리지 않는다. 키·마우스·클립보드를 쓰지 않는다. 게시판 창은 새 창이다 — 사용자가 방금 키를 눌렀으면
//   보던 창 위에 뜨므로(kakao-stage-ui.js 머리말) 부른 쪽이 조용할 때만 부른다.
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
// 창·메뉴 이름(채팅, 공지, 톡게시판)은 한국어 UI에서 확인한 값이다(26.10의 「채팅」 메뉴: 채팅방 서랍·공지·투표·일정·톡보드).
// 출력: 한 줄 JSON {ok, step, texts: [글자 값…]}
ObjC.import('Foundation');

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

ObjC.import('ApplicationServices');
const BOARD_NAMES = ['공지', '톡게시판'];
function axGet(el, attr) { const r = Ref(); return $.AXUIElementCopyAttributeValue(el, $(attr), r) === 0 ? r[0] : null; }
function axArr(el, attr) {
  const v = axGet(el, attr);
  if (!v) return [];
  const a = ObjC.castRefToObject(v);
  const out = [];
  for (let k = 0; k < Number(a.count); k++) out.push(a.objectAtIndex(k));
  return out;
}
function axStr(el, attr) { const v = axGet(el, attr); if (!v) return null; try { const u = ObjC.unwrap(ObjC.castRefToObject(v)); return typeof u === 'string' ? u : null; } catch (e) { return null; } }
function axWeb(el, depth) {
  if (depth < 0) return null;
  for (const k of axArr(el, 'AXChildren')) {
    if (axStr(k, 'AXRole') === 'AXWebArea') return k;
    const r = axWeb(k, depth - 1);
    if (r) return r;
  }
  return null;
}

function run(argv) {
  const [title] = argv;
  const se = Application('System Events');
  const out = { ok: false, step: '', texts: [] };
  const done = (o) => JSON.stringify(Object.assign(out, o));
  if (!title) return done({ step: 'NO_TITLE' });
  let p;
  try {
    const k = kakaoProcess(se);
    if (k.err) return done(Object.assign({ step: k.err }, k));
    p = k.p;
  } catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  try {
    const nfc = (s) => String(s).normalize('NFC');
    const w = p.windows().find((x) => { try { return nfc(x.name()) === nfc(title); } catch (e) { return false; } });
    if (!w) return done({ step: 'WINDOW_NOT_OPEN', title });
    const isMain = () => { try { return w.attributes.byName('AXMain').value() === true; } catch (e) { return false; } };
    if (!isMain()) { try { w.attributes.byName('AXMain').value = true; } catch (e) {} }
    for (let i = 0; i < 10 && !isMain(); i++) delay(0.1);
    if (!isMain()) return done({ step: 'WINDOW_NOT_MAIN' });
    const pid = p.unixId();
    // 공지 창: 26.10에서는 채팅 창과 제목이 같은 따로 뜨는 창이고, 속은 웹 화면(AXWebArea, 설명 「공지」)이다.
    // System Events로는 웹 화면 속 요소가 안 읽혀(역할이 null) AX C API로 읽는다. 본창에도 웹 화면(광고)이 있어 설명으로 가린다.
    const findBoard = () => {
      for (const x of axArr($.AXUIElementCreateApplication(pid), 'AXWindows')) {
        const web = axWeb(x, 8);
        if (web && BOARD_NAMES.indexOf(axStr(web, 'AXDescription') || '') >= 0) return { win: x, web };
      }
      return null;
    };
    let board = findBoard();
    out.wasOpen = !!board;
    if (!board) {
      // 메뉴 이름은 카톡 판마다 다르다: 26.10은 「채팅 → 공지」(투표·일정·톡보드와 따로), 그 앞 판은 「채팅 → 톡게시판」
      let item = null;
      for (const nm of BOARD_NAMES) {
        try { const m = p.menuBars[0].menuBarItems.byName('채팅').menus[0].menuItems.byName(nm); m.name(); item = m; out.menu = nm; break; } catch (e) {}
      }
      if (!item) return done({ step: 'NO_BOARD_MENU' });
      let enabled = true;
      try { enabled = item.enabled(); } catch (e) {}
      if (!enabled) return done({ step: 'BOARD_MENU_DISABLED' });
      item.actions.byName('AXPress').perform();
      for (let i = 0; i < 50 && !board; i++) { delay(0.1); board = findBoard(); }
    }
    if (!board) return done({ step: 'NO_BOARD' });
    // 공지 내용은 창이 뜬 뒤 조금 있다가 찬다 — 글자 수가 두 번 같을 때까지(최대 약 5초) 다시 읽는다
    const read = () => {
      const texts = [];
      (function walk(e, depth) {
        if (depth > 20 || texts.length > 400) return;
        const role = axStr(e, 'AXRole');
        if (role === 'AXStaticText') { const v = axStr(e, 'AXValue'); if (v && v.trim()) texts.push(v); return; }
        for (const c of axArr(e, 'AXChildren')) walk(c, depth + 1);
      })(board.web, 0);
      return texts;
    };
    let texts = [];
    let last = -1;
    for (let i = 0; i < 16; i++) {
      delay(0.3);
      texts = read();
      const size = texts.join('').length;
      if (size && size === last) break;
      last = size;
    }
    // 공지 창만 닫는다(그 창의 닫기 단추). 채팅 창과 본창은 건드리지 않는다
    const btn = axGet(board.win, 'AXCloseButton');
    out.boardClosed = !!btn && $.AXUIElementPerformAction(ObjC.castRefToObject(btn), $('AXPress')) === 0;
    return done({ ok: true, step: 'NOTICE_READ', texts });
  } catch (e) {
    return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
