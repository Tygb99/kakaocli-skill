// 카톡 채팅 창(이미 열린 창)에 글을 넣고 전송한다. 사용자의 마우스·키보드를 쓰지 않는다(접근성으로 값 넣기·단추 누르기만 — kakao-ax.js).
// 창·입력칸·버튼 이름(KakaoTalk, 메시지 입력, 전송)은 한국어 UI에서 확인한 값이다.
// 사용: osascript -l JavaScript kakao-send-ui.js <창 제목> <글 파일> <set|send|clear>
//  set   : 입력칸이 비어 있을 때만 글을 넣고 그대로 둔다(확인용)
//  send  : 입력칸이 비어 있을 때만 글을 넣고 전송 버튼을 누른다
//  clear : 입력칸에 이 글(또는 넣다 만 이 글의 일부)이 있을 때만 비운다(사용자가 치던 글은 건드리지 않음).
//          지운 뒤 다시 읽어 0자가 될 때까지 최대 4번 지운다.
// 시험용: 환경변수 KAKAO_FAULT=partial 이면 글을 넣은 뒤 일부러 앞 14자만 남겨 「넣는 도중 실패」를 만든다(뒷정리 시험용).
// 출력: 한 줄 JSON {ok, step, ...}
// 대상 앱: 환경변수 KAKAO_BUNDLE_ID(기본 com.kakao.KakaoTalkMac), KAKAO_PID(있으면 그 PID 하나만, 번들 ID가 다르면 멈춤).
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

// 같은 앱의 다른 방에서만 키·클릭 휴지 대신 현재 조합을 본다. 앞 방 글 자체는 읽지 않는다.
function textBeforePress(p, target, unchanged) {
  const start = Date.now();
  const deadline = start + Math.min(1000, Number(envGet('KAKAO_IME_WAIT') || 90) * 1000);
  const result = (why, recheck) => ({ ok: !why && !recheck, why, recheck, waitMs: Date.now() - start });
  let checkedBackground = false;
  while (true) {
    if (!unchanged()) return result('', 'BOX_CHANGED_BEFORE_SEND');
    if (envGet('KAKAO_IME_GATE') === '0') return result('');
    if (!appIsFront(p.pid)) {
      if (checkedBackground) return result('');
      const q = waitImeQuiet();
      if (!q.ok) return q;
      checkedBackground = true;
      continue;
    }
    checkedBackground = false;
    const front = focusedWindow(p);
    if (!front || axSame(front, target)) return result('', 'USER_IN_ROOM');
    const el = axEl(p.app, 'AXFocusedUIElement');
    const recent = imeBlocker(true);
    const range = el && axNumbers(el, 'AXTextInputMarkedRange', 4, 2);
    if (!recent && !(range && range[1] > 0)) return result('');
    const left = deadline - Date.now();
    // 같은 앱의 짧은 보호에는 IME_BUSY 재시도(최대 네 번)를 적용하지 않는다.
    if (left <= 0) return { ...result(''), timedOut: true };
    delay(Math.min(20, left) / 1000);
  }
}

