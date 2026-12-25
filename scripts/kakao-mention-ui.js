// 열린 카카오톡 채팅 창 입력칸에 진짜 멘션 칩을 만들고 글을 이어 붙인다. 붙여 넣은 「@이름」 글자는 멘션이 안 된다.
// 사용: osascript -l JavaScript kakao-mention-ui.js <창 제목> <글 파일> <set|send> <이름1> [이름2 ...]
//  set  : 칩과 글을 넣고 그대로 둔다(보내지 않는다) — 끝나면 kakao-send-ui.js clear로 비운다
//  send : 칩과 글을 넣고 「전송」 버튼을 누른다
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
// 순서(이름마다): 입력칸 초점 → Shift+2 키 이벤트를 카톡 PID에만 보내 「@」(CGEventPostToPid — 창을 앞으로 올리지 않는다)
//   → 고르기 창(입력칸 위 두 번째 표) 기다림 → 이름을 AXSelectedText로 넣어 목록을 거른다(입력기를 거치지 않아 한글도 그대로)
//   → 이름이 똑같은 줄이 정확히 1개일 때만 그 줄을 선택 → Return 직전에 고르기 창을 새로 읽어 같은 줄이 여전히 하나이고
//     선택돼 있는지, 입력칸에 그 이름이 남아 있는지 다시 본다 → Return → 입력칸의 칩 문자(U+FFFC) 수가 늘었는지 확인.
//   Return 직전 재확인은 실제 사고에서 나왔다: 「@이름」 글자만 나갔고, 고르기 창이 다시 걸러지는 사이 Return이 입력칸에 들어간 것으로 보인다.
// PID로 보낸 키는 그 앱의 주 창(AXMain)으로 간다. 입력칸 초점만 주면 「@」가 다른 방 입력칸에 들어간다(2026-10-31 실측) —
// 그래서 키를 보내기 전에 대상 창을 AXMain으로 만들고(카톡을 앞으로 띄우지 않는다), 주 창이 아니면 WINDOW_NOT_MAIN으로 멈춘다.
// 칩 뒤에는 카톡이 빈칸 하나를 붙인다. 이름을 다 넣으면 글을 AXSelectedText로 이어 붙인다(값을 통째로 바꾸면 칩이 지워진다).
// 실패하면 입력칸을 비우고(처음에 비어 있던 칸이라 남은 것은 이 스크립트가 넣은 것) 멈춘다.
// 다른 앱을 활성화하지 않는다(예전 판은 끝날 때 쓰던 앱의 frontmost를 다시 켰다 — 카톡이 앞으로 오지 않으므로 필요 없고, 창 순서를 바꾼다).
// 사용자가 이 카톡을 쓰는 중에 빌려 쓰는 동안에는 키·전송 전마다 사용자가 키나 마우스를 눌렀는지 본다(kakao-ax.js userActed) —
// 멘션은 대상 창을 주 창으로 두는데, 카톡이 맨 앞 앱이면 그 창이 키를 받아 치던 글이 우리 글에 섞일 수 있다.
// 출력: 한 줄 JSON {ok, step, value?, returned, ...}. returned는 실제로 보낸 Return 수 — 0이 아닌데 실패했으면
// 글이 새어 나갔을 수 있으니 DB에서 내 새 글을 확인한다(kakao-send.py가 LEAKED로 알린다). 전송 성공 판정은 DB attachment.mentions.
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

const CHIP = '\uFFFC';

