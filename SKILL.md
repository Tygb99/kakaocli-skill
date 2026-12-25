---
name: kakaocli-skill
description: "macOS kakaocli로 카카오톡 로컬 DB의 대화를 검색·조회·읽기. 톡방·오픈채팅 검색, 보낸 사람 이름 붙이기, kakaocli 인증 실패(auth·PRAGMA key), 느린 조회, 답장 대상 판정(threadId), 카톡 보내기·답장(일반 채팅)/댓글(오픈채팅)·사진·여러 파일·동영상(kakao-send.py)에 쓴다."
---

# kakaocli 인증

> **본인 책임으로 쓴다.** 카카오가 공식 지원하지 않는 방법(로컬 DB 복호화, 손쉬운 사용으로 화면 조작)이다. 결과는 사용자 본인 책임이다.
> 카톡 메시지 서버와 직접 통신하지 않는다: 읽기는 이 맥의 DB 파일만, 보내기는 진짜 카톡 앱 입력칸에 넣고 전송 단추를 누른다. LOCO 프로토콜을 흉내 내지 않으므로(알려진 정지 경험담은 그 경우다) 서버가 이 방식을 따로 알아챌 길은 사실상 없다고 본다. 남는 위험은 사람에게도 같은 스팸 기준(짧은 시간에 같은 글을 많이)이다 — 자동 반복 전송을 만들지 않는다.
> 대화에는 상대방의 개인정보가 들어 있다. 필요한 만큼만 읽고, 밖으로 옮기거나 공개할 때 주의한다.

kakaocli는 카카오톡의 암호화된 로컬 SQLite(SQLCipher)를 읽는다. 키는 **기기 UUID + 카카오 user ID**에서 유도되는데, **user ID 자동탐지가 깨져 있다.** 그걸 우회하는 게 이 문서의 전부다.

전제: macOS, 카카오톡 데스크톱 설치·로그인 상태, python3 3.9 이상. 읽기 명령은 카카오톡 창이 떠 있지 않아도 된다. 아래 `scripts/...` 명령은 이 스킬 폴더에서 실행한다.

---

## 1. 설치와 권한

```bash
brew install silver-flight-group/tap/kakaocli
```

sqlcipher를 함께 깔고 소스에서 빌드한다.

**시스템 설정 > 개인정보 보호 및 보안**에서 터미널 앱에 권한을 준다:

- **전체 디스크 접근** — 모든 명령에 필요
- **손쉬운 사용** — `send`, `inspect`, 보내기 스크립트(§8)에만 필요. 보내기는 스크립트를 띄운 프로그램에 이 권한이 있어야 한다

권한 부여는 사용자가 직접 해야 한다. 에이전트가 대신 켤 수 없다.

**설치는 여기까지다.** 화면 키보드로 글자를 치지 않으면 누름 기록 프로그램(`kakao-click-watch`)은 깔지 않는다. 맥의 손쉬운 사용 「화면 키보드」를 눌러 글자를 치는 사용자만 [references/onscreen-keyboard.md](references/onscreen-keyboard.md)를 읽고 설정(`osk`)을 켠다. 기본은 꺼짐이다.

다른 참고 문서도 필요할 때만 연다:

| 문서 | 여는 때 |
|---|---|
| [references/onscreen-keyboard.md](references/onscreen-keyboard.md) | 사용자가 화면 키보드로 글자를 친다 |
| [references/send-details.md](references/send-details.md) | 보내기가 한 단계에서 멈춰 까닭을 찾거나 화면 스크립트를 고친다 |
| [references/window-behavior.md](references/window-behavior.md) | 카톡 창이 보던 창을 가렸거나 초점·창 순서를 다룬다 |
| [references/unsupported.md](references/unsupported.md) | 오픈채팅 나가기·들어가기, 이모티콘 보내기를 새로 만들려 한다 |

---

## 2. `kakaocli auth`는 실패한다 — 정상이다

```
User ID: auto-detection failed
  Candidates from AlertKakaoIDsList: 25411718, 344940307, 388584983, 366369712
No candidate user ID produced a valid key.
```

**후보 4개는 누구 기기에서나 똑같이 나온다.** 시스템/알림 발신자 ID라서 그렇다. 하나씩 `--user-id`로 넣어봐야 전부 실패한다.

