// 카카오톡의 열린 채팅 창으로 사진·파일을 보낸다. 마우스·키보드·클립보드를 쓰지 않고 카톡을 앞으로 띄우지 않는다(접근성만 — kakao-ax.js).
// 사용: osascript -l JavaScript kakao-attach-ui.js <창 제목> <check|send> <~/Downloads 바로 아래 파일 이름> [파일 이름 ...]
//  check : 확인 시트 「N개 전송」까지 가서 「취소」를 누른다(보내지 않는다)
//  send  : 확인 시트의 「N개 전송」을 누른다(「묶어보내기」 안내 시트가 뜨면 「확인」)
// 이름을 여러 개 주면 열기 시트에서 한 번에 함께 고른다 — 사진 여러 장은 「사진 N장」 묶음 하나(type 27)로 간다.
// 순서: 「파일전송 ⌘O」 AXPress → 채팅 창에 붙는 열기 시트 → 사이드바 「다운로드」 선택
//   → 그 이름의 파일을 골라 「열기」(계층 보기는 그 열의 AXSelectedChildren, 목록 보기는 AXSelectedRows) → 확인 시트 「N개 전송」.
// 열기 시트는 마지막에 쓴 폴더·보기 방식으로 열린다(2026-11-18: 다운로드가 아닌 폴더·계층 보기로 열려, 목록 보기만 찾던 옛 판이 NO_LIST_VIEW로 멈췄다).
// 경로 입력(⇧⌘G)은 카톡 PID로 키를 보내도 먹지 않는다 — 그래서 파일은 ~/Downloads 바로 아래에 있어야 한다(kakao-send.py가 복사하고 지운다).
// 창·버튼 이름(파일전송, 다운로드, 열기, 취소, N개 전송, 확인)은 한국어 UI에서 확인한 값이다.
// 사용자가 이 카톡을 쓰는 중에 빌려 쓰는 동안에는 「열기」·「N개 전송」 앞에서 사용자가 키나 마우스를 눌렀는지 본다(kakao-ax.js userActed) —
// 열기 시트·확인 시트는 키를 받는다(이름을 치면 다른 파일이 골라지고 Return은 「열기」·「N개 전송」을 누른다). 눌렀으면 그 단추를 누르지 않고 취소한다.
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
// 출력: 한 줄 JSON {ok, step, view, front0, front1, ...}. 실제 전송 성공 판정은 이 출력이 아니라 DB의 새 행 type.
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

// el 아래에서 역할(과 설명)이 맞는 첫 요소를 깊이 depth까지 찾는다. 줄이 많은 목록·표·계층 보기 속으로는 들어가지 않는다.
function findRole(el, role, desc, depth) {
  if (depth < 0) return null;
  const kids = axKids(el).map((k) => ({ k, m: axMany(k, ['AXRole', 'AXDescription']) }));
  for (const { k, m } of kids) if (m[0] === role && (!desc || m[1] === desc)) return k;
  for (const { k, m } of kids) {
    if (m[0] === 'AXOutline' || m[0] === 'AXTable' || m[0] === 'AXBrowser') continue;
    const f = findRole(k, role, desc, depth - 1);
    if (f) return f;
  }
  return null;
}

// 사이드바 줄의 글자들을 「|」로 이어 붙인 것(값이 없으면 이름).
function rowName(row) {
  const cell = axKids(row)[0];
  return cell ? axKids(cell).map((e) => String(axStr(e, 'AXValue') || axName(e) || '')).join('|') : '';
}

