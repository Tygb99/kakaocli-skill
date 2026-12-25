// 누름 기록기 — 사용자가 마우스 왼쪽 단추를 누를 때마다 「그 자리가 손쉬운 사용 화면 키보드 판 위였나」를 상태 파일에 적는다.
// 화면 키보드로 글자를 치는 맥에서 설정(osk)을 켰을 때만 필요하다. 보통 키보드를 쓰면 띄우지 않는다.
// 왜: 뒤에 있는 앱이 창을 앞으로 내면(새 창·시트·숨겼다 보이기), 사용자의 마지막 누름이 화면 키보드 판 위였을 때는 그 창이 보던 창
//     위로 가고, 보통 창이었을 때는 바로 아래까지만 간다(references/onscreen-keyboard.md, 2026-12-08 실측). 지난 누름이 어디였는지는 나중에 물어볼 길이
//     없어서, 누를 때 적어 둔다. kakao_click.py가 이 파일을 읽어 kakao-send.py가 창을 열어도 되는 때를 정한다.
// 하는 일: 0.05초마다 「마지막 왼쪽 누름 뒤 지난 초」만 본다. 값이 줄었으면(새 누름) 그때 포인터 자리와 화면 키보드 판 자리를 읽어 적는다.
//          1초마다 살아 있다는 표시(beat)와 판 자리를 다시 적는다.
// 안 하는 일: 창을 띄우지 않는다. 키 내용·창 제목·화면을 읽지 않는다(판 자리와 맨 위 창의 주인 이름·층만). 입력을 만들지 않는다.
//             이벤트 탭을 쓰지 않아 권한 창이 뜨지 않는다.
// 화면 키보드 판: AssistiveControl이 가진 층 101, 폭 300 이상인 창(2026-12-08 시험용 창 134번이 이 규칙으로 모두 맞았다).
//                같은 프로그램이 화면 전체를 덮는 창(층 2996·2997)도 갖고 있어 층을 가려 본다.
// 상태 파일(JSON, 환경변수 KAKAO_CLICK_STATE, 기본 ~/.cache/kakaocli-skill/last-click.json):
//   {"v":1, "pid":…, "start":<켠 때>, "beat":<방금>, "panels":[[x,y,w,h],…],
//    "click":{"t":<누른 때>, "osk":<판 위였나>, "dock":<Dock 위였나>, "top":"<그 자리 맨 위 창의 주인>", "layer":<그 창의 층>} | null}
//   Dock을 누른 뒤에도 뒤 앱의 창이 맨 앞 앱 창 위에 놓였다(2026-12-08 — Dock 아이콘을 누른 14초 뒤 숨긴 앱을 보이자 창 5개가 위로, 1번).
//   스크린샷 도구의 판(층 24)을 누른 뒤에도 위로 갔다(1번). 누른 자리의 맨 위 창이 다른 앱의 투명 덮개(층 25)나 알림 센터(층 23)였던
//   누름은 보통 창 누름과 같았다(누름이 그 아래 창으로 간다). 그래서 맨 위 창이 아니라 「그 누름을 받는 창」을 본다: 접근성으로 그 자리의
//   요소를 물어(읽기만 한다) 그 앱이 그 자리에 가진 창의 층이 0이 아니면 "panel": true, 받는 앱 이름은 "recv". 접근성 권한이 없으면 이 두 칸은 비운다.
//   click이 null이면 켠 뒤 아직 누름을 보지 못했거나(그 전 누름은 모른다) 창 목록이 안 보여 판정하지 못했다("blind": true).
// 창 목록이 안 보이는 때: launchd가 이 실행 파일을 바로 띄우면 창 목록에 창 주인 이름이 없어 판을 못 알아본다(2026-12-08 macOS 27 실측 —
//   모든 누름이 「판 아님」으로 적혔다). 화면을 볼 권한이 있는 프로그램(터미널, 권한을 받은 node 등)의 자식으로 띄운다. 안 보이는 동안에는
//   틀린 기록을 남기지 않게 누름을 적지 않는다 — kakao_click.py는 그때 짐작으로만 판정한다.
// 기록(JSON 줄, 상태 파일과 같은 이름의 .log, 2MB를 넘으면 .log.1로 한 번 넘긴다): 누름마다 t·osk·top·layer·key(마지막 키 누름 뒤 초)·
//   lag(처음 보였을 때 그 누름이 이미 몇 초 전 것이었나). 머물러 누르기(포인터를 멈추면 눌리는 손쉬운 사용 기능)로 누르는 맥에서는
//   누름이 포인터가 멈춘 시각을 달고 나타나 lag가 머무는 시간만큼 나온다(2026-12-08 실측 0.50~0.55초, 0.01초 간격으로 재도 같음).
//   그동안 포인터는 움직이지 않았으므로 알아챈 때 읽은 자리가 누른 자리다.
// 빌드: swiftc -O kakao-click-watch.swift -o ~/.cache/kakaocli-skill/kakao-click-watch
// 실행: 로그인할 때 뜨게 LaunchAgent로 건다(references/onscreen-keyboard.md). 같은 상태 파일로 이미 하나 돌고 있으면 바로 끝난다(종료 코드 0).
import ApplicationServices
import CoreGraphics
import Foundation