function run(argv) {
  const [title, file, mode] = argv;
  const names = argv.slice(3);
  const out = { ok: false, step: '', names, returned: 0 };
  const done = (o) => JSON.stringify(Object.assign(out, o));
  if (mode !== 'set' && mode !== 'send') return done({ step: 'BAD_MODE' });
  if (!names.length) return done({ step: 'NO_NAMES' });
  const msg = ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(file, $.NSUTF8StringEncoding, null));
  if (typeof msg !== 'string') return done({ step: 'FILE_READ' });
  loadAx();

  let p;
  try {
    const k = kakaoProcess();
    if (k.err) return done(Object.assign({ step: k.err }, k));
    p = k.p;
  } catch (e) { return done({ step: 'AX_ERROR', err: String(e).slice(0, 200) }); }
  const w = appWindows(p).find((x) => winTitle(x) === title) || null;
  if (!w) return done({ step: 'WINDOW_NOT_OPEN', title });
  const found = chatBox(w);
  if (!found) return done({ step: 'NO_INPUT_BOX' });
  const box = found.el;
  const first = boxText(box);
  if (first === null) return done({ step: 'AX_ERROR', err: '입력칸 값을 못 읽음' });
  if (first.length) return done({ step: 'BOX_NOT_EMPTY', len: first.length });
  const val = () => mustText(box);

  // 고르기 창: 표가 든 스크롤 영역 중 첫 번째(대화 기록)를 뺀 것
  const picker = () => {
    for (const sa of axKids(w, 'AXScrollArea').slice(1)) { const tb = axKids(sa, 'AXTable')[0]; if (tb) return tb; }
    return null;
  };
  const rowName = (r) => { const cell = axKids(r)[0]; const st = cell ? axKids(cell, 'AXStaticText')[0] : null; return st ? String(axStr(st, 'AXValue')) : ''; };
  const chips = () => val().split(CHIP).length - 1;
  const key = (code, shift) => {
    for (const down of [true, false]) {
      const ev = $.CGEventCreateKeyboardEvent($(), code, down);
      if (shift) $.CGEventSetFlags(ev, $.kCGEventFlagMaskShift);
      $.CGEventPostToPid(p.pid, ev);
    }
  };

  const fail = (o) => { axSet(box, 'AXValue', ''); const left = boxText(box); out.cleared = left === null ? null : left === ''; return done(o); };

  // 이미 주 창이면 AXMain을 다시 넣지 않는다 — 뒤에 있는 앱에서 또 넣으면 그 창이 앞 앱 창 위로 올라올 수 있다(references/onscreen-keyboard.md)
  const makeMain = () => {
    if (isMainWin(w)) return true;
    axSet(w, 'AXMain', true);
    for (let i = 0; i < 8 && !isMainWin(w); i++) delay(0.15);
    return isMainWin(w);
  };
  const namedRows = (rows, name) => { const hits = []; for (let j = 0; j < rows.length; j++) if (rowName(rows[j]) === name) hits.push(j); return hits; };

  try {
    axSet(box, 'AXFocused', true); delay(0.3);
    for (let k = 0; k < names.length; k++) {
      const name = names[k];
      if (!makeMain()) return fail({ step: 'WINDOW_NOT_MAIN', name, k });
      axSet(box, 'AXFocused', true); delay(0.2);
      const before = chips();
      const qAt = waitImeQuiet();
      if (!qAt.ok) return fail({ step: 'IME_BUSY', at: 'at-key', why: qAt.why, name, k });
      // 조합 기다림 뒤에 본다 — 기다리는 동안 사용자가 카톡에 치거나 창을 옮겨도 키를 보내지 않는다
      if (userActed()) return fail({ step: 'USER_ACTED', at: 'at-key', name, k });
      if (!isMainWin(w)) return fail({ step: 'WINDOW_NOT_MAIN', at: 'at-key', name, k });
      if (chips() !== before) return fail({ step: 'BOX_CHANGED_BEFORE_KEY', name, k });
      key(19, true);  // 키 코드 19 = 숫자 2, Shift와 함께 = @
      let tb = null;
      for (let i = 0; i < 20 && !tb; i++) { delay(0.15); tb = picker(); }
      if (!tb) return fail({ step: 'PICKER_NOT_SHOWN', name, k });
      axSet(box, 'AXSelectedText', name);
      // 사람이 많은 방은 거르는 데 시간이 걸린다 — 이름이 똑같은 줄이 생기고 목록 크기가 멈출 때까지 최대 약 3초
      let hits = [], rows = [], last = -1;
      for (let i = 0; i < 15; i++) {
        delay(0.2);
        tb = picker();
        if (!tb) break;
        const read = axList(tb, 'AXRows');
        if (!read) { rows = []; hits = []; last = -1; continue; }
        rows = read;
        hits = namedRows(rows, name);
        if (hits.length && rows.length === last) break;
        last = rows.length;
      }
      if (!tb) return fail({ step: 'PICKER_CLOSED', name, k });
      if (hits.length !== 1) {
        return fail({ step: hits.length ? 'MENTION_AMBIGUOUS' : 'MENTION_NOT_FOUND', name, k, same: hits.length, rows: rows.length });
      }
      axSet(rows[hits[0]], 'AXSelected', true);
      delay(0.25);
      if (axVal(rows[hits[0]], 'AXSelected') !== true) return fail({ step: 'ROW_NOT_SELECTED', name, k });
      // 조합 기다림은 아래 확인들 앞에서 한다 — 기다리는 동안 고르기 창·입력칸이 바뀔 수 있다
      const qRet = waitImeQuiet();
      if (!qRet.ok) return fail({ step: 'IME_BUSY', at: 'return', why: qRet.why, name, k });
      // 고르기 창 없이 Return이면 글이 그대로 나간다
      const tb2 = picker();
      if (!tb2) return fail({ step: 'PICKER_CLOSED_BEFORE_RETURN', name, k });
      const rows2 = axList(tb2, 'AXRows');
      if (!rows2) return fail({ step: 'ROWS_UNREADABLE_BEFORE_RETURN', name, k });
      const same = namedRows(rows2, name);
      if (same.length !== 1) return fail({ step: 'ROW_CHANGED_BEFORE_RETURN', name, k, same: same.length, rows: rows2.length });
      if (axVal(rows2[same[0]], 'AXSelected') !== true) return fail({ step: 'ROW_NOT_SELECTED_BEFORE_RETURN', name, k });
      if (val().indexOf(name) < 0) return fail({ step: 'BOX_CHANGED_BEFORE_RETURN', name, k });
      if (userActed()) return fail({ step: 'USER_ACTED', at: 'return', name, k });
      out.returned += 1;
      key(36, false);  // 키 코드 36 = Return
      let ok = false;
      for (let i = 0; i < 10 && !ok; i++) { delay(0.15); ok = chips() === before + 1; }
      if (!ok) return fail({ step: 'CHIP_NOT_MADE', name, k });
    }
    if (msg.length) {
      axSet(box, 'AXSelectedText', msg);
      delay(0.4);
    }
    const v = val();
    out.value = v;
    out.chips = chips();
    if (out.chips !== names.length || !v.endsWith(msg.replace(/\r\n?/g, '\n'))) return fail({ step: 'VALUE_MISMATCH' });
    if (mode === 'set') return done({ ok: true, step: 'SET_ONLY' });
    const sendBtn = buttonNamed(w, '전송');
    if (!sendBtn) return fail({ step: 'NO_SEND_BUTTON' });
    if (userActed()) return fail({ step: 'USER_ACTED', at: 'send' });
    // 카톡은 AXPress에 오류를 돌려줘도 실제로 보낸다 — 나갔는지는 부른 쪽이 DB로 확인한다
    const recheck = () => (userActed() ? 'USER_ACTED' : val() !== v || chips() !== names.length ? 'BOX_CHANGED_BEFORE_SEND' : '');
    const press = pressWhenEnabled(sendBtn, 3, true, recheck);
    out.waitMs = press.waitMs;
    if (press.ime) out.imeWaitMs = press.ime.waitMs;
    if (!press.pressed && press.recheck) return fail({ step: press.recheck, at: 'send' });
    if (!press.pressed && press.ime) return fail({ step: 'IME_BUSY', at: 'send', why: press.ime.why });
    if (!press.pressed) return fail({ step: 'SEND_BUTTON_OFF' });
    out.hid = hideSent(p.pid, () => boxText(box) === '');
    delay(1);
    const after = boxText(box);
    if (after !== null) out.boxAfter = after.length;
    return done({ ok: true, step: 'PRESSED' });
  } catch (e) {
    return fail({ step: 'AX_ERROR', err: String(e).slice(0, 200) });
  }
}