function axFindAll(el, role, depth, acc) {
  if (depth < 0) return acc;
  for (const k of axKids(el)) {
    if (axStr(k, 'AXRole') === role) acc.push(k);
    else axFindAll(k, role, depth - 1, acc);
  }
  return acc;
}
function nsArray(items) {
  const a = $.NSMutableArray.array;
  for (const x of items) a.addObject(x);
  return a;
}
// 이름마다 맞는 것이 정확히 하나여야 한다. picks[i] = [부모, 항목] 또는 오류.
function pickEach(candidates, sames) {
  const picks = [];
  for (const same of sames) {
    const hits = candidates.filter(([, , name]) => same(name));
    if (hits.length !== 1) return { err: hits.length ? 'AMBIGUOUS_FILE' : 'FILE_NOT_IN_LIST', count: hits.length, index: picks.length };
    picks.push(hits[0]);
  }
  return { picks };
}
// 열기 시트 계층 보기의 항목들 [[그 열 목록, 항목, 이름]…]. 계층 보기가 없으면 null.
function columnItems(sheet) {
  const browser = sheet && axFindAll(sheet, 'AXBrowser', 5, [])[0];
  if (!browser) return null;
  const cands = [];
  for (const list of axFindAll(browser, 'AXList', 4, [])) {
    for (const g of axKids(list)) {
      const tf = axKids(g, 'AXTextField')[0];
      if (tf) cands.push([list, g, axStr(tf, 'AXValue') || '']);
    }
  }
  return cands;
}
// 계층 보기에서 이름이 맞는 항목들을 함께 골라 둔다. 고른 항목 수(그 열 목록의 AXSelectedChildren)를 돌려준다.
// 계층 보기 항목에는 AXSelected 속성이 없어 그 열 목록의 AXSelectedChildren을 그 항목들로 바꾼다(2026-11-23 실측: 오류 값은 -25205로 돌아와도
// 실제로 골라지고 「열기」가 켜진다). 여러 개를 한 배열로 넣으면 한 번에 여러 개가 골라진다(2026-11-24 실측).
function axSelectInColumns(sheet, sames) {
  const cands = columnItems(sheet);
  if (!cands) return { err: 'AX_NO_BROWSER' };
  const r = pickEach(cands, sames);
  if (r.err) return r;
  const list = r.picks[0][0];
  if (r.picks.some(([l]) => !axSame(l, list))) return { err: 'FILES_IN_DIFFERENT_COLUMNS' };
  $.AXUIElementSetAttributeValue(list, $('AXSelectedChildren'), nsArray(r.picks.map(([, g]) => g)));
  return { selected: axArr(list, 'AXSelectedChildren').length };
}
// 목록 보기 줄 이름(2026-11-24 실측: 392줄 1.3초 — System Events로 줄마다 읽으면 20줄에 9.99초였다).
function axListRows(sheet) {
  const list = sheet && axFindAll(sheet, 'AXOutline', 6, []).find((o) => axStr(o, 'AXDescription') === '목록 보기');
  if (!list) return { err: 'AX_NO_LIST' };
  const cands = [];
  for (const row of axArr(list, 'AXRows')) {
    const cell = axKids(row)[0];
    const names = cell ? axKids(cell).map((e) => String(axStr(e, 'AXValue') || axStr(e, 'AXTitle') || '')) : [];
    for (const nm of names) if (nm) cands.push([list, row, nm]);
  }
  return { list, cands };
}
// 목록 보기에서 줄을 고른다(여러 줄이면 함께) — 목록의 AXSelectedRows를 바꾼다.
function axSelectRows(sheet, sames) {
  const { list, cands, err } = axListRows(sheet);
  if (err) return { err };
  const r = pickEach(cands, sames);
  if (r.err) return r;
  $.AXUIElementSetAttributeValue(list, $('AXSelectedRows'), nsArray(r.picks.map(([, row]) => row)));
  return { selected: axArr(list, 'AXSelectedRows').length };
}

