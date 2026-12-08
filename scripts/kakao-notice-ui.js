// 열린 카카오톡 채팅 창의 공지(톡게시판)를 읽는다. 공지 본문은 로컬 DB에 없고 화면에만 있다.
// 평소 방 열기에서는 부르지 않는다 — 공지를 확인하라고 할 때만(kakao-send.py --notice).
// 사용: osascript -l JavaScript kakao-notice-ui.js <창 제목>
// 순서: 그 채팅 창을 카톡의 주 창(AXMain)으로 → 메뉴 「채팅 → 공지」(옛 판은 「톡게시판」) AXPress → 새로 생긴 공지 창(방 이름과 같은 제목, 속은 웹 화면)의
//   글자 값을 AX C API로 모두 읽기 → 공지 창만 닫기. 공지가 없으면 「현재 등록된 공지가 없습니다.」 같은 안내 글이 읽힌다.
//   메뉴는 카톡의 주 창에 대해 동작하므로 주 창이 그 채팅 창인지 확인한 뒤에만 누른다(아니면 WINDOW_NOT_MAIN).
//   채팅 창을 AXRaise로 올리지 않는다. 키·마우스·클립보드를 쓰지 않는다. 게시판 창은 새 창이다 — 사용자가 방금 키를 눌렀으면
//   보던 창 위에 뜨므로(kakao-stage-ui.js 머리말) 부른 쪽이 조용할 때만 부른다.
// 공지 창 찾기는 방 창(주 창)을 빼고 「제목이 방 이름과 같은 창」과 「메뉴를 누른 뒤 새로 생긴 창」만 훑는다. 창마다 요소 트리를 다 훑으면
//   메시지가 많은 방 창 하나에 3.5초(요소 979개), 창 5개에 6.9초가 걸려 기다림 50번이 60초 제한을 넘겼다(2026-12-08 UI_TIMEOUT).
// 정리: osascript -l JavaScript kakao-notice-ui.js <창 제목> --close — 실패 뒤 남은 공지 창(제목이 같고 속이 설명 「공지」 웹 화면인 창)만 닫는다.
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
// 공지 창 속 웹 화면의 설명: 메뉴로 열면 「공지」, 채팅 창의 공지 띠를 눌러 열면 톡보드 게시글 창이라 「게시글」(2026-12-08)
const WEB_NAMES = BOARD_NAMES.concat(['게시글']);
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

function closeBoards(pid, title) {
  const nfc = (s) => String(s).normalize('NFC');
  let closed = 0;
  for (const x of axArr($.AXUIElementCreateApplication(pid), 'AXWindows')) {
    if (nfc(axStr(x, 'AXTitle') || '') !== nfc(title)) continue;
    const web = axWeb(x, 8);
    if (!web || WEB_NAMES.indexOf(axStr(web, 'AXDescription') || '') < 0) continue;
    const btn = axGet(x, 'AXCloseButton');
    if (btn && $.AXUIElementPerformAction(ObjC.castRefToObject(btn), $('AXPress')) === 0) closed++;
  }
  return closed;
}