function run(argv) {
  const [title, file, mode] = argv;
  let phase = 'start';
  try {
    loadAx();
    const k = kakaoProcess();
    if (k.err) return JSON.stringify(Object.assign({ ok: false, step: k.err }, k));
    const p = k.p;
    const msg = ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(file, $.NSUTF8StringEncoding, null));
    if (typeof msg !== 'string' || !msg.length) return JSON.stringify({ ok: false, step: 'FILE_READ', file });
    const norm = (s) => (s || '').replace(/\r\n?/g, '\n');
    // 지우기가 한 번에 안 먹을 때가 있다(긴 글 일부만 읽힌 뒤 글이 입력칸에 남음) — 지운 뒤 다시 읽어 0자가 될 때까지 최대 4번
    const wipe = (box) => {
      for (let i = 0; i < 4; i++) {
        const cur = boxText(box);
        if (cur === null) return -1;
        if (!cur.length) return 0;
        axSet(box, 'AXValue', '');
        delay(0.4);
      }
      const left = boxText(box);
      return left === null ? -1 : left.length;
    };
    // 넣은 글과 글자까지 같을 때만 비운다 — 사용자가 그 방 창으로 와 있을 때. 그사이 친 글자가 하나라도 섞였으면 그대로 둔다
    const takeBack = (box) => {
      for (let i = 0; i < 4 && boxText(box) === norm(msg); i++) { axSet(box, 'AXValue', ''); delay(0.1); }
      const left = boxText(box);
      return left === null ? -1 : left.length;
    };
    // 우리가 넣은 글: 원고와 같거나, 넣는 도중 실패해 원고 앞부분만 남은 것 — 남이 친 글은 지우지 않는다
    const ours = (cur) => cur === norm(msg) || norm(msg).startsWith(cur) || (cur.length >= 20 && cur.indexOf(norm(msg).slice(0, 20)) === 0);
    const fault = envGet('KAKAO_FAULT');
    // 같은 제목 창이 여러 개일 수 있고(같은 이름 창 2개를 실제로 겪었다), 카톡이 잠깐 접근성 응답을 안 줄 때가 있어 최대 3번 다시 찾는다.
    // 창 목록이 정상으로 읽혔는데 그 제목이 없으면 창이 닫힌 것이다 — 다시 찾지 않고 바로 돌려준다(예전엔 1초씩 쉬며 3번 찾아 약 3.5초를 썼다).
    const find = () => {
      for (let t = 0; t < 3; t++) {
        const wins = axList(p.app, 'AXWindows');
        if (wins) {
          const named = wins.filter((w) => winTitle(w) === title);
          if (!named.length) return null;
          for (const w of named) {
            const b = chatBox(w);
            if (b && b.desc === '메시지 입력') return { w, box: b.el, tries: t + 1 };
          }
        }
        delay(1);
      }
      return null;
    };
    phase = 'find';
    let f = find();
    if (!f) return JSON.stringify({ ok: false, step: 'WINDOW_NOT_OPEN', title });
    phase = 'read';
    const cur = mustText(f.box);
    if (mode === 'clear') {
      // 사용자가 치던 글을 지우지 않는다: 우리가 넣은 글과 똑같을 때만 비운다(10/14 21:2x 사고).
      if (!cur.length) return JSON.stringify({ ok: true, step: 'ALREADY_EMPTY' });
      if (!ours(cur)) return JSON.stringify({ ok: false, step: 'NOT_OURS', len: cur.length });
      phase = 'clear';
      const left = wipe(f.box);
      return JSON.stringify({ ok: left === 0, step: 'CLEARED', had: cur.length, boxLen: left });
    }
    // 보내다 만 같은 글(누른 전송이 안 먹어 칸에 남은 것)은 다시 넣지 않고 그대로 보낸다. 글자까지 같지 않은 글은 사용자가 치던 것일 수 있어 멈춘다.
    // set(연습 실행)은 끝에 칸을 비우므로 남은 글을 쓰지 않는다 — 남은 글을 지우면 다시 보낼 길이 없어진다.
    const leftover = mode === 'send' && cur.length > 0 && cur === norm(msg);
    // 칸에 있던 글은 사람이 치던 글일 수 있다 — 글자는 내지 않고 글자 수(len)만 낸다(위 NOT_OURS도 같다)
    if (cur.length && !leftover) return JSON.stringify({ ok: false, step: 'BOX_NOT_EMPTY', len: cur.length });
    phase = 'set';
    if (!leftover) {
      axSet(f.box, 'AXValue', msg);
      if (fault === 'partial') { delay(0.3); axSet(f.box, 'AXValue', msg.slice(0, 14)); }
    }
    phase = 'verify';
    // 긴 글은 값이 늦게 다 찬다 — 바로 한 번 읽고, 다르면 0.5초 간격으로 최대 4번 다시 읽는다
    let got;
    for (let i = 0; i < 5; i++) {
      delay(i ? 0.5 : 0.1);
      got = boxText(f.box);
      if (got === null) { f = find(); if (!f) return JSON.stringify({ ok: false, step: 'LOST_AFTER_SET' }); got = mustText(f.box); }
      if (got === norm(msg)) break;
    }
    if (got !== norm(msg)) {
      let i = 0;
      while (i < got.length && got[i] === msg[i]) i++;
      const left = wipe(f.box);
      return JSON.stringify({ ok: false, step: 'VALUE_MISMATCH', want: msg.length, got: got.length, at: i, wantCh: msg.charCodeAt(i), gotCh: got.charCodeAt(i), boxLen: left });
    }
    if (mode !== 'send') return JSON.stringify({ ok: true, step: 'SET_ONLY', len: msg.length, tries: f.tries });
    phase = 'press';
    const btn = buttonNamed(f.w, '전송');
    if (!btn) return JSON.stringify({ ok: false, step: 'NO_SEND_BUTTON' });
    // 카톡은 AXPress에 오류를 돌려줘도 실제로 보낸다 — 나갔는지는 부른 쪽이 DB로 확인한다
    // 사용자가 다른 앱에서 글자를 조합하는 중이면 누르지 않는다(kakao-ax.js waitImeQuiet). 못 기다렸으면 넣은 글은 칸에 둔다 —
    // 부른 쪽이 다시 부르면 남은 같은 글(leftover)을 그대로 보내고, 그만두면 clear로 비운다
    // 기다리는 동안 칸의 글이 바뀌었으면(사람이 친 글이 섞였을 수 있다) 누르지도 지우지도 않는다
    const press = pressWhenEnabled(btn, 3, true, {
      beforePress: () => textBeforePress(p, f.w, () => boxText(f.box) === norm(msg))
    });
    if (!press.pressed && press.recheck === 'USER_IN_ROOM') return JSON.stringify({ ok: false, step: 'USER_IN_ROOM', boxLen: takeBack(f.box) });
    if (!press.pressed && press.recheck) return JSON.stringify({ ok: false, step: press.recheck });
    if (!press.pressed && press.ime) return JSON.stringify({ ok: false, step: 'IME_BUSY', why: press.ime.why, imeWaitMs: press.ime.waitMs });
    if (!press.pressed) return JSON.stringify({ ok: false, step: 'SEND_BUTTON_OFF', waitMs: press.waitMs, boxLen: wipe(f.box) });
    const hid = hideSent(p.pid, () => boxText(f.box) === '');
    delay(0.5);
    const after = boxText(f.box);
    return JSON.stringify({ ok: true, step: 'PRESSED', hid, boxAfter: after === null ? -1 : after.length, waitMs: press.waitMs, imeWaitMs: press.ime.waitMs, imeTimedOut: !!press.ime.timedOut, leftover });
  } catch (e) {
    return JSON.stringify({ ok: false, step: 'AX_ERROR', phase, err: String(e) });
  }
}