function run(argv) {
  const [title, mode, ...names] = argv;
  loadAx();
  const out = { ok: false, step: '', front0: frontName() };
  const done = (o) => {
    Object.assign(out, o);
    out.front1 = frontName();
    return JSON.stringify(out);
  };
  if (mode !== 'check' && mode !== 'send') return done({ step: 'BAD_MODE' });
  if (!names.length || names.some((x) => !x)) return done({ step: 'NO_FILES' });
  if (new Set(names.map(nfc)).size !== names.length) return done({ step: 'DUPLICATE_FILES' });
  out.n = names.length;
  let p;
  try {
    const k = kakaoProcess();
    if (k.err) return done(Object.assign({ step: k.err }, k));
    p = k.p;
  } catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  const hasBox = (x) => { const b = chatBox(x); return !!b && b.desc === '메시지 입력'; };
  const w = appWindows(p).find((x) => winTitle(x) === title && hasBox(x)) || null;
  if (!w) return done({ step: 'WINDOW_NOT_OPEN', title });
  if (sheetsOf(w).length) return done({ step: 'SHEET_ALREADY_OPEN' });
  const btn = axKids(w, 'AXButton').find((b) => String(axStr(b, 'AXHelp') || '').indexOf('파일전송') === 0);
  if (!btn) return done({ step: 'NO_FILE_BUTTON' });

  const sheetNow = () => sheetsOf(w)[0] || null;
  const buttonNames = (el) => axKids(el, 'AXButton').map(axName);
  // 시트의 단추는 시트 바로 아래나 그 첫 묶음 안에 있다
  const sheetButton = (sh, name) => buttonNamed(sh, name) || (axKids(sh)[0] ? buttonNamed(axKids(sh)[0], name) : null);
  // 포기할 때: 열려 있거나 뒤늦게 뜨는 시트를 「취소」로 닫는다(wait초까지 기다려 본다). 시트를 남기면 그 방의 다음 보내기가 막히고 사용자 화면에 남는다
  // (2026-12-08 10:50 — 숨겼다 보인 직후 시트가 5초 늦게 떠서, 먼저 포기한 스크립트가 시트를 열어 둔 채 끝났다).
  // 「취소」가 없는 시트(묶어보내기 안내)는 건드리지 않는다.
  const cancelLate = (wait) => {
    for (let i = 0; i < wait / 0.25; i++) {
      const sh = sheetNow();
      if (sh) {
        const cancel = sheetButton(sh, '취소');
        if (cancel) { axPress(cancel); delay(0.5); if (!sheetNow()) return 'CANCELLED'; }
        return 'SHEET_LEFT';
      }
      delay(0.25);
    }
    return 'NO_SHEET';
  };

  let phase = 'panel';
  let sendPressed = false;
  try {
    // 카톡은 AXPress에 오류를 내도 실제로는 누른다 — 눌렸는지는 시트가 뜨는지로 본다. 숨겼다 보인 직후에는 시트가 5초쯤 늦게 떴다
    const pressCode = axPress(btn);
    if (pressCode !== 0) out.pressErr = 'AX ' + pressCode;
    const panel = waitFor(sheetNow, 240, 0.05);
    if (!panel) return done({ step: 'NO_OPEN_PANEL', lateSheet: cancelLate(3) });
    const sg = axKids(panel)[0];
    if (!sg) return done({ step: 'NO_OPEN_PANEL', lateSheet: cancelLate(3) });
    const cancelPanel = () => { const c = buttonNamed(sg, '취소'); if (c) axPress(c); };

    phase = 'folder';
    // 지금 폴더: 이름이 「위치」로 시작하는 고르기 단추의 값(이름이 딸린 글자칸에 있으면 그 글자칸으로 찾는다)
    const where = () => {
      const pops = axKids(sg, 'AXPopUpButton');
      const label = (b) => { const t = axEl(b, 'AXTitleUIElement'); return axName(b) || (t ? String(axStr(t, 'AXValue') || '') : ''); };
      const pop = pops.find((b) => label(b).indexOf('위치') === 0);
      return pop ? axStr(pop, 'AXValue') : null;
    };
    out.where0 = where();
    if (out.where0 !== '다운로드') {
      const side = findRole(sg, 'AXOutline', '사이드바', 3);
      const dl = side && axArr(side, 'AXRows').find((r) => rowName(r).split('|').indexOf('다운로드') >= 0);
      if (!dl) { cancelPanel(); return done({ step: 'NO_DOWNLOADS_IN_SIDEBAR' }); }
      axSet(dl, 'AXSelected', true);
      if (!waitFor(() => where() === '다운로드', 12)) { cancelPanel(); return done({ step: 'CANNOT_GO_DOWNLOADS', where: where() }); }
    }

    phase = 'file';
    // 확장자를 숨기는 설정이면 이름이 확장자 없이 보인다 — 둘 다 맞춰 본다
    const sameAs = (name) => { const bare = name.replace(/\.[^.]+$/, ''); return (v) => nfc(v) === nfc(name) || nfc(v) === nfc(bare); };
    const sames = names.map(sameAs);
    const pressOpen = () => {
      const openBtn = buttonNamed(sg, '열기');
      if (!openBtn || !waitFor(() => axVal(openBtn, 'AXEnabled') === true, 12)) { cancelPanel(); return done({ step: 'NOT_SELECTED' }); }
      if (userActed()) { cancelPanel(); return done({ step: 'USER_ACTED', at: 'open' }); }
      axPress(openBtn);
      return null;
    };
    const browser = findRole(sg, 'AXBrowser', null, 3);
    const list = browser ? null : findRole(sg, 'AXOutline', '목록 보기', 4);
    if (browser) {
      // 계층 보기: 열마다 항목(이름 글칸을 가진 묶음)이 있다 — 이름으로 찾은 뒤 골라서 「열기」를 누른다
      out.view = 'column';
      // 목록이 다 그려질 때까지 이름이 모두 보이기를 기다린다
      const shown = waitFor(() => { const c = columnItems(panel) || []; return sames.every((s) => c.some(([, , nm]) => s(nm))) ? true : null; }, 12);
      if (!shown) { cancelPanel(); return done({ step: 'FILE_NOT_IN_LIST' }); }
      // 항목의 AXOpen(더블클릭)은 먹지 않을 때가 있다(2026-11-23 1:1 방에 mp4: 같은 AXOpen이 18번 중 14번 안 됨, 확인 시트가 안 떠 NO_CONFIRM_SHEET).
      // 사람처럼 항목을 고른 뒤 「열기」 단추를 누른다.
      const pick = axSelectInColumns(panel, sames);
      out.selected = pick.selected;
      if (pick.err) { cancelPanel(); return done(Object.assign({ step: pick.err }, pick)); }
      if (pick.selected !== names.length) { cancelPanel(); return done({ step: 'NOT_ALL_SELECTED' }); }
      const stopped = pressOpen();
      if (stopped) return stopped;
    } else if (list) {
      out.view = 'list';
      // 목록이 다 그려질 때까지 이름이 모두 보이기를 기다린다
      const shown = waitFor(() => { const c = axListRows(panel); return c.cands && sames.every((s) => c.cands.some(([, , nm]) => s(nm))) ? true : null; }, 12);
      if (!shown) { cancelPanel(); return done({ step: 'FILE_NOT_IN_LIST' }); }
      // 줄 선택이 한 번에 안 먹을 때가 있다(2026-10-24 실측) — 3번까지 다시 고른다
      const pick = waitFor(() => { const r = axSelectRows(panel, sames); delay(0.3); return r.err || r.selected === names.length ? r : null; }, 3, 0.2);
      out.selected = pick ? pick.selected : 0;
      if (!pick) { cancelPanel(); return done({ step: 'NOT_ALL_SELECTED' }); }
      if (pick.err) { cancelPanel(); return done(Object.assign({ step: pick.err }, pick)); }
      const stopped = pressOpen();
      if (stopped) return stopped;
    } else {
      // 아이콘 보기·갤러리 보기는 아직 다루지 않는다 — 보기 방식을 바꾸지 않고 멈춘다
      cancelPanel();
      return done({ step: 'NO_FILE_VIEW' });
    }

    phase = 'confirm';
    const want = names.length + '개 전송';
    // 확인 시트: 「N개 전송」 단추가 있거나, 「취소」는 있고 「열기」와 폴더 고르기 단추가 없는 시트(열기 시트가 아닌 것)
    const confirm = waitFor(() => {
      const sh = sheetNow();
      if (!sh) return null;
      const b = buttonNames(sh);
      const first = axKids(sh)[0];
      return b.indexOf(want) >= 0 || (b.indexOf('취소') >= 0 && b.indexOf('열기') < 0 && !(first && axKids(first, 'AXPopUpButton').length)) ? b : null;
    }, 40, 0.15);
    if (!confirm) { cancelPanel(); return done({ step: 'NO_CONFIRM_SHEET' }); }
    out.sheetButtons = confirm;
    const sheet = sheetNow();
    if (mode === 'check' || confirm.indexOf(want) < 0 || userActed()) {
      const acted = mode !== 'check' && confirm.indexOf(want) >= 0;
      axPress(buttonNamed(sheet, '취소'));
      delay(0.5);
      const closed = !sheetNow();
      if (acted) return done({ step: 'USER_ACTED', at: 'confirm', sheetClosed: closed });
      return done({ ok: confirm.indexOf(want) >= 0 && closed, step: confirm.indexOf(want) >= 0 ? 'CHECK_OK' : 'COUNT_MISMATCH', sheetClosed: closed });
    }
    sendPressed = true;
    axPress(buttonNamed(sheet, want)); // 카톡은 AXPress에 오류를 돌려줘도 실제로 보낸다 — 나갔는지는 부른 쪽이 DB로 확인한다
    if (names.length > 1) {
      // 사진 여러 장이면 「묶어보내기」 안내 시트(단추 「확인」 하나)가 뜰 때가 있다 — 「확인」
      for (let i = 0; i < 8; i++) {
        delay(0.25);
        const sh = sheetNow();
        if (!sh) continue;
        const b = buttonNames(sh);
        if (b.length === 1 && b[0] === '확인') {
          out.bundleSheet = axKids(sh, 'AXStaticText').map((x) => axStr(x, 'AXValue')).slice(0, 2);
          axPress(buttonNamed(sh, '확인'));
          out.bundleConfirmed = true;
          break;
        }
      }
    }
    out.hid = hideSent(p.pid, () => !sheetNow());
    delay(0.5);
    return done({ ok: true, step: 'PRESSED', sheetClosed: !sheetNow() });
  } catch (e) {
    // 전송 단추를 누른 뒤에는 시트를 건드리지 않는다(닫히는 중인 확인 시트의 「취소」를 누르면 보낸 것이 취소될 수 있다)
    return done({ step: 'AX_ERROR', phase, err: String(e).slice(0, 200), lateSheet: sendPressed ? 'SEND_PRESSED' : cancelLate(phase === 'panel' ? 8 : 2) });
  }
}