let env = ProcessInfo.processInfo.environment
let statePath = NSString(string: env["KAKAO_CLICK_STATE"].flatMap { $0.isEmpty ? nil : $0 } ?? "~/.cache/kakaocli-skill/last-click.json").expandingTildeInPath
let logPath = NSString(string: statePath).deletingPathExtension + ".log"
let pollSec = 0.05
let beatSec = 1.0
let logMax: UInt64 = 2_000_000
let sameClick = 0.6

try? FileManager.default.createDirectory(atPath: NSString(string: statePath).deletingLastPathComponent, withIntermediateDirectories: true)
let lockFd = open(statePath + ".lock", O_CREAT | O_RDWR, 0o644)
guard lockFd >= 0, flock(lockFd, LOCK_EX | LOCK_NB) == 0 else {
  print("ALREADY_RUNNING \(statePath)")
  exit(0)
}

func since(_ type: CGEventType) -> Double { CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: type) }

struct Win {
  let pid: Int
  let owner: String
  let layer: Int
  let rect: CGRect
  let alpha: Double
  var isPanel: Bool { layer == 101 && rect.width >= 300 && owner.hasPrefix("Assistive") }
}

func windows() -> [Win] {
  let raw = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
  return raw.map { w in
    let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
    let num = { (k: String) in (b[k] as? Double) ?? 0 }
    return Win(pid: w[kCGWindowOwnerPID as String] as? Int ?? -1, owner: w[kCGWindowOwnerName as String] as? String ?? "?",
               layer: w[kCGWindowLayer as String] as? Int ?? 0,
               rect: CGRect(x: num("X"), y: num("Y"), width: num("Width"), height: num("Height")),
               alpha: w[kCGWindowAlpha as String] as? Double ?? 1)
  }
}

func panelRects(_ ws: [Win]) -> [[Double]] {
  ws.filter { $0.isPanel }.map { [Double($0.rect.minX), Double($0.rect.minY), Double($0.rect.width), Double($0.rect.height)] }
}

func canSee(_ ws: [Win]) -> Bool { ws.contains { $0.owner != "?" } }

let axSystem = AXUIElementCreateSystemWide()
AXUIElementSetMessagingTimeout(axSystem, 0.3)

func receiverPid(at point: CGPoint) -> Int? {
  guard AXIsProcessTrusted() else { return nil }
  var element: AXUIElement?
  guard AXUIElementCopyElementAtPosition(axSystem, Float(point.x), Float(point.y), &element) == .success, let found = element else { return nil }
  var pid: pid_t = 0
  guard AXUIElementGetPid(found, &pid) == .success else { return nil }
  return Int(pid)
}

let started = Date().timeIntervalSince1970
var click: [String: Any]? = nil
var panels: [[Double]] = []
var blind = false