업스트림 이슈: [#14](https://github.com/silver-flight-group/kakaocli/issues/14) (증상 전반), [#4](https://github.com/silver-flight-group/kakaocli/issues/4) (브루트포스 타임아웃이 짧다 — 근본 원인), [#16](https://github.com/silver-flight-group/kakaocli/issues/16) (20억까지 뒤져도 못 찾은 사례, closed)

`status`가 `App installed: No`라고 해도 무시한다. 한국어 환경은 앱 이름이 `/Applications/카카오톡.app`인데 코드가 `KakaoTalk.app` 경로를 하드코딩해서 그렇다. 나머지는 전부 번들 ID(`com.kakao.KakaoTalkMac`)로 찾으므로 조회에는 영향이 없다. 영향받는 건 이 표시 한 줄과, 카카오톡이 꺼져 있을 때 `send`가 자동 실행해주는 `launch()`뿐이다. 올려둔 이슈: [#22](https://github.com/silver-flight-group/kakaocli/issues/22)

**앱 이름을 바꾸지 말 것.** 앱 업데이트가 원래 이름으로 재설치해 두 벌이 남는다. 자동 실행이 꼭 필요하면 심볼릭 링크로 우회한다: `sudo ln -s /Applications/카카오톡.app /Applications/KakaoTalk.app`

---

## 3. user ID 복구 — 브루트포스

`DeviceInfo.swift`의 Strategy 3은 plist에 있는 `DESIGNATEDFRIENDSREVISION:<sha512hex>` 키에서 `sha512(str(userId))`의 원본을 0~10억 범위로 되찾으려 한다. 로직은 맞는데 **싱글스레드 + 10초 타임아웃**이라 도달 전에 포기한다.

멀티코어로 다시 돌리면 몇 초면 끝난다.

### 3-1. 해시 꺼내기

```bash
ls ~/Library/Containers/com.kakao.KakaoTalkMac/Data/Library/Preferences/
# com.kakao.KakaoTalkMac.<대문자 HEX>.plist 를 찾는다

plutil -p "<위 plist 경로>" | grep -o 'DESIGNATEDFRIENDSREVISION:[0-9a-f]*'
```

보통 두 개가 나온다. 하나는 `sha512("0")`(빈 계정)이라 버린다 — 눈으로 대조하지 말고 `scripts/pick-account-hash.sh "<plist 경로>"`를 쓴다: 빈 계정을 제외해 정확히 1개가 남으면 그 해시를 출력하고 exit 0, 0개나 2개 이상이면 exit 2다. `kakaocli status`의 `Account hash:` 앞부분과 같아야 한다.

### 3-2. 원본 찾기

```bash
python3 scripts/recover-uid.py <sha512hex>
```

못 찾으면 범위를 늘린다(두 번째 인자, 기본 20억).

---

## 4. 키는 직접 유도한다

user ID를 알아도 끝이 아니다:

- `auth --user-id <ID>`는 되지만, **`chats` / `search` / `messages`는 `--user-id`를 안 받는다.** 자동탐지를 다시 돌려서 또 실패한다.
- `auth --verbose`의 `Secure key:`는 **`...`로 잘려서 출력된다.** 복사해 써도 `PRAGMA key failed`가 난다.

그래서 키를 직접 계산해 `--key`로 넘긴다. `KeyDerivation.swift`를 그대로 포팅한 스크립트가 있다.

```bash
UUID=$(kakaocli status | awk -F': *' '/Device UUID/{print $2}')
KEY=$(python3 scripts/derive-key.py "$UUID" <USER_ID>)

kakaocli chats   --key "$KEY" --limit 50
kakaocli search  "검색어" --key "$KEY" --limit 50 --json
kakaocli messages --chat-id <ID> --key "$KEY" --limit 3000 --json
```

**키와 토큰은 절대 출력하지 않는다.** 변수로만 넘긴다.

**위 `--key` 명령은 열쇠가 맞는지 처음 확인할 때만 쓴다. 평소 조회·감시는 §7의 `kakao_db.py`로 한다.** kakaocli는 열쇠를 `--key` 인자로만 받는다(환경변수·파일·stdin으로 받는 길이 없다 — `QueryCommand.swift`의 `@Option key`). 인자는 프로세스 명령줄이라 kakaocli가 도는 동안 `ps`·`pgrep -f`·`pgrep -fl`·활동 모니터에 열쇠 전문이 보이고, 그 출력을 본 에이전트의 세션 기록에 남는다(2026-11-25 몇 초마다 조회하는 감시의 `kakaocli query … --key`가 다른 에이전트의 `pgrep -fl KakaoTalk` 출력에 찍혔다). 프로세스를 찾을 땐 `pgrep -l`·`ps -o pid,comm`처럼 명령줄을 안 보는 꼴을 쓴다.

키는 난수가 아니라 **UUID + user ID에서 결정적으로 유도된다 — 매번 같은 값이고, 무효화 수단은 사실상 카카오톡 재설치(UUID 변경)뿐이다.** "일회용이니 찍혀도 된다"는 성립하지 않는다.

**`--key`를 안 받는 명령에 넘기지 마라 — usage 에러가 `error: unrecognized arguments: --key <키 전문>`처럼 키 전문을 그대로 출력한다.** 스크립트마다 인자가 다르다: `derive-key.py`는 위치 인자, `extract-photos.py`는 `--user-id`, kakaocli 하위명령은 `--key`. 확신 없으면 `-h`부터.

키가 화면에 찍혔으면 세션 로그도 오염된 것이다. 해당 에이전트의 세션 로그(`~/.claude/projects/<프로젝트>/<세션ID>.jsonl`, `~/.codex/sessions/...`, `~/.omo/agent/sessions/...`)에서 키 hex를 `sed -i '' -E 's/<키 앞 12자>[0-9a-f]+/[REDACTED-KEY]/g'`로 치환하고, 키 **중간 구간** 문자열로 재검색해 0건을 확인한다(앞자리만 검색하면 방금 친 명령어의 패턴 조각에 걸린다).

---

## 5. 조회할 때 알아둘 것

### 시각은 UTC다

JSON의 `timestamp`는 `YYYY-MM-DDTHH:MM:SSZ` 형식이다. **`Z`를 무시하고 그대로 읽으면 9시간 어긋난다.** KST로 바꿔서 보고한다.

```python
kst = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ") + timedelta(hours=9)
```

텍스트 출력(`--json` 없이)은 로컬 시각으로 보여주므로 둘을 섞어 쓰면 헷갈린다. **하나로 통일한다.**

### 보낸 사람 이름은 SQL로 붙인다

`messages` / `search`가 발신자를 `Unknown`으로 보여주는 건 조인을 안 해서일 뿐, **이름은 이미 DB에 있다.** `NTUser`에 오픈채팅 참여자까지 들어 있고 `NTChatMessage.authorId`로 그대로 걸린다.

```sql
SELECT datetime(m.sentAt,'unixepoch','+9 hours') AS kst,
       COALESCE(NULLIF(u.nickName,''), NULLIF(u.displayName,''),
                NULLIF(u.friendNickName,''), '(?)')            AS name,
       m.message
FROM NTChatMessage m
LEFT JOIN NTUser u ON u.userId = m.authorId
WHERE m.chatId = <CHAT_ID>
ORDER BY m.sentAt
```

`python3 scripts/kakao_db.py "<SQL>"`(§7, 열쇠를 명령줄에 싣지 않는다)로 돌린다. 결과는 값만 담긴 **2차원 배열 JSON**이라 컬럼명이 없다 — 순서로 받는다.

- `sentAt`은 unix epoch. `'+9 hours'`로 SQL 안에서 KST 변환이 끝난다(§ 시각 항목의 UTC 함정을 피할 수 있다).
- 오픈채팅 참여자는 방마다 닉네임이 다를 수 있다. `nickName`이 그 방 표시명이고, `displayName`/`friendNickName`은 내 주소록 기준이다. 위 `COALESCE` 순서가 실제 대화 표시에 가장 가깝다.
- 같은 사람이 여러 행으로 잡히기도 한다(`PRIMARY KEY (userId, linkId)`, `linkId`는 오픈링크별).

주요 테이블: `NTChatMessage`(chatId, logId, authorId, message, sentAt, attachment…), `NTUser`, `NTChatRoom`, `NTOpenLink`.

### 방 이름

`chats`가 방 이름을 `(unknown)`으로 보여줘도 DB로 충분하다. 오픈채팅 방 이름은 `NTOpenLink.linkName`에 있다(§6 「방 목록을 다시 뽑을 때」 SQL). 방을 특정할 땐 이름 대신 `chat_id`를 쓰고, `search`는 방 이름 없이 전 대화를 뒤진다.

### 조인은 메시지를 복제한다 — `logId`로 묶어라

`NTUser`의 기본키는 `(userId, linkId)`다. **오픈링크마다 행이 따로 생긴다.**
그래서 위 `LEFT JOIN`을 그대로 쓰면 **한 사람이 가진 행 수만큼 같은 메시지가 복제된다.**

```sql
SELECT datetime(m.sentAt,'unixepoch','+9 hours'),
       (SELECT COALESCE(NULLIF(u.nickName,''), NULLIF(u.displayName,''), '(?)')
          FROM NTUser u WHERE u.userId = m.authorId LIMIT 1) AS name,
       COALESCE(m.message,'')
FROM NTChatMessage m
WHERE m.chatId = <CHAT_ID> AND m.sentAt >= strftime('%s','<YYYY-MM-DD HH:MM:SS>')
GROUP BY m.logId          -- ← 이것 없이는 건수가 부풀려진다
ORDER BY m.sentAt
```

**조인 결과가 이상하면 발신자 수부터 세라.** `GROUP BY m.authorId`로 세면
같은 사람의 여러 닉네임이 한 `authorId`로 모여 바로 드러난다.

### 사진은 NTChatMessage에서 원본으로 되받는다

사진을 **로컬 파일 복호화로 꺼내려 하지 마라. 그건 막혀 있다.**
`NTChatMessage`의 **사진 메시지 `attachment`에 원본 풀해상도 서명 URL이 들어 있다.** 그걸 받는다.

막힌 경로:

- `fsCachedData/<UUID>` — 파일이 **암호화**돼 있다. JPEG/PNG/WebP 서명이 하나도 없다. 못 푼다.
- `Cache.db`의 CDN URL(`open.kakaocdn.net/dn`)로 받을 수는 있으나, **프로필 이미지가 같은 호스트를 써서** 사진과 프로필이 섞이고 방·발신자도 못 붙는다. **이 경로 쓰지 마라.**

되는 경로 — `NTChatMessage.attachment`는 **텍스트(type 1)만 `{}`이고, 사진 메시지엔 채워져 있다**:

- `type=2` (단일 사진) → `attachment.url` = 원본
- `type=27` (다중 사진) → `attachment.imageUrls[]` = 원본 여럿
- `type=3` (동영상) → `attachment.url`
- 각 행에 `chatId`·`authorId`·`sentAt`이 있어 **어느 방·누가·언제까지 정확히 붙는다.** 프로필과 안 섞인다.

```bash
# 방 전체 또는 KST 구간으로. 발신자 이름(NTUser 조인)·방ID·시각이 파일명/매니페스트에 붙는다.
python3 scripts/extract-photos.py --chat-id <CHAT_ID> --out kakao_photos
python3 scripts/extract-photos.py --since "<YYYY-MM-DD 00:00:00>" --until "<YYYY-MM-DD 23:59:59>"
# 먼저 목록·만료여부만: --list-only   /  동영상까지: --include-video
# ⚠️ 이 스크립트는 --key를 안 받는다. 키는 KAKAO_DB_KEY(§7)를 쓰고, 없으면 --user-id <USER_ID>(또는 KAKAO_USER_ID)로 내부에서 유도한다.
#    --key를 붙이면 usage 에러에 키 전문이 찍힌다(§4).
```

파일명 `{KST}_{발신자}_{logId}_{i}.jpg`, `manifest.csv`에 `kst,chatId,sender,logId,idx,http,file,url`을 기록한다.

**한계 — 서명 URL은 사진 전송 후 약 4일만 유효하다**(그 뒤 HTTP 410 Gone). 그보다 오래된 사진은 서명이 죽었고 로컬 캐시도 암호화라 **프로그램으로는 못 받는다**. 그때는 사용자 캡처로 넘긴다. 스크립트는 만료분을 410으로 표시하고 건너뛴다.

주의:
- **HEAD 요청은 이 CDN에서 거짓 404를 준다.** 반드시 GET(=`curl` 기본)으로 받는다.
- `authorId` → `NTUser` 조인은 §"조인은 메시지를 복제한다"의 `linkId` 함정과 무관하다(여기선 서브쿼리 `LIMIT 1`).
- 만료 여부는 `--list-only`로 먼저 본다(스크립트가 410을 표시한다).

### `messages`는 `text`가 없는 행을 섞어 준다

사진·입퇴장·시스템 메시지는 `text`가 `null`이다. `r.get('text') or ''`로 받는다. 안 그러면 `KeyError`로 죽는다.

`{"feedType":...}` 형태의 JSON 문자열이 그대로 본문에 들어있는 행도 있다. 시스템 이벤트다.

### 검색은 전 대화 대상이다

광고 메시지, 다른 방 대화까지 다 걸린다. 키워드 하나로 판단하지 말고 **날짜 분포를 먼저 세어** 관련 구간을 좁힌다.

### 큰 숫자는 문자열로 받는다

`chatId`·`logId`·`authorId`·`userId`는 2^53을 넘는 경우가 많다. `query` 결과 JSON을 JavaScript `JSON.parse`로 받으면 끝자리가 반올림되고(예: 가짜 값 `18400000000000001` → `18400000000000000`), 그 값으로 다시 조회하면 **오류 없이 0건**이 나와 「방이 비었다」로 오판한다. SQL에서 `CAST(chatId AS TEXT)`, `CAST(m.logId AS TEXT)`처럼 문자열로 받는다. 파이썬 `json`은 정수를 그대로 받으니 괜찮다.

### 보내는 중인 글은 임시 줄로 먼저 생긴다

카톡은 보내는 중인 글을 `logId = 9223372036854775807`(INT64 최대) 임시 줄로 먼저 쓰고, 다 보내면 진짜 `logId` 줄로 바꾼다. 몇 초 간격으로 DB를 읽는 감시가 그 사이에 걸리면 같은 글이 두 줄로 보인다. **「두 번 나갔다」고 판단하기 전에 임시 줄을 빼고 다시 센다.** 감시는 `WHERE m.logId <> 9223372036854775807`로 건너뛴다.

### 1:1 방·고친 글

- 상대와의 1:1 방은 `NTUser.directChatId`로 찾는다. 오픈채팅 프로필마다 `NTUser` 행이 따로 있어 같은 사람과 1:1 방이 여러 개일 수 있다.
- 본문이 `{"feedType":25,"hidden":true,"targetRevision":…}`인 줄은 가린 글이 아니라 **수정 기록**이다. 고치기 전 원문은 그 메시지 `extra`의 `modifyHistory.initMessage`에 있다.
- 카톡으로 보낸 파일은 받는 쪽에서 기한 안에만 받을 수 있다. 기한은 `attachment`의 `expire`로 본다.

### 조회 결과를 통째로 찍지 않는다

대화에는 남이 보낸 비밀번호·접속 토큰이 섞여 있을 수 있다. `message`를 통째로 화면에 찍으면 에이전트 세션 기록에 그대로 남는다. 흐름을 볼 때는 앞 몇십 자만 보거나 길이만 세고, 이미 찍혔으면 §4처럼 세션 기록에서 가린 뒤 그 값을 바꾼다(실제로 한 번 겪었다).

### 오픈채팅 답장은 스레드로 저장된다 — `threadId`부터 본다

오픈채팅에서 메시지에 「답장」하면 스레드로 열린다. DB에는 `type 26` + `attachment.src_logId`가 아니라 **`scope=3`, `threadId=<원글 logId>`**로 저장된다(`supplement`에 `{"scope":3,"threadId":…}`). 일반 메시지는 `scope=1`, `threadId=0`이다. 봇 등 일부 발신자는 `type 26` 방식도 쓰므로 둘 다 본다.

**누가 누구에게 한 말인지 순서로 짐작하지 마라.** 바로 위 메시지가 아니라 한참 전 글의 스레드 답장일 수 있다. 원글은 `threadId`로 찾는다:

```sql
SELECT datetime(m.sentAt,'unixepoch','+9 hours'), m.authorId, COALESCE(m.message,''),
       m.threadId, r.authorId AS rootAuthor, substr(COALESCE(r.message,''),1,40) AS rootHead
FROM NTChatMessage m
LEFT JOIN NTChatMessage r ON r.chatId = m.chatId AND r.logId = m.threadId
WHERE m.chatId = <CHAT_ID> AND m.scope = 3
GROUP BY m.logId
ORDER BY m.sentAt
```

감시 스크립트가 "내 글에 달린 답"을 잡으려면 `threadId`의 원글 작성자(`rootAuthor`)가 나인지도 본다.

---

## 6. 이 기기의 값은 `LOCAL.md`에 둔다

복구한 user ID, 자주 보는 방의 chatId, 방 운영 메모처럼 **그 기기·그 사람에게만 해당하는 값은 이 스킬 폴더의 `LOCAL.md`에 적는다.** `.gitignore`에 들어 있어 저장소에는 올라가지 않는다. 있으면 조회 전에 먼저 읽는다.

`LOCAL.md`에 둘 만한 것:

```
User ID       : <recover-uid.py로 찾은 값>
env 파일      : <§7의 secrets.env 경로>
자주 쓰는 방  : | 방 | linkId | chatId |
운영 메모     : 방별 공개하지 않는 기준·승인 절차
```

user ID는 계정이 바뀌지 않는 한 그대로다. 카카오톡을 재설치하거나 기기를 옮기면 UUID가 바뀌므로 키를 다시 유도한다.

방 목록을 다시 뽑을 때(이름은 `NTOpenLink`에 있다):

```sql
SELECT o.linkId, o.linkName,
       (SELECT c.chatId FROM NTChatRoom c WHERE c.linkId = o.linkId LIMIT 1)
FROM NTOpenLink o
```

---

## 7. 빠른 조회 — 열쇠·DB 경로를 env에 두고 `--db`를 넘겨라

한 기기에서 잰 값: 열쇠를 매번 만들면 `kakaocli status`가 15~60초 걸린다(User ID 자동탐지가 후보 4개를 다 돌고 실패한다). `kakaocli query`에 `--db`를 안 주면 DB 파일을 찾느라 `SELECT 1`도 약 11초다. **열쇠와 DB 경로를 미리 적어 두고 `--db`를 주면 둘 다 0.1초 안팎이다.**

### 7-1. env 파일 만들기 (한 번)

위치는 정해져 있지 않다 — 사용자가 고른다. 예: `~/.config/<이름>/secrets.env`, 권한 600. DB 파일 이름은 `kakaocli status`의 `Database name:`이다.

```bash
ENVF=~/.config/<이름>/secrets.env
mkdir -p "$(dirname "$ENVF")"; touch "$ENVF"; chmod 600 "$ENVF"
cp "$ENVF" "$ENVF.bak-$(date +%Y%m%d)"                      # 바꾸기 전 백업
sed -i '' '/^KAKAO_DB_KEY=/d;/^KAKAO_DB_PATH=/d;/^KAKAO_USER_ID=/d' "$ENVF"   # 예전 줄 지우기

UID_=<USER_ID>
ST=$(kakaocli status)
UUID=$(printf '%s\n' "$ST" | awk -F': *' '/Device UUID/{print $2}')
DBNAME=$(printf '%s\n' "$ST" | awk -F': *' '/Database name/{print $2}')
DB="$HOME/Library/Containers/com.kakao.KakaoTalkMac/Data/Library/Application Support/com.kakao.KakaoTalkMac/$DBNAME"
KEY=$(python3 scripts/derive-key.py "$UUID" "$UID_")
[ -f "$DB" ] && printf 'KAKAO_DB_KEY=%s\nKAKAO_DB_PATH="%s"\nKAKAO_USER_ID=%s\n' "$KEY" "$DB" "$UID_" >> "$ENVF"
unset KEY
awk -F= '/^KAKAO_DB_KEY=/{print "key length", length($2)}' "$ENVF"   # 256이면 맞다. 파일을 cat 하지 않는다
```

### 7-2. 쓰기

스크립트(`kakao_db.py`, `kakao-send.py`, `extract-photos.py`)는 값마다 **환경변수 → `KAKAO_ENV_FILE`이 가리키는 파일** 순서로 `KAKAO_DB_KEY`·`KAKAO_DB_PATH`·`KAKAO_USER_ID`를 찾는다. 열쇠가 없으면 예전처럼 `kakaocli status`로 만든다(느리다).

```bash
export KAKAO_ENV_FILE=~/.config/<이름>/secrets.env
python3 scripts/kakao_db.py "SELECT count(*) FROM NTChatMessage"   # 결과 JSON, 걸린 시간은 stderr
```

파이썬에서: `sys.path.insert(0, "<스킬>/scripts"); from kakao_db import derive_key, q` → `q(derive_key(), sql)`.

다른 DB(복제한 카톡 앱 등, §8-5)는 `query_db(<DB 경로>, <열쇠>, sql)`로 연다.

`kakao_db`는 kakaocli를 부르지 않는다. kakaocli `DatabaseReader.open`과 같은 순서(읽기 전용으로 열기 → `PRAGMA cipher_default_compatibility = 3`, 안 되면 4 → `PRAGMA KEY` → `sqlite_master` 확인)를 libsqlcipher(`brew install sqlcipher`, kakaocli가 링크하는 그 라이브러리 — 다른 곳이면 `KAKAO_SQLCIPHER_LIB`)로 이 프로세스 안에서 해서 열쇠가 명령줄에 실리지 않는다(§4). 결과도 `kakaocli query`와 같다 — 값만 담긴 2차원 배열, NULL·BLOB은 `""`(2026-11-25 두 DB에서 질의 6개씩 대조해 모두 같았다). 프로세스를 띄우지 않아 질의 하나가 0.01초 안팎이다.

**셸에서 `kakaocli query·search·messages·chats`를 `--key`와 함께 부르지 않는다.** 검색·방 목록·메시지도 §5의 SQL을 `kakao_db.py`로 돌린다.

- env 파일에는 열쇠 전문이 있다. 저장소·로그·화면에 내지 않는다(§4와 같다).
- 카카오톡 재설치·기기 변경·계정 변경으로 열쇠가 바뀌면 질의가 `PRAGMA key 실패`로 끝난다 → 7-1을 다시 한다.
- `KAKAO_DB_PATH`가 없거나 그 파일이 없으면 `kakaocli status`의 `Database name:`으로 찾는다(느리다).

---

## 8. 채팅 창으로 보내기(글·사진·파일·답장·멘션, 방 찾기·창 열기·공지 읽기) — `scripts/kakao-send.py`

사용자의 마우스·키보드를 쓰지 않고 접근성으로 카톡에 직접 묻고 눌러 글·사진·파일·답장·멘션을 보낸 뒤, DB에 내 메시지가 생겼는지로 성공을 판정한다. 앱 활성화·다른 앱 창 올리기·클립보드는 쓰지 않는다. 카톡 창은 보통 사용자가 보던 창 **아래에서** 열리고 조작된다. 창을 낸 뒤에는 실제로 가렸는지 보고 치운다(§8-6).

보내기는 이 파일 하나로 한다. 같은 앱에는 한 번에 하나만 보내고(잠금 파일 — 30초 넘게 앞 전송이 안 끝나면 `FAIL SEND_BUSY`), 그 방에 이 도구로 마지막에 보낸 글과 글자까지 같은 글은 다시 보내지 않는다(`SEND_DUPLICATE`, 종료 코드 3 — 일부러 또 보내려면 `--again`). 대상 카톡이 꺼져 있으면 뒤에서 켠다(프로필에 앱 경로가 있을 때).

```bash
export KAKAO_ENV_FILE=~/.config/<이름>/secrets.env
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --file msg.txt              # 미리보기만(기본, 카톡 안 건드림)
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --file msg.txt --dry-run    # 넣었다 지우기만
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --file msg.txt --me <USER_ID> --send
# 사진·파일: --photo / --attach (여러 번 쓸 수 있다, --file과 섞어도 된다 — 적은 순서대로 보낸다, 이어진 사진 2장 이상은 「사진 N장」 묶음 하나, 이어진 파일 2개 이상은 한 번에 「N개 전송」)
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --photo a.jpg --attach report.pdf --dry-run
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --photo a.jpg --attach report.pdf --me <USER_ID> --send
# 사진 여러 장을 「사진 N장」 묶음 하나로: --photo를 여러 번(열기 시트에서 함께 고른다 — 카톡이 앞으로 안 온다)
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --photo 1.jpg --photo 2.jpg --me <USER_ID> --send
# 예전 --paste 호출도 같은 「파일전송」 길을 쓴다(클립보드·앞 앱 변경 없음)
# 방 찾기(DB만 읽는다): 방 이름·1:1 상대 이름에 그 말이 든 방의 chat id·종류·창 제목
python3 scripts/kakao-send.py --find "<말>"
# --window를 안 주면 창 제목을 DB에서 읽는다. 창이 닫혀 있으면 연다(§8-2, --no-open이면 열지 않는다). 이번에 연 창은 끝나면 닫는다(--keep-open)
python3 scripts/kakao-send.py --chat-id <CHAT_ID> --file msg.txt --send
python3 scripts/kakao-send.py --chat-id <CHAT_ID> --open-only
# 카톡 앱을 둘 쓸 때(§8-5): 계정 설정 이름으로 고른다
python3 scripts/kakao-send.py --profile <이름> --chat-id <CHAT_ID> --file msg.txt --send
# 그 방의 공지 읽기(§8-7) — 시킬 때만
python3 scripts/kakao-send.py --chat-id <CHAT_ID> --notice
# 답장(§8-3)·멘션(§8-4): --file 하나와만
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --file reply.txt --reply-to <원글 logId> --me <USER_ID> --send
python3 scripts/kakao-send.py --window "<창 제목>" --chat-id <CHAT_ID> --file msg.txt --mention "<그 방에 보이는 이름>" --me <USER_ID> --dry-run
python3 scripts/kakao-send.py --chat-id <CHAT_ID> --file msg.txt --mention-user <그 사람 USER_ID> --send
```

`--file`은 **보낼 글이 든 텍스트 파일**이다. 파일 자체를 보내려면 `--attach`를 쓴다.

| 끝 줄 | 뜻 |
|---|---|
| `PREVIEW_ONLY` | `--send`도 `--dry-run`도 없어서 보낼 곳·글·파일만 찍었다(종료 코드 2). 카톡을 건드리지 않았다 |
| `DRYRUN_OK` | 글은 넣은 값이 파일과 같았고 다시 비웠다. 사진·파일은 붙여 넣어 확인 시트 「N개 전송」까지 갔다가 취소했다. 보내지 않았다 |
| `SENT_OK <KST>` | 모두 DB에서 내 메시지로 찾았다. 항목마다 `TEXT_OK`·`PHOTO_OK type=2(사진) …`(여러 장 묶음은 type=27)·`ATTACH_OK type=18(파일) …`(동영상으로 들어간 mp4는 `type=3(동영상)`)·`MENTION_OK …` 줄이 앞에 나온다. 글은 `CONTENT SAME`(DB 글 전체 = 파일) 줄도 나온다 |
| `VIDEO <이름> → 동영상(type 3)·파일(type 18)` | `--attach`한 동영상(mp4·mov·m4v)이 무엇으로 들어갈지 그 계정 설정으로 미리 알린다(§8-1) |
| `ALWAYS_ON_TOP chat=…` | 그 방 창에 「항상 위에 유지」가 켜져 있다 — 이번에 연 창을 열어 두는 계정이어도 끝나면 닫는다(§8-6) |
| `FAIL EMPTY_FILE`·`FAIL TOO_BIG` | 빈 파일(카톡이 「전송 불가」로 뺀다) / 그 계정 업로드 한도를 넘는 파일(§8-1). 화면을 건드리기 전에 멈추고 보내지 않았다 |
| `SENT_OK … REPLY_FALLBACK=<이유>` | `--reply-fallback`: 답장을 못 붙여(이유 = 그 단계 이름) 입력칸 0자·내 새 글 0개를 확인한 뒤 같은 글을 **답장을 빼고** 보냈다(§8-3) |
| `REPLY_OK logId=… to=… as=답장·댓글` | 답장(일반 채팅)·댓글(오픈채팅 스레드)이 DB에서 원글에 이어졌다(`as`는 DB 연결 방식으로 정한다 — `REPLY_LINK src_logId`=type 26, `REPLY_LINK threadId`=오픈채팅 scope 3, `threadId(root)`=스레드 댓글에 단 댓글이 스레드 뿌리로 들어감) |
| `FAIL CONTENT_MISMATCH` | 글은 나갔는데 DB 글이 보낸 파일과 다르다. 다시 보내지 마라 — 그 방을 DB로 확인한다 |
| `FAIL WRONG_ROOM chat=…` | 창 이름이 `--chat-id` 방이 아니었다 — 글이 다른 방(chat=…)으로 나갔다. 다시 보내지 마라 |
| `OPEN_OK <제목> OPENED·ALREADY_OPEN` | `--open-only`로 창을 열었거나 이미 열려 있었다. 아무것도 보내지 않았다 |
| `FAIL LEAKED <logId>` | 답장·멘션 dry-run이나 실패 뒤 DB에 내 새 글이 생겼다 — 보내면 안 되는 글이 나갔다. 그 방을 바로 확인한다. 사람이 쓰는 계정이면 사람이 친 글일 수 있어 글은 적지 않고 글 수·첫 글 글자 수만 적는다(내용은 logId로 DB에서) |
| `FAIL REPLY_NOT_LINKED` | 글은 나갔지만 답장으로 이어지지 않고 보통 글로 갔다. 다시 보내지 마라 |
| `FAIL WINDOW_OPEN_FAILED <이유>`·`AMBIGUOUS` | 창을 못 열었다. 같은 이름 줄이 여럿인데 DB로 차례를 못 정했으면 `--open-hint`(§8-2). 이유가 `ROOM_IN_FOLDER`면 「조용한 채팅방」 안의 방이라 본창 목록에 줄이 없다 — 그 방 창을 사람이 열어 둬야 한다(내 오픈프로필 묶음 안의 1:1은 이 오류가 아니다 — 프로필 줄을 거쳐 연다, §8-2) |
| `SENT <logId> len=… sha=… first="…"` | 보낸 뒤 DB에 실제로 들어간 글로 만든 영수증 줄(보고는 이 줄로 쓴다) |
| `SEND_DUPLICATE <곳> <먼저 logId>` | 이 방에 이 도구로 마지막에 보낸 글과 글자까지 같아 보내지 않았다(종료 코드 3). 일부러 또 보내려면 `--again` |
| `BLOCKED_<까닭>` | 프로필 `send_guard` 검사가 막았다(종료 코드 4). 카톡을 건드리지 않았고 보내지 않았다. 검사 파일을 못 읽거나 검사가 오류를 내도 막는다(`BLOCKED_GUARD_ERROR …`) |
| `STAGE {…}` | 끝 줄 바로 앞에 나오는 창 정리 결과(§8-6): `CLEAR`·`LOWERED`, 보던 창을 가려 숨겼으면 `HIDDEN_COVERED`(에이전트 전용 계정은 나중에 뒤로 되돌린다), 숨겨져 있던 앱을 다시 숨겼으면 `REHIDDEN` |
| `COVER_HIDDEN covered=N` · `COVER_LOWERED` | 조작 한 단계가 끝난 직후 카톡 창 N개가 보던 창을 가리고 있어 카톡을 숨겼다 / 숨겼다 보여 아래로 내렸다(§8-6) |
| `HIDDEN_SEND` · `HIDDEN_MISS <단계>` | 에이전트 전용 계정의 카톡이 숨겨져 있어 숨긴 채로 열린 방에 글을 넣는다 / 숨긴 채로는 못 넣어(나간 것 없음) 보이게 한 뒤 한 번 다시 한다(§8-6) |
| `QUIET waited=…s for=…` | 사용자가 그 카톡을 쓰는 중에 다른 방 창을 열기 전, 키 입력이 멈추기를 그만큼 기다렸다(§8-6 `FRONT_OPEN`) |
| `FAIL QUIET_TIMEOUT` | 사용자가 그 카톡을 쓰는 중에 다른 방 창을 열어야 하는데 키 입력이 이어져 `--quiet-wait`초 안에 조용해지지 않았다(§8-6). 보내지 않았다 |
| `FRONT_SAFE` | 사용자가 그 카톡을 쓰는 중이라, 다른 방의 열려 있는 창에 글만 넣었다(§8-6) |
| `FRONT_OPEN` | 사용자가 그 카톡을 쓰는 중이라, 다른 방의 닫힌 창을 키 입력이 멎었을 때 열고 쓰던 창·입력칸으로 초점을 돌린 뒤 글만 넣는다(§8-6). 창 열기 줄의 `refocus`가 결과다 |
| `FRONT_BORROW <까닭>` · `FRONT_BORROW <일> refocus=<단계>` | 사용자가 그 카톡을 쓰는 중이고 프로필 `front_borrow`가 켜져 있어, 사진·파일·답장/댓글·멘션·공지·창만 열기를 키 입력이 멎었을 때 초점을 잠깐 빌려 하고 쓰던 창·입력칸으로 돌려놓는다 / 그 조작 하나를 끝내고 돌려놓은 결과(§8-6) |
| `FRONT_REFOCUS_FAILED <단계>` | 빌린 조작은 끝났는데(보냈을 수 있다) 쓰던 창으로 초점을 못 돌렸다 — 치는 글이 다른 방 창으로 갈 수 있으니 사용자에게 알린다(§8-6) |
| `FAIL USER_ACTED` | 빌린 조작 중 사용자가 키나 마우스를 눌러, 키를 받는 단계(「열기」·「N개 전송」·메뉴 항목·「@」·Return·「전송」) 앞에서 멈추고 시트·메뉴·답장 칸을 닫았다. 보내지 않았다(§8-6) |
| `FAIL FRONT_REFOCUS <단계>` | 다른 방 창을 연 뒤 쓰던 창으로 초점을 돌리지 못했다(`NO_WINDOW`·`NOT_RESTORED`·`FIELD_NOT_RESTORED`). 보내지 않았고 연 창은 닫았다(연 창을 열어 두는 계정이어도 닫는다 — 치는 글이 그 창으로 가지 않게) |
| `FAIL APP_IS_FRONT <까닭>` | 사용자가 그 카톡을 쓰는 중이고 지금 보내면 방해가 된다(그 방을 쓰는 중·본창을 쓰는 중·쓰는 창을 못 읽음, 프로필 `front_open`이 꺼진 계정의 닫힌 방 `NEEDS_OPEN`, `front_borrow`가 꺼진 계정의 사진·파일·답장·멘션·공지·창만 열기, §8-6). 창을 열기 직전에 다시 보고 멈춘 경우도 이 줄이다: 그사이 그 방·본창·대화 목록 창으로 옮겨 갔다(`USER_IN_ROOM`·`USER_ON_MAIN`·`USER_ON_LIST`), 본창이 채팅 탭이 아니다(`MAIN_NOT_CHAT_TAB`), 처음엔 앞이 아니었는데 쓰기 시작했다(`NOT_ALLOWED`). 보내지 않았다 |
| `FRONT_CAME <일>` · `FAIL APP_IS_FRONT CAME_FRONT` | 시작할 때 뒤에 있던 카톡을 실행 도중 사용자가 앞으로 꺼냈다. 다음 조작 바로 앞에서 다시 보고 시작 때와 같은 규칙을 따른다: 사진·파일 시트·답장 메뉴·멘션·공지는 `front_borrow` 계정이면 빌려 쓰고(`FRONT_BORROW`), 글 넣기는 사용자가 보내려는 방 창에 있을 때만 막는다. 막을 때는 사용자가 카톡을 떠나기를 `--front-wait`초 기다리고, 못 떠나면 이 FAIL로 멈춘다 — 그 앞 항목은 이미 나갔다(§8-6) |
| `FRONT_WIN RESTORED·ALREADY 「<창>」` | 뒤에서 창을 다룬 뒤 그 카톡의 「다음 앞 창」(AXFocusedWindow·AXMainWindow)을 보내기 전 창으로 되돌렸다 / 이미 그 창이었다(§8-6) |
| `FRONT_WIN_NOT_RESTORED <까닭> 「<창>」` | 다음 앞 창을 되돌리지 않았다 — 보내기는 끝났다. 사용자가 그 카톡을 Dock으로 꺼내면 엔진이 다룬 창에 초점이 갈 수 있다. 까닭: `NOT_RESTORED`(넣었는데 그 창으로 바뀌지 않음)·`GONE`(그 창이 닫힘)·`HIDDEN`(보던 창을 가려 숨겨 둠)·`APP_IS_FRONT`(그사이 사용자가 카톡을 앞에 꺼냄 — 사용자가 고른 창이라 건드리지 않음)·`OTHER_SPACE`(채팅 창이 다른 화면 공간에 있음)·`NO_PRIOR` |
| `FAIL OTHER_SPACE` | 카톡 채팅 창이 지금 보이는 화면 공간에 없다(사용자가 다른 앱을 전체 화면으로 쓰는 중 등) — 접근성으로 창을 못 읽는다. `--front-wait`초 기다려도 그대로면 아무것도 건드리지 않고 멈춘다. 보내지 않았다. 실행 도중이면 창 열기가 메뉴를 누르기 전에 `WINDOW_OPEN_FAILED OTHER_SPACE`로 멈춘다(§8-6) |
| `FAIL TWIN_WINDOW_OPEN`·`TWIN_NO_UNIQUE_TEXT`·`WINDOW_OPEN_FAILED AMBIGUOUS_TWIN`·`… TWIN_OPENED_WRONG` | 제목이 같은 다른 방과 글로도 창 표시(방 종류·인원 수·보낸 사람 이름·글 시각)로도 가릴 수 없거나 다른 방의 창이 열렸다(§8-2). 보내지 않았다 |
| `FAIL SEND_BUSY` | 같은 앱으로 가는 다른 전송이 30초 넘게 안 끝났다. 보내지 않았다(자동 재전송 없음) |
| `FAIL MENTION_DUPLICATE_NAME` | `--mention-user`로 준 사람과 같은 이름이 그 방에 또 있다(§8-4). 화면을 건드리기 전에 멈춘다 |
| `LAUNCH READY pid=…` | 꺼져 있던 대상 카톡을 뒤에서 켰다. `FAIL LAUNCH …`면 켜지지 않았거나 본창이 준비되지 않았다 |
| `NOTICE_OK <제목> <N칸> 공지<M>개` · `FOUND <N>` | 공지를 읽었다(§8-7, 공지 항목은 앞의 `NOTICE_ITEM` 줄들, 창의 나머지 글자는 `NOTICE` 줄들) / 방을 N개 찾았다(앞의 `ROOM` 줄들) |
| `FAIL NO_OPEN_PANEL`·`FILE_NOT_IN_LIST`·`AMBIGUOUS_FILE`·`NO_FILE_VIEW` | 「파일전송」 열기 시트에서 멈췄다(§8-1). 보내지 않았다. `NO_FILE_VIEW`는 열기 시트가 아이콘·갤러리 보기일 때다. 보기를 임의로 바꾸거나 카톡을 활성화해 우회하지 않는다 |
| `FAIL MENTION_NOT_FOUND`·`MENTION_AMBIGUOUS`·`PICKER_NOT_SHOWN`·`WINDOW_NOT_MAIN` | 멘션 칩을 못 만들어 입력칸을 비우고 멈췄다(§8-4) |
| `FAIL WRONG_APP`·`APP_COUNT` | `--pid`의 앱 번들 ID가 `--bundle-id`와 다르거나, 그 번들 ID 앱이 여럿 떠 있다(§8-5) |
| `FAIL NO_AX_PERMISSION` | 이 파일을 띄운 프로그램(터미널·감시 프로그램)에 손쉬운 사용 권한이 없다. 화면을 읽지 못해 아무것도 하지 않았다(아래 「화면 스크립트는 System Events를 거치지 않는다」) |
| `FAIL STAGE_CONFLICT` | `~/Downloads`에 같은 이름의 다른 파일이 있다. 덮지 않는다 — 파일 이름을 바꿔서 다시 |
| `FAIL TYPE_MISMATCH` | 보내졌지만 기대한 종류가 아니다(예: `--photo`에 사진이 아닌 파일을 줘서 type 18로 갔다). 다시 보내지 마라 |
| `FAIL NO_PASTE_MENU`·`NO_CONFIRM_SHEET`·`COUNT_MISMATCH` | 붙여넣기 메뉴·확인 시트 단계에서 멈췄거나 시트의 개수가 달랐다(취소함). 보내지 않았다 |
| `FAIL WINDOW_NOT_OPEN` | `--no-open`인데 그 제목의 창이 없다 |
| `FAIL BOX_NOT_EMPTY` | 입력칸에 이미 다른 글이 있다. 덮지도 지우지도 않는다. 보낼 글과 글자까지 같은 글이 남아 있으면(전송이 안 먹어 남은 우리 글) `--send`는 다시 넣지 않고 그 글을 보낸다(출력 `leftover: true`). 연습 실행은 끝에 칸을 비우므로 그런 칸에서도 이 줄로 멈춘다. 칸에 있던 글은 사람이 치던 글일 수 있어 출력에는 글자 수(`len`)만 낸다(`clear`의 `NOT_OURS`도 같다) |
| `FAIL SEND_BUTTON_OFF` | 글을 넣었는데 「전송」 단추가 3초 안에 켜지지 않았다. 누르지 않고 넣은 글을 비웠다(답장·멘션 포함) |
| `FAIL VALUE_MISMATCH` | 넣은 값이 (0.5초 간격 4번 다시 읽어도) 파일과 달라 입력칸을 비우고 멈췄다. 출력 `boxLen`이 비운 뒤 남은 글자 수다 |
| `FAIL NOT_IN_DB` | 버튼은 눌렀는데 15초 안에 DB에 안 보인다(다른 방에서도 안 보인다) |

화면 키보드 설정(`osk`)을 켰을 때만 나오는 `RAISE`·`HOLD`·`RAISE_RISK`·`FAIL OSK_FILE_MISSING` 줄은 [references/onscreen-keyboard.md](references/onscreen-keyboard.md)에 있다.

- 카카오톡은 `AXPress`에 오류를 돌려줘도 실제로 보낸다. 그래서 성공은 DB(내 `authorId`, 누른 시각 이후, 앞 40자 일치)로만 판단한다. UI 단계가 `VALUE_MISMATCH`·`AX_ERROR`·`UI_TIMEOUT` 등으로 실패해도 입력칸에 남은 우리 글을 비우고 DB를 6초 더 본다. `NOT_IN_DB`가 나오면 **다시 보내기 전에 DB로 그 방을 먼저 확인한다**(중복 전송 방지).
- **`SENT_OK`·`REPLY_OK`는 나갔다는 것만 보여 준다.** 그래서 보낸 뒤 DB에 남은 글 전체를 파일과 글자 대조해 `CONTENT SAME`을 찍는다(멘션 글은 끝이 파일 글과 같은지). 단 파일 자체가 낡은 글이면 낡은 글이 SAME으로 나간다 — 앞서 보낸 글을 고쳐 다시 보낼 때 옛 변수·옛 파일을 그대로 써서 같은 글이 두 번 나간 일이 있다. 보낼 글은 보내기 직전에 새 파일로 쓰고, 미리보기(`PREVIEW 글`)로 내용을 확인한 뒤 `--send`.
- **창 이름과 `--chat-id`가 같은 방인지는 스크립트가 미리 모른다**(창 제목은 방 이름뿐이다). 같은 이름 창이나 나와의 채팅(내 이름)과 상대 1:1을 헷갈리면 글이 다른 방으로 간다. 그럴 때는 `--chat-id` 방에서 안 보인 뒤 내 새 글을 다른 방에서 찾아 `FAIL WRONG_ROOM chat=<실제 방>`으로 알린다.
- 창 제목은 방 이름 그대로다(나와의 채팅은 내 이름 — DB에서는 `NTChatRoom.type=5`인 방). 닫힌 창은 보낼 때 알아서 연다(§8-2, 열기만 하려면 `--open-only`). 카카오톡을 재시작하면 열린 채팅 창이 모두 닫힌다.
- **보내는 UI 동작은 한 번에 하나만.** 같은 앱에 두 프로그램이 동시에 보내면 입력칸·주 창이 섞인다. `kakao-send.py`가 앱마다 잠금 파일 하나로 줄 세운다 — 화면 스크립트(`kakao-*-ui.js`)를 따로 부르는 프로그램을 만들지 말고 이 파일을 부른다.
- **기본은 미리보기다** — 실제 전송은 `--send`가 있을 때만(남에게 닿는 스크립트는 기본이 미리보기). 처음 쓰는 방·창이면 `--dry-run`부터. 실제 전송은 사용자가 시킨 글만 한다.
- 권한: 손쉬운 사용(osascript를 부르는 앱 — 없으면 `FAIL NO_AX_PERMISSION`), 전체 디스크 접근(DB 확인).
- `메시지 입력`·`전송`은 한국어 UI에서 확인한 이름이다. 다른 언어 UI면 `kakao-send-ui.js`의 두 문자열을 바꾼다.
- 새 화면 스크립트는 System Events를 거치지 않고 `scripts/kakao-ax.js`로 묻고, 값을 넣고 누르는 단추는 `pressWhenEnabled`로 누른다(까닭과 실측은 [send-details.md](references/send-details.md)).

### 8-1. 사진·파일 — `--photo`·`--attach`

- 채팅 창의 「파일전송」으로 뒤에서 보낸다. 이어진 사진은 「사진 N장」 묶음 하나(type 27), 이어진 파일은 한 번에 골라 파일마다 글 하나로 들어간다. 사진과 파일이 번갈아 있으면 적은 순서대로 따로 보낸다.
- 다른 곳의 파일은 같은 이름으로 `~/Downloads`에 잠깐 복사하고 끝나면 지운다. `NOT_IN_DB`면 복사본을 남기고 경로를 알려 준다.
- 카톡 설정 「파일 전송 시 확인하고 보내기」가 켜져 있어야 한다. 열기 시트는 계층 보기나 목록 보기여야 한다(아이콘·갤러리 보기면 `NO_FILE_VIEW`).
- 빈 파일은 보내지 않는다. 한도는 톡클라우드 사용자 1GB, 그 외 300MB다.
- 동영상이 동영상(type 3)으로 갈지 파일(type 18)로 갈지는 그 계정의 「동영상 전송 시 원본으로 보내기」가 정한다. 설정은 사람이 바꾼다.

### 8-2. 닫힌 창 열기 — 기본 동작, `--open-only`, `--no-open`

- 창 제목은 몰라도 된다. `--chat-id`로 DB에서 읽어 본창 목록에서 그 방을 연다. 못 정하면 `--window`로 준다.
- **창을 열면 그 방의 안 읽은 글이 읽음 처리된다**(상대 화면의 숫자 1이 사라진다). 남의 1:1 방을 시험으로 열지 않는다.
- 제목이 같은 방이 둘이면 그 방에만 있는 최근 글이나 창 표시(방 종류·인원 수·이름·시각)로 가린다. 못 가리면 보내지 않는다. 같은 이름 줄이 여럿이라 `AMBIGUOUS`가 나면 `--open-hint "<미리보기 글>"`로 고른다(나와의 채팅은 `--open-hint "badge me"`).
- 이번에 연 창은 보낸 뒤 닫는다. 열어 두려면 `--keep-open`, 계정마다 늘 열어 두려면 프로필 `keep_open`.
- 「조용한 채팅방」 안의 방은 본창 목록에 줄이 없어 사람이 창을 열어 둬야 한다(`ROOM_IN_FOLDER`).

### 8-3. 답장(일반 채팅)·댓글(오픈채팅) — `--reply-to <원글 logId>`

- **이름을 섞지 않는다**: 1:1·일반 그룹 채팅은 「답장」(type 26 + `attachment.src_logId`), 오픈채팅은 「댓글」(`scope=3` + `threadId`)이다. 무엇이 됐는지는 `REPLY_OK … as=답장|댓글`로 본다.
- 원글은 글자 글·사진·동영상·파일이 된다. 화면에 없으면 대화 내 검색으로 찾는다. 자리를 하나로 못 정하면 `TARGET_AMBIGUOUS`로 멈춘다.
- 말풍선 메뉴는 그 채팅 창을 보던 창 위로 잠깐 올린다. 다른 길은 없다.
- `--reply-fallback`은 답장을 못 붙이면 같은 글을 답장 없이 보낸다. 답장이냐 아니냐가 중요한 글이면 붙이지 않는다.

### 8-4. 진짜 멘션 — `--mention-user <USER_ID>`, `--mention <이름>`

- **사람은 사용자 ID로 고른다.** 닉네임은 겹치거나 바뀐다. 그 방에 같은 닉네임이 또 있으면 `MENTION_DUPLICATE_NAME`으로 멈춘다. 이때는 멘션 대신 그 사람 글에 답장이나 댓글을 단다.
- 붙여 넣은 「@이름」 글자는 멘션이 아니다. `MENTION_OK`(DB `attachment.mentions`)로 판단한다.
- 1:1 방과 나와의 채팅에서는 멘션이 안 된다(`PICKER_NOT_SHOWN`).

### 8-5. 카톡 앱을 둘 쓸 때 — 계정 설정(프로필) `--profile`

- 계정마다 번들 ID·DB·열쇠·내 user id가 다르다. JSON 파일 하나에 이름을 붙여 적고 `--profile <이름>`(또는 환경변수 `KAKAO_PROFILE`)으로 고른다. 파일은 환경변수 `KAKAO_PROFILES`가 가리키는 곳, 없으면 이 스킬 폴더의 `profiles.local.json`(저장소에 올리지 않는다)이다. 항목은 `scripts/kakao_engine.py` 머리말에 있다.
- 사람이 직접 쓰지 않는 계정은 `agent_only: true`로 둔다. 사람이 쓰는 계정에는 켜지 않는다(헷갈리는 창을 엔진이 닫을 수 있다).
- 보내기 전에 막을 규칙은 `send_guard` 검사 파일에 둔다. 보내는 코드를 복사해 두 벌로 만들지 않는다.
- 프로필 없이 고를 때는 `--bundle-id`·`--pid`와 그 계정의 `KAKAO_DB_KEY`·`KAKAO_DB_PATH`·`KAKAO_USER_ID`를 함께 준다.
- 시험 전송은 나와의 채팅이나 두 계정끼리의 방에만 한다.

### 8-6. 카톡 창과 사용자 화면

- 열려 있는 방에 글만 보내면 창 순서가 바뀌지 않는다. 창 열기·사진과 파일 시트·답장 메뉴·멘션·공지는 창을 앞으로 낸다. 자주 보내는 에이전트 전용 계정은 프로필 `keep_open`으로 방 창을 열어 둔다.
- 창을 낸 조작이 끝나면 보던 창을 가렸는지 본다. 사람이 쓰는 계정은 가렸으면 숨겼다 보여 아래로 내리고, 그래도 가리면 숨겨 둔다. 에이전트 전용 계정은 가렸을 때만 숨기고, 아무 창도 덮지 않을 때 뒤로 되돌린다(`kakao_engine.py --rest <프로필>`). 창은 닫지 않는다.
- 사용자가 그 카톡을 앞에 두고 쓰는 중이면 다른 방에 글만 넣는다(`FRONT_SAFE`·`FRONT_OPEN`). 나머지는 `--front-wait`초(기본 20) 기다렸다 `FAIL APP_IS_FRONT`로 멈춘다. 프로필 `front_borrow: true`면 키 입력이 멎었을 때 초점을 잠깐 빌려 하고 돌려놓는다.
- `FRONT_OPEN` 뒤 초점은 돌아왔는데 글자가 안 들어간 일이 한 번 있었다(원인 모름). 다른 앱으로 갔다가 Dock의 카톡 아이콘으로 돌아오면 풀린다. 걱정되면 프로필 `front_open: false`로 끈다.
- 다른 앱이 전체 화면이면 카톡 창을 읽을 수 없어 `FAIL OTHER_SPACE`로 멈춘다.
- `QUIET_TIMEOUT`·`APP_IS_FRONT`가 나면 억지로 다시 보내지 않는다.
- 엔진을 모듈로 불러 둔 프로그램은 스크립트를 고친 뒤 다시 켠다.
- 화면 키보드로 글자를 치는 맥은 [onscreen-keyboard.md](references/onscreen-keyboard.md)대로 설정을 켠다.

### 8-7. 공지 읽기 — `--notice`

- 공지 목록은 화면에서만 읽힌다. 방을 열 때마다 읽지 않고 시킬 때만 읽는다. 공지 항목은 `NOTICE_ITEM`, 나머지 글자는 `NOTICE` 줄이다. 게시글 공지는 본문 앞 100자까지만 나온다.

### 8-8. 없는 기능

- 오픈채팅 나가기·들어가기·방 안 프로필 바꾸기와 이모티콘 보내기는 없다. 폰에서 한다. 해 본 기록은 [unsupported.md](references/unsupported.md)에 있다.

### 8-9. 사용자의 입력기 조합을 끊지 않기 — `kakao-ime-watch.py`, `--ime-wait`

- **보통 키보드를 쓰는 맥에도 필요하다.** 카톡이 뒤에 있어도 「전송」을 누르는 순간 입력기가 카톡에 잠깐 붙어, 사용자가 다른 앱에서 치던 한글 단어의 조합이 끊긴다. 그래서 조합 중이 아닐 때만 누른다.
- 사람이 글을 치는 맥이면 조합 기록기를 띄운다. 친 글자는 적지 않는다.

```bash
mkdir -p ~/.cache/kakaocli-skill && cp scripts/kakao-ime-watch.py ~/.cache/kakaocli-skill/
/usr/bin/python3 ~/.cache/kakaocli-skill/kakao-ime-watch.py   # 계속 돈다. 로그인할 때 뜨게 하려면 이 명령을 LaunchAgent로 건다
```

- 상태 파일 `~/.cache/kakaocli-skill/ime.json`의 `beat`가 3초 안이면 돌고 있다. 기록기를 고치면 다시 복사하고 다시 띄운다. LaunchAgent 설정 예와 함정은 [send-details.md](references/send-details.md) §8-9에 있다.
- `--ime-wait`초(기본 90)씩 기다리고, 계속 치는 중이면 `FAIL IME_BUSY`로 멈춘다. 바로 다시 보내지 않는다.

---

## 점검

- [ ] 전체 디스크 접근 권한을 줬는가
- [ ] 빈 계정 해시(`31bca020...`)를 골라내고 활성 해시를 썼는가
- [ ] 조회를 `kakao_db.py`(§7)로 했는가 — kakaocli에 `--key`를 넘기면 열쇠가 프로세스 명령줄(`ps`·`pgrep -f`)에 보인다(§4)
- [ ] 키를 화면에 찍지 않았는가 — `--key`를 안 받는 스크립트(`extract-photos.py`)에 넘겨 usage 에러로 새지 않았는가. 샜다면 세션 .jsonl 치환까지 했는가(§4)
- [ ] 타임스탬프를 KST로 변환했는가 (`--json`은 UTC, `query`는 `'+9 hours'`)
- [ ] `text`가 `null`인 행을 방어했는가
- [ ] 발신자 이름이 필요하면 `NTUser` 조인을 썼는가
- [ ] **`GROUP BY m.logId`로 묶었는가** (안 묶으면 건수가 몇 배로 부풀려진다)
- [ ] 반복 조회라면 `KAKAO_DB_KEY`·`KAKAO_DB_PATH`를 env 파일(권한 600)에 두고 `--db`를 넘겼는가, 파일 내용을 화면에 찍지 않았는가(§7)
- [ ] 오픈채팅에서 누가 누구에게 답했는지 판정할 때 순서가 아니라 `scope=3`·`threadId`를 봤는가(§5)
- [ ] 큰 ID를 JS로 받는다면 `CAST(... AS TEXT)`로 받았는가, 보내는 중 임시 줄(`logId` INT64 최대)을 뺐는가(§5)
- [ ] 보낼 때 창이 열려 있고 입력칸이 비었는가, 실제 전송에 `--send`를 붙였는가, 처음이면 `--dry-run`부터, 성공은 `SENT_OK`(DB 확인)로만 판단했는가, 글은 `CONTENT SAME`까지 봤고 보낼 파일을 직전에 새로 썼는가(§8)
- [ ] 사진·파일은 `--photo`·`--attach`로 보냈는가(`--file`은 글), 시험 전송은 나와의 채팅에만 했는가(§8-1)
- [ ] 동영상이 파일로 갈지 동영상으로 갈지 `VIDEO` 줄(그 계정 「동영상 원본으로 보내기」)로 봤는가, 파일 크기가 그 계정 한도(톡클라우드 1GB·아니면 300MB) 안인가(§8-1)
- [ ] 보고에 일반 채팅은 「답장」, 오픈채팅은 「댓글」로 썼는가 — `REPLY_OK`의 `as`를 봤는가(§8-3)
- [ ] 창을 열기 전에 그 방이 남의 1:1 방이 아닌지 봤는가(열면 읽음 처리된다), 제목이 같은 방은 DB 대조(`nth`·이 방에만 있는 글·창 표시)나 `--open-hint`로 갈랐는가(§8-2)
- [ ] 카톡 창이 보던 창 위로 올라왔는지를 「맨 앞 앱 이름」이 아니라 창 순서 기록·`STAGE` 줄로 봤는가, `QUIET_TIMEOUT`·`APP_IS_FRONT`가 나면 억지로 다시 보내지 않았는가(§8-6)
- [ ] 사람이 글을 치는 맥이면 조합 기록기(`kakao-ime-watch.py`)가 돌고 있는가(상태 파일 `beat`가 3초 안), `FAIL IME_BUSY`가 나면 그 사람이 아직 치는 중이니 바로 다시 보내지 않았는가(§8-9)
- [ ] 답장은 `REPLY_OK`(DB 연결)로, 멘션은 `MENTION_OK`(DB mentions)로 판단했는가 — 「@이름」 글자를 붙여 넣지 않았는가(§8-3·8-4)
- [ ] 카톡을 둘 띄웠다면 `--profile`(또는 `--bundle-id`·`--pid`와 그 계정 DB 값)로 계정을 맞췄는가, 멘션은 `--mention-user`(사용자 ID)로 했는가(§8-4·8-5)
- [ ] 보내기가 느렸으면 출력 끝부분만 보지 말고 `~/.cache/kakaocli-skill/osa-times.log`(화면 스크립트 한 번마다 스크립트·모드·걸린 초·단계 한 줄, `kakao_engine.osa`가 씀다)로 어느 단계가 오래 걸렸는지 봤는가(§8-3)
- [ ] 화면 스크립트를 고치거나 새로 만들 때 System Events를 거치지 않고 `scripts/kakao-ax.js`로 직접 물었는가, 부르는 프로그램에 손쉬운 사용 권한이 있는가(§8)
- [ ] 이 기기 값(user ID·chatId·방 이름)을 SKILL.md가 아니라 `LOCAL.md`에 적었는가(§6)
- [ ] 사진을 찾고 있다면 — 로컬/Cache.db 말고 `scripts/extract-photos.py`(NTChatMessage type=2·27)로 받았는가. 4일 지난 건 410이라 사용자 캡처로 넘겼는가(§5)