function run(argv) {
  const [title, mode] = argv;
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
  if (mode === '--close') {
    try { return done({ ok: true, step: 'BOARDS_CLOSED', closed: closeBoards(p.unixId(), title) }); }
    catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  }
  try {
    const nfc = (s) => String(s).normalize('NFC');
    // 공지·게시글 창도 방 이름과 같은 제목이다 — 같은 제목이 여럿이면 메시지 입력칸(바로 아래 스크롤 영역 안의 글 상자)이 있는 창을 방 창으로 본다
    const same = p.windows().filter((x) => { try { return nfc(x.name()) === nfc(title); } catch (e) { return false; } });
    const hasInput = (x) => { try { return x.scrollAreas().some((s) => s.textAreas().length > 0); } catch (e) { return false; } };
    const w = same.length > 1 ? (same.find(hasInput) || same[0]) : same[0];
    if (!w) return done({ step: 'WINDOW_NOT_OPEN', title });
    const isMain = () => { try { return w.attributes.byName('AXMain').value() === true; } catch (e) { return false; } };
    // 이미 주 창이면 AXMain을 다시 넣지 않는다 — 뒤에 있는 앱에서 또 넣으면 그 창이 앞 앱 창 위로 올라올 수 있다(SKILL.md §8-6)
    if (!isMain()) { try { w.attributes.byName('AXMain').value = true; } catch (e) {} }
    for (let i = 0; i < 10 && !isMain(); i++) delay(0.1);
    if (!isMain()) return done({ step: 'WINDOW_NOT_MAIN' });
    const pid = p.unixId();
    // 공지 창: 26.10에서는 채팅 창과 제목이 같은 따로 뜨는 창이고, 속은 웹 화면(AXWebArea, 설명 「공지」)이다.
    // System Events로는 웹 화면 속 요소가 안 읽혀(역할이 null) AX C API로 읽는다. 본창에도 웹 화면(광고)이 있어 설명으로 가린다.
    const appEl = $.AXUIElementCreateApplication(pid);
    const mainRef = axGet(appEl, 'AXMainWindow');
    const chatEl = mainRef ? ObjC.castRefToObject(mainRef) : null;
    const before = axArr(appEl, 'AXWindows');
    const isChat = (x) => !!chatEl && !!$.CFEqual(x, chatEl);
    const isNew = (x) => !before.some((b) => !!$.CFEqual(x, b));
    const findBoard = () => {
      for (const x of axArr(appEl, 'AXWindows')) {
        if (isChat(x)) continue;
        if (nfc(axStr(x, 'AXTitle') || '') !== nfc(title) && !isNew(x)) continue;
        const web = axWeb(x, 8);
        if (web && WEB_NAMES.indexOf(axStr(web, 'AXDescription') || '') >= 0) return { win: x, web };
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
      let enabled = true;
      if (item) { try { enabled = item.enabled(); } catch (e) {} }
      if (item && enabled) {
        item.actions.byName('AXPress').perform();
      } else {
        // 메뉴 막대의 「채팅」 메뉴는 앱이 앞에 없을 때 빠져 있을 수 있다(2026-12-08 두 계정 모두 Apple·앱·편집·창·도움말만).
        // 그때는 채팅 창 위쪽 공지 띠(설명 「chatview banner …」 그림 바로 앞의 누름 단추)를 누른다. 띠가 없으면 멈춘다.
        const kids = chatEl ? axArr(chatEl, 'AXChildren') : [];
        const bi = kids.findIndex((k) => (axStr(k, 'AXDescription') || '').indexOf('chatview banner') === 0);
        const btn = bi > 0 && axStr(kids[bi - 1], 'AXRole') === 'AXButton' ? kids[bi - 1] : null;
        if (!btn) return done({ step: item ? 'BOARD_MENU_DISABLED' : 'NO_BOARD_MENU' });
        out.banner = kids.slice(bi + 1, bi + 3).map((k) => axStr(k, 'AXValue')).filter((v) => v);
        if ($.AXUIElementPerformAction(btn, $('AXPress')) !== 0) return done({ step: 'BANNER_PRESS_FAILED' });
        out.menu = 'banner';
      }
      for (let i = 0; i < 50 && !board; i++) { delay(0.1); board = findBoard(); }
    }
    if (!board) return done({ step: 'NO_BOARD' });
    // 공지 내용은 창이 뜬 뒤 조금 있다가 찬다 — 글자 수가 두 번 같을 때까지(최대 약 5초) 다시 읽는다
    // 공지 항목은 글자 요소가 아니라 목록(AXList) 안 단추의 제목이다(26.10). 게시글 공지는
    //   「<글쓴이> <날짜> [중요 공지] <제목> <본문 앞부분>…\n게시글 자세히 보기」, 채팅 글을 고정한 공지는 「<글쓴이> <날짜> <글 전문>」.
    //   같은 목록에 「공지 해제」 같은 짧은 조작 단추가 섞여 있다. 글자만 모으면 안내 문구만 읽힌다(2026-12-08 공지 2개 걸린 방에서 확인).
    //   게시글 본문 전문은 게시글 창(공지 띠 누름 길)에서 글자로 읽힌다.
    const read = () => {
      const texts = [];
      const items = [];
      (function walk(e, depth, inList) {
        if (depth > 20 || texts.length > 400) return;
        const role = axStr(e, 'AXRole');
        if (role === 'AXStaticText') { const v = axStr(e, 'AXValue'); if (v && v.trim()) texts.push(v); return; }
        if (role === 'AXButton' && inList) {
          const t = axStr(e, 'AXTitle') || '';
          if (t.trim().length > 10) items.push(t);
          return;
        }
        for (const c of axArr(e, 'AXChildren')) walk(c, depth + 1, inList || role === 'AXList');
      })(board.web, 0, false);
      return { texts, items };
    };
    let texts = [];
    let items = [];
    let last = -1;
    for (let i = 0; i < 16; i++) {
      delay(0.3);
      ({ texts, items } = read());
      const size = texts.join('').length + items.join('').length;
      if (size && size === last) break;
      last = size;
    }
    // 공지 창만 닫는다(그 창의 닫기 단추). 채팅 창과 본창은 건드리지 않는다
    const btn = axGet(board.win, 'AXCloseButton');
    out.boardClosed = !!btn && $.AXUIElementPerformAction(ObjC.castRefToObject(btn), $('AXPress')) === 0;
    return done({ ok: true, step: 'NOTICE_READ', texts, items });
  } catch (e) {
    return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