func writeState() {
  // 이 무한 루프에는 앱의 이벤트 루프가 없다. 매번 JSON 작성기와 버퍼를 비운다.
  autoreleasepool {
    let state: [String: Any] = ["v": 1, "pid": Int(ProcessInfo.processInfo.processIdentifier), "start": started, "blind": blind,
                                "beat": Date().timeIntervalSince1970, "panels": panels, "click": click ?? NSNull()]
    guard let data = try? JSONSerialization.data(withJSONObject: state) else { return }
    try? data.write(to: URL(fileURLWithPath: statePath), options: .atomic)
  }
}

func appendLog(_ rec: [String: Any]) {
  guard let data = try? JSONSerialization.data(withJSONObject: rec) else { return }
  let fm = FileManager.default
  if let size = (try? fm.attributesOfItem(atPath: logPath))?[.size] as? UInt64, size > logMax {
    try? fm.removeItem(atPath: logPath + ".1")
    try? fm.moveItem(atPath: logPath, toPath: logPath + ".1")
  }
  if !fm.fileExists(atPath: logPath) { fm.createFile(atPath: logPath, contents: nil) }
  guard let fh = FileHandle(forWritingAtPath: logPath) else { return }
  fh.seekToEndOfFile()
  fh.write(data)
  fh.write("\n".data(using: .utf8)!)
  try? fh.close()
}

// 다시 켰을 때: 앞 기록의 누름이 지금도 마지막 누름이면 이어 쓴다(그사이 새 누름이 없었다는 뜻이다).
var lastIdle = since(.leftMouseDown)
if let data = FileManager.default.contents(atPath: statePath),
   let old = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
   let oldClick = old["click"] as? [String: Any], let t = oldClick["t"] as? Double,
   abs((started - lastIdle) - t) <= sameClick {
  click = oldClick
}
let firstLook = windows()
panels = panelRects(firstLook)
blind = !canSee(firstLook)
if blind { click = nil }
writeState()
print("START pid=\(ProcessInfo.processInfo.processIdentifier) state=\(statePath)\(blind ? " BLIND(창 주인 이름이 안 보인다 — 화면을 볼 권한이 있는 프로그램의 자식으로 띄울 것)" : "")")
fflush(stdout)

var lastBeat = Date()
while true {
  let idle = since(.leftMouseDown)
  if idle < lastIdle - 0.02 {
    let now = Date().timeIntervalSince1970
    let point = CGEvent(source: nil)?.location ?? .zero
    let ws = windows()
    panels = panelRects(ws)
    blind = !canSee(ws)
    let onPanel = ws.contains { $0.isPanel && $0.rect.contains(point) }
    // 그 자리에서 맨 위에 보이는 창(화면 전체를 덮는 투명 덮개는 뺀다) — 판정에는 쓰지 않고 기록에만 남긴다
    let top = ws.first { $0.rect.contains(point) && $0.alpha > 0 && !($0.layer > 1000) }
    let t = (now - idle) * 1000
    let onDock = top.map { $0.owner == "Dock" && $0.layer != 0 } ?? false
    var rec: [String: Any] = ["t": t.rounded() / 1000, "osk": onPanel, "dock": onDock, "top": top?.owner ?? "?", "layer": top?.layer ?? -1]
    if let receiver = receiverPid(at: point), let hit = ws.first(where: { $0.pid == receiver && $0.rect.contains(point) }) {
      rec["panel"] = hit.layer != 0
      rec["recv"] = hit.owner
    }
    click = blind ? nil : rec
    writeState()
    lastBeat = Date()
    rec["key"] = (since(.keyDown) * 10).rounded() / 10
    rec["lag"] = (idle * 100).rounded() / 100
    if blind { rec["blind"] = true }
    autoreleasepool { appendLog(rec) }
  }
  lastIdle = idle
  if Date().timeIntervalSince(lastBeat) >= beatSec {
    let ws = windows()
    panels = panelRects(ws)
    blind = !canSee(ws)
    writeState()
    lastBeat = Date()
  }
  Thread.sleep(forTimeInterval: pollSec)
}
