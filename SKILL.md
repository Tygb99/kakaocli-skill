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
- **손쉬운 사용** — `send`, `inspect`, 보내기 스크립트(§8)에만 필요

권한 부여는 사용자가 직접 해야 한다. 에이전트가 대신 켤 수 없다.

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

사용자의 마우스·키보드를 쓰지 않고(접근성으로 카톡에 직접 묻고 누른다 — System Events를 거치지 않는다, `scripts/kakao-ax.js`) 채팅 창으로 글·사진·파일·답장·멘션을 보낸 뒤, DB에 내 메시지가 생겼는지로 성공을 판정한다. 앱 활성화·다른 앱 창 올리기·클립보드는 쓰지 않는다. 카톡 창은 보통 사용자가 보던 창 **아래에서** 열리고 조작된다 — 다만 사용자의 마지막 마우스 누름이 손쉬운 사용 화면 키보드 위였으면 새로 나오는 창이 보던 창 위에 놓인다. 그때는 잠깐(10초) 기다려 보고 그래도 진행하되, 가리면 조작이 끝나는 즉시 카톡을 숨긴다. 사람이 쓰는 계정에서 숨겨 둔 카톡은 보낼 때만 잠깐 보이고 다시 숨긴다. 에이전트 전용 계정의 카톡은 숨기지 않고 뒤에 둔다(§8-6). 창이 닫혀 있으면 본창 목록에서 열고(§8-2) 보낸 뒤 닫는다. 사진·파일은 「파일전송」 단추로 뒤에서 보낸다(§8-1). 답장은 §8-3, 멘션은 §8-4, 카톡 앱을 둘 쓸 때의 계정 설정(프로필)은 §8-5, 카톡 창이 보던 창을 가리는 시간을 줄이는 규칙은 §8-6, 공지 읽기는 §8-7.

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
| `STAGE {…}` | 끝 줄 바로 앞에 나오는 창 정리 결과(§8-6): `CLEAR`·`LOWERED`, 보던 창을 가려 숨겼으면 `HIDDEN_COVERED`(에이전트 전용 계정이면 덮지 않을 때 뒤로 되돌린다), 숨겨져 있던 앱을 다시 숨겼으면 `REHIDDEN` |
| `RAISE waited=…s for=…` | 창을 앞으로 내는 일 앞에서, 사용자가 보통 창을 누르기를 그만큼 기다렸다(§8-6, 한 실행에 `--raise-wait`초까지) |
| `RAISE_RISK <까닭> <일>` | 창이 위로 올 수 있어 입력을 확인했다. `typing_wait`는 추가로 기다린 초, `capped=1`은 입력 중에 한도에 닿아 그대로 진행했다는 뜻이다. `0.00s capped=0`은 추가 대기 없이 진행했다는 뜻이다. |
| `COVER_HIDDEN covered=N` · `COVER_LOWERED` | 조작 한 단계가 끝난 직후 카톡 창 N개가 보던 창을 가리고 있어 카톡을 숨겼다 / 숨겼다 보여 아래로 내렸다(§8-6) |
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

- `kakao-send-ui.js`(JXA)는 창의 scrollArea 안 `textArea`(description `메시지 입력`)와 `button 전송`만 바로 짚는다(약 0.2초). **창 전체 접근성 트리를 훑지 마라** — 필요한 요소만 묻는다(예전 System Events 길로 창 전체를 읽으면 25~30초, 목록 행을 훑으면 150초가 넘었다).
- **화면 스크립트는 System Events를 거치지 않는다 — 전부 접근성 C 호출로 카톡에 직접 묻는다**(2026-12-09). 일곱 스크립트(`kakao-*-ui.js`)가 머리에서 공용 도우미 `scripts/kakao-ax.js`를 읽어 들인다(같은 폴더, 다른 곳에 두었으면 환경변수 `KAKAO_AX_LIB`) — 대상 앱 찾기, 창·입력칸·단추·메뉴 찾기, 값 넣기·누르기, 앱 숨기기·보이기, 맨 앞 앱 판정이 다 여기 있다. 새 화면 스크립트도 이 도우미로 쓴다.
  - 실측(같은 일을 두 길로, 읽기만): 화면 스크립트가 하는 질의 26단계 합계가 사람이 쓰는 계정(본창 목록 661줄) 11.2초 → 2.8초, 에이전트 계정(34줄) 4.5초 → 1.1초. 창 표시(방 종류·인원·이름·시각) 읽기 182줄 20.1초 → 4.1초(값은 글자까지 같음). 본창 목록 661줄 이름 전체 읽기 약 80초 → 9초. 맨 앞 앱 묻기 한 번 0.03~0.5초 → 0.001초.
  - **손쉬운 사용 권한의 주인이 바뀐다.** System Events를 거칠 때는 System Events가 그 권한을 갖고 있었다. 직접 묻는 길은 이 스크립트를 띄운 프로그램(터미널 앱, 감시를 돌리는 프로그램)에 손쉬운 사용 권한이 있어야 한다. 없으면 창이 하나도 안 읽혀 「창이 닫혀 있다」로 잘못 보이므로, 도우미가 먼저 보고 `NO_AX_PERMISSION`으로 멈춘다.
  - 접근성 호출 하나가 대답을 기다리는 시간은 10초로 건다(카톡이 멈춰도 끝없이 기다리지 않는다). 말풍선 메뉴를 여는 호출만 1초다 — 메뉴가 떠 있는 동안 카톡이 그 호출에 대답하지 않을 수 있어, 메뉴가 떴는지는 따로 본다.
  - 값을 못 읽은 것과 빈 값을 가른다. 입력칸 값을 못 읽었을 때 빈 칸으로 보면 사용자가 치던 글을 덮어쓴다 — 못 읽으면 오류로 멈춘다(`boxText`가 null).
  - 「맨 앞 앱」은 물을 때마다 실행 중인 앱 정보를 새로 받아 본다. `NSWorkspace`가 들고 있는 값은 스크립트 안에서 낡는다(271번 중 35번이 실제와 달랐다).
  - 처음 드러난 곳은 초점 요소(`AXFocusedUIElement`)였다(2026-12-08). System Events는 돌려줄 참조(예: `window "방" → scroll area 2 → text area 1`)를 만들려고 앱의 창들을 앞에서부터 하나씩 훑는다(System Events 샘플: 자기 함수 재귀 + `AXUIElementCopyAttributeNames`·`CopyAttributeValue`). 그래서 초점 창보다 앞 차례에 본창(목록 줄 수백 개)이나 말풍선이 많은 창이 있으면 한 번에 수십 초가 걸린다 — 2026-12-08 실측: 사람이 쓰는 계정(본창 661줄, 초점 창 말풍선 408줄이 본창 뒤 차례) 47.5초, 같은 계정 초점이 맨 앞 창(55줄)일 때 4.0초, 에이전트 계정(본창 34줄) 1.5초, 직접 읽기는 두 계정 모두 약 0.1초(창 자리까지 읽는 단계 전체). 창(`AXFocusedWindow`)은 앱 바로 아래라 System Events로도 수십 ms다. 다른 속성도 「요소를 돌려주는」 것을 앱에서 읽으면 같은 일이 생길 수 있다.
- **「전송」은 켜진 뒤에 누른다**(`pressWhenEnabled`, 2026-12-09). 카톡은 입력칸 값이 바뀐 뒤 「전송」 단추(`AXEnabled`)를 조금 늦게 켠다 — 값을 넣고 0.1초 뒤에도 꺼져 있다가 약 0.05초 뒤 켜졌다. 꺼진 단추를 누르면 오류도 없이 아무 일도 안 일어나 글이 칸에 그대로 남고 `NOT_IN_DB`가 난다. 예전 System Events 길은 호출이 느려(한 번 약 0.5초) 우연히 피했고, 직접 묻는 길로 바꾼 뒤 짧은 글에서 드러났다. 글·답장·멘션 스크립트가 모두 켜질 때까지(최대 3초) 기다렸다 누르고, 기다린 시간을 `waitMs`로 찍는다. 새 화면 스크립트도 값을 넣고 누르는 단추는 이 도우미로 누른다.
- 카카오톡은 `AXPress`에 오류를 돌려줘도 실제로 보낸다. 그래서 성공은 DB(내 `authorId`, 누른 시각 이후, 앞 40자 일치)로만 판단한다. UI 단계가 `VALUE_MISMATCH`·`AX_ERROR`·`UI_TIMEOUT` 등으로 실패해도 입력칸에 남은 우리 글을 비우고 DB를 6초 더 본다. `NOT_IN_DB`가 나오면 **다시 보내기 전에 DB로 그 방을 먼저 확인한다**(중복 전송 방지).
- **`SENT_OK`·`REPLY_OK`는 나갔다는 것만 보여 준다.** 그래서 보낸 뒤 DB에 남은 글 전체를 파일과 글자 대조해 `CONTENT SAME`을 찍는다(멘션 글은 끝이 파일 글과 같은지). 단 파일 자체가 낡은 글이면 낡은 글이 SAME으로 나간다 — 앞서 보낸 글을 고쳐 다시 보낼 때 옛 변수·옛 파일을 그대로 써서 같은 글이 두 번 나간 일이 있다. 보낼 글은 보내기 직전에 새 파일로 쓰고, 미리보기(`PREVIEW 글`)로 내용을 확인한 뒤 `--send`.
- **창 이름과 `--chat-id`가 같은 방인지는 스크립트가 미리 모른다**(창 제목은 방 이름뿐이다). 같은 이름 창이나 나와의 채팅(내 이름)과 상대 1:1을 헷갈리면 글이 다른 방으로 간다. 그럴 때는 `--chat-id` 방에서 안 보인 뒤 내 새 글을 다른 방에서 찾아 `FAIL WRONG_ROOM chat=<실제 방>`으로 알린다.
- 창 제목은 방 이름 그대로다(나와의 채팅은 내 이름 — DB에서는 `NTChatRoom.type=5`인 방). 닫힌 창은 보낼 때 알아서 연다(§8-2, 열기만 하려면 `--open-only`). 카카오톡을 재시작하면 열린 채팅 창이 모두 닫힌다.
- **보내는 UI 동작은 한 번에 하나만.** 같은 앱에 두 프로그램이 동시에 보내면 입력칸·주 창이 섞인다. `kakao-send.py`가 앱마다 잠금 파일 하나로 줄 세운다 — 화면 스크립트(`kakao-*-ui.js`)를 따로 부르는 프로그램을 만들지 말고 이 파일을 부른다.
- **기본은 미리보기다** — 실제 전송은 `--send`가 있을 때만(남에게 닿는 스크립트는 기본이 미리보기). 처음 쓰는 방·창이면 `--dry-run`부터. 실제 전송은 사용자가 시킨 글만 한다.
- 권한: 손쉬운 사용(osascript를 부르는 앱 — 없으면 `FAIL NO_AX_PERMISSION`), 전체 디스크 접근(DB 확인).
- `메시지 입력`·`전송`은 한국어 UI에서 확인한 이름이다. 다른 언어 UI면 `kakao-send-ui.js`의 두 문자열을 바꾼다.
- JXA 메모: `app.read(path, {as:'utf8'})`는 null을 준다 → `$.NSString.stringWithContentsOfFileEncodingError`로 읽는다.

### 8-1. 사진·파일은 「파일전송」 단추로 뒤에서 보낸다 — `kakao-attach-ui.js`(묶음도 여기서 함께 고르기)

- **기본 길(뒤에서)**: 채팅 창의 「파일전송 ⌘O」 AXPress → 열기 시트 → 사이드바 「다운로드」 선택 → 그 이름의 파일을 골라 「열기」(계층 보기는 그 열 목록의 `AXSelectedChildren`, 목록 보기는 목록의 `AXSelectedRows`를 AX C API로 바꿔 고른다) → 확인 시트 「N개 전송」. 마우스·키보드·클립보드를 쓰지 않고 카톡을 앞으로 띄우지 않는다. 시트는 채팅 창에 붙는다. 2026-11-18 사진 1장 시험에서는 맨 앞 앱·창이 유지됐지만, 2026-12-07 입력 중 시험에서는 앞 앱·입력 초점을 유지한 채 시트와 채팅 창이 그 위로 올라왔다.
- **사진 여러 장 묶음도 이 길로 된다**: `kakao-attach-ui.js <창> send a.png b.png …`처럼 이름을 여러 개 주면 열기 시트에서 한 번에 함께 골라(계층 보기는 그 열 목록 `AXSelectedChildren`에, 목록 보기는 `AXSelectedRows`에 배열을 AX C API로 넣는다) 「N개 전송」을 누른다. 카톡이 「사진 N장」 묶음 하나(type 27)로 보낸다 — 2026-11-24 복제본 카톡의 나와의 채팅에 2장·4장(계층 보기, 닫힌 창을 연 뒤 포함) 모두 type 27, 맨 앞 앱·맨 위 창 그대로, 클립보드 안 씀. 「묶어보내기」 안내 시트가 뜨면 「확인」을 누른다(아직 한 번도 안 떴다). 목록 보기도 된다: 2026-11-24 복제본 카톡 나와의 채팅에 2장 두 번 type 27, 1장 type 2, 맨 앞 앱·맨 위 창 그대로(예전엔 System Events로 `AXSelectedRows`를 넣어 무시됐다 — 2026-10-18).
- **함정 — 목록 보기 줄을 System Events로 읽으면 줄마다 약 0.5초다.** 다운로드에 392개가 있을 때 20줄에 9.99초라 한 번 훑는 데 3분이 넘어 120초 제한에 끊겼다(2026-11-24). 그래서 목록 보기 줄 이름은 AX C API로 읽는다(392줄 1.3초).
- `kakao-send.py`도 이어진 `--photo` 2장 이상을 이 길로 한 번에 넘겨 묶음 하나로 보낸다(2026-11-24 카톡 앱 나와의 채팅 2장: 계층 보기·목록 보기 각 한 번 type 27).
- **파일 여러 개도 한 번에 보낸다**: 이어진 `--attach`를 열기 시트에서 함께 골라 확인 시트 「N개 전송」을 한 번 누른다. 카톡은 파일마다 글을 하나씩 만든다(묶음 말풍선은 사진만). 2026-12-08 에이전트 전용 계정 나와의 채팅에 글 파일 1개 + mp4 1개를 한 시트로: 「2개 전송」 한 번 → type 18 하나·type 3 하나, 3초 간격(한 번). 예전에는 하나씩 보냈다(앞 것이 DB에 들어온 뒤 다음 것) — 함께 고르기가 안 된다는 근거는 없었다. 카톡 설정 「파일 전송 시 확인하고 보내기」가 켜져 있어야 확인 시트가 뜬다(이 길은 그 시트의 「N개 전송」을 누른다).
- **빈 파일·큰 파일은 화면 전에 막는다.** 카톡은 빈 파일을 확인 시트에서 「전송 불가 — 비어 있는 파일」로 뺀다(사용자 화면 2026-12-08) → `FAIL EMPTY_FILE`. 업로드 한도는 톡클라우드 사용자 1GB, 그 외 300MB(사용자 2026-12-08) → 넘으면 `FAIL TOO_BIG`. 톡클라우드 여부는 그 계정 DB `NTSetting`의 `drawer_userinfo`(JSON) `plus`다. 단위(1000·1024)는 재지 않아 작은 쪽(1000 단위)으로 막는다. 이 맥의 계정별 값은 `LOCAL.md`.
- **함정 — 계층 보기 항목의 `AXOpen`(더블클릭)은 먹다 말다 한다.** 2026-11-23 mp4 한 파일로 같은 `AXOpen`이 18번 중 4번만 확인 시트를 띄웠다 — 3번 연달아 된 바로 뒤 10번 연달아 아무 일도 안 했다(열기 시트가 그대로 남아 `NO_CONFIRM_SHEET`, 시작 폴더가 「다운로드」든 다른 폴더든, 맨 앞 앱·`restoreFront`와도 상관없었다). System Events로는 항목을 고를 수도 없다(항목에 `AXSelected`가 없고, 목록의 `AXSelectedChildren`에 넣으면 「유형을 변경할 수 없습니다」). 그래서 `kakao-attach-ui.js`는 JXA의 AX C API(`AXUIElementSetAttributeValue`)로 그 열 목록의 `AXSelectedChildren`을 그 항목으로 바꾼 뒤(돌려주는 값은 -25205여도 실제로 골라진다) 「열기」가 켜지면 누른다 — 고친 뒤 dry-run 2번·전송 1번 모두 확인 시트까지 갔다(7~8초).
- **mp4가 동영상으로 가느냐 파일로 가느냐는 그 계정 설정이 정한다** — 「설정 → 채팅 → 채팅 옵션 → 동영상 전송 시 원본으로 보내기」(DB `NTSetting` `send_useoriginalvideo`). 켜져 있으면 파일(type 18, 크기 원본 그대로), 꺼져 있으면(줄이 없으면 꺼진 것) 동영상(type 3). 근거(2026-12-08 DB 대조): 켜진 계정에서 그 설정을 바꾼 뒤 맥으로 보낸 mp4 5개가 모두 type 18, 그 전과 꺼진 계정 7개는 모두 type 3, 꺼진 계정에 이 길로 보낸 mp4도 type 3. `kakao-send.py`는 보내기 전에 `VIDEO <이름> → …` 줄로 알리고, `--attach`한 동영상은 type 3·18 둘 다 성공으로 본다. 설정은 사람이 정한다 — 스크립트는 바꾸지 않는다.
- **열기 시트는 늦게 뜰 수 있다 — 12초까지 기다리고, 포기할 때는 시트를 남기지 않는다.** 2026-12-08 숨겨 둔 앱을 보인 직후 「파일전송」을 누르자 시트가 약 5초 뒤에 떴다. 그때는 4초만 기다렸고 오류로 끝나면서 시트가 열린 채 남아 사용자 화면에 떴다(사진은 안 나감). 지금은 단추가 오류를 돌려줘도(카톡은 그래도 누른다) 시트를 12초까지 기다리고, 끝내 안 뜨거나 도중에 오류가 나면 열려 있거나 뒤늦게 뜨는 시트를 「취소」로 닫은 뒤 실패로 끝낸다(출력 `lateSheet`: `CANCELLED`·`NO_SHEET`·`SHEET_LEFT`). 「N개 전송」을 누른 뒤에는 시트를 건드리지 않는다(`SEND_PRESSED` — 닫히는 중인 확인 시트의 「취소」를 누르면 보낸 것이 취소될 수 있다). 고친 뒤 숨겨 둔 앱에서 시작한 사진 고르기 시험(열었다 취소) 1번은 시트가 제때 떠 `CHECK_OK`였다.
- 열기 시트는 마지막에 쓴 폴더·보기 방식으로 열린다. 계층 보기와 목록 보기를 다루고, 아이콘·갤러리 보기면 보기 방식을 바꾸지 않고 `NO_FILE_VIEW`로 멈춘다. 경로 입력(⇧⌘G)은 카톡 PID로 키를 보내도 먹지 않았다 — 그래서 파일은 `~/Downloads` 바로 아래에 있어야 한다(아래 복사 규칙). 이 길을 쓰면 열기 시트가 기억하는 폴더가 「다운로드」로 바뀐다.
- **열기 시트 보기 방식은 앱별이 아니라 맥 전체 설정이다**(`defaults -g`의 `NSNavPanelFileListModeForOpenMode2`·`NSNavPanelFileLastListModeForOpenModeKey`). 한 앱에서 바꾸면 다른 앱 열기 창도 그 보기로 열린다 — 2026-11-24 복제본 카톡에서 목록 보기로 바꾼 동안 카톡 앱 열기 시트도 목록 보기로 열렸다. 스크립트는 보기를 바꾸지 않는다. 시험으로 바꿔야 하면 시트의 `AXMenuButton`(도움말 「아이콘, 목록 또는 계층으로 보고…」, 설명이 지금 보기 이름) AXPress → 그 아래 `AXMenu`의 「아이콘」·「목록」·「열」(계층 보기) AXPress, 끝나면 원래 보기로 되돌린다.
- 다른 앱의 창을 `AXRaise`하거나 앱을 다시 활성화하는 `restoreFront`는 쓰지 않는다. 카톡 대상만 조작한다. 앞 앱 이름이 같다는 것만으로 입력 초점도 같다고 판정하지 않고, 실제 전송 때 입력 요소와 창 겹침을 함께 측정한다.
- **예전 `--paste` 호출은 「파일전송」 길로 처리한다.** 클립보드를 덮어쓰고 카톡을 활성화하던 `kakao-clip-ui.js` 경로를 제거했다. 파일전송이 실패하면 그 단계에서 멈추며 활성화 방식으로 재시도하지 않는다.
- 파일은 `~/Downloads` 아래에서 고른다. `kakao-send.py`가 다른 곳의 파일을 **같은 이름으로 `~/Downloads`에 잠깐 복사**하고 끝나면 지운다. 이름을 바꾸지 않는 것은 받는 사람에게 파일 이름이 그대로 보이기 때문이다. `NOT_IN_DB`면 복사본을 남겨 두고 경로를 알려 준다.
- 이어진 `--photo`는 한 번에 함께 골라 묶음 하나로, 이어진 `--attach`도 한 번에 함께 골라 「N개 전송」 한 번으로 보낸다. 사진과 파일이 번갈아 있으면 적은 순서를 지키려고 따로 보낸다. 예전 `--paste`도 동일하다.
- `파일전송`·`다운로드`·`열기`·`편집`·`붙여넣기`(또는 `Paste`)·`메시지 입력`·`취소`·`N개 전송`·`확인`은 한국어 UI에서 확인한 이름이다.

### 8-2. 닫힌 창 열기 — `kakao-open-ui.js` (기본 동작, `--open-only`, `--no-open`)

- **창 제목과 `--open-hint`를 몰라도 된다.** `kakao-send.py`가 `--chat-id`로 DB에서 방 종류와 창 제목을 읽는다(`kakao_engine.room_info`): 오픈채팅은 방 이름, 1:1은 상대 이름, 나와의 채팅은 내 이름, 내 오픈프로필로 온 1:1은 상대 이름 + 거쳐 갈 줄(via, 내 오픈프로필 이름). 못 정하면 `--window`로 준다.
- **제목이 같은 방이 둘이면(쌍둥이)** — 예: 같은 이름의 오픈채팅 둘, 같은 사람과의 보통 1:1과 오픈프로필 1:1 — 창 제목만으로는 못 가린다. 세 가지로 막는다. ① 본창 목록에서 줄을 고를 때: 줄의 미리보기 글(그 방 마지막 글 첫 줄 앞 24자, 다른 쪽 방에 그 말이 없을 때) → 줄의 시각 글자 → DB 차례로 「위에서 몇 번째 줄」(`nth`) 순으로 고른다. ② 창을 연 뒤(그리고 이미 열려 있던 그 제목 창도): DB에서 고른 「이 방에만 있는 최근 글」(최근 글자 글 20개 가운데 제목이 같은 다른 방에는 없는 글)과 똑같은 말풍선이 창 안에 있는지 대조한다. 그런 글이 없거나 창에 없으면 **창에 보이는 다른 표시를 DB와 대조한다**(`kakao_engine.room_marks` ↔ `kakao-stage-ui.js`의 `readMarks`·`judge`): 방 종류(머리글 단추 — 보통 1:1은 「페이스톡」, 오픈채팅과 오픈프로필 1:1은 「댓글」, 나와의 채팅은 「채팅방 서랍」 ↔ `NTChatRoom.type`·`linkId`), 인원 수(「대화상대 N명」 ↔ `activeMembersCount`), 말풍선 위 보낸 사람 이름(↔ `NTUser` 이름들), 글 시각(날짜 줄 + 말풍선 시각 ↔ `sentAt`). 창에서 읽힌 표시가 하나라도 이 방 DB 값과 어긋나면 이 방이 아니고, 제목이 같은 다른 방마다 그 방과 다른 표시가 하나 이상 읽혀야 이 방으로 본다. 미리 본 차이는 `TWIN_MARKS <다른 방>=<표시>`, 창에서 맞은 근거는 `TWIN_CHECKED <근거>`(예: `text`, `kind,times`)로 찍힌다. 다른 방의 창이면 보내지 않고 닫는다(`TWIN_OPENED_WRONG`) — 프로필이 `agent_only`면 같은 이름 줄을 번갈아 열어 다시 확인하고, 사람이 쓰는 계정이면 더 열지 않고 멈춘다(이미 열려 있던 창이 다른 방이면 닫지 않고 `FAIL TWIN_WINDOW_OPEN`, 고를 말도 차례도 없으면 열지 않고 `AMBIGUOUS_TWIN`). ③ 그런 글도 없고 창 표시까지 같으면(예: 글이 하나도 없는 같은 이름 1:1 둘) 가릴 방법이 없으므로 화면을 건드리기 전에 `FAIL TWIN_NO_UNIQUE_TEXT`로 멈춘다.
  - 2026-12-07 실측(제목이 「테스트」인 방 둘, 같은 사람과의 1:1 둘): 두 방의 마지막 글이 같은 분에 오고 한쪽만 안 읽음이면 시각 글자도 차례도 못 정한다(「안 읽은 방 먼저」 정렬 설정이 DB에 없다). ②가 없던 때 이 경우에 글이 옆 방으로 한 번 나갔고(`FAIL WRONG_ROOM`으로 뒤늦게 알림), ②가 「창의 마지막 글 하나」만 대조하던 때 두 방의 마지막 글을 일부러 같게 만든 경우에 한 번 더 나갔다(다른 방 창에서도 「같다」고 나온다). 잘못 연 방은 읽음 처리돼 목록 차례가 바뀌는데 그 반영이 DB보다 늦을 때가 있어, 차례(`nth`)만 믿고 다시 열면 같은 방이 또 열렸다 — 그래서 미리보기 글을 먼저 쓴다.
  - 2026-12-08 창 표시 대조를 더한 까닭과 실측: 실제 기록에서 `TWIN_NO_UNIQUE_TEXT`가 난 적은 없다(12-07 시험의 `TWIN_OPENED_WRONG`뿐). 하지만 사람이 쓰는 계정의 제목이 같은 방 32개 가운데 6개는 글자 글이 0개(통화 기록 같은 글만)라 그때까지는 ③으로 멈추던 방이었다 — 이제 DB 대조로 모두 갈린다(글 시각, 일부는 방 종류·이름도). 에이전트 계정 열린 창 4개의 말풍선 시각 128개는 모두 DB 값과 같았다. 에이전트 계정에서 「이 방에만 있는 글」을 일부러 비우고 시험한 결과는 작업기록 `2026-12-08-20-56-26-카톡-쌍둥이방-확인-고치기/결과.md`. 사람이 쓰는 계정의 글 0개 방은 남의 1:1이라 창을 열어 보지 않았다 — 통화 기록 줄에도 시각이 보이는지는 아직 모른다(안 보이면 읽힌 표시가 모자라 멈춘다).
- 이번에 엔진이 연 창은 보낸 뒤 닫는다. 프로필 `keep_open`이 true면(사람이 안 쓰는 계정) 열어 둔다 — 다음부터 창을 새로 열 일이 없어 빠르다. `--keep-open`은 이번만 열어 둔다.
- 본창 목록의 검색 칸이 열려 있으면 닫고 찾는다. 사용자가 그 카톡을 쓰는 중에 열 때는 Return을 보내기 직전에 키 입력이 여전히 멎어 있는지 한 번 더 본다(`NOT_QUIET`면 열지 않는다, §8-6).

- 순서(실측): 메뉴 「창 → 채팅」 AXPress(본창을 채팅 탭으로) → 본창 목록에서 첫 글자칸이 창 제목과 같은 줄을 찾는다(카톡 26.10.0부터 첫 글자칸 앞에 방 종류가 붙어 「오픈채팅, <방 이름>」·「나와의 채팅, <내 이름>」으로 나온다 — 그 두 말을 떼고도 맞춰 본다, 2026-11-25 실측. 없으면 목록을 다른 쪽으로 바꿔 한 번 더) → **그 줄을 선택하고 Return을 카톡 PID에만 보낸다**(목록에서 한 번 클릭 → Return과 같은 길) → 그 제목의 창이 생겼는지 확인 → 목록을 바꿨으면 처음 쪽으로 되돌린다. 마우스·클립보드를 쓰지 않고 카톡을 앞으로 띄우지 않는다.
- **줄 찾기는 목록을 다 읽지 않는다.** 느린 것은 카톡이 화면 밖 줄을 처음 만들어 내주는 쪽이다 — 줄 하나에 약 14ms, 661줄을 다 읽으면 9.0초(2026-12-09 실측. 예전 System Events 길은 약 80초였다). 그래서 출발점에서 위아래로 한 줄씩 넓혀 가며 읽고, 찾을 만큼 찾으면 멈춘다. 출발점은 둘이다: `kakao-send.py`가 DB로 짐작해 6번째 인자 `near`로 넘기는 줄 번호와, 지난번에 적어 둔 그 방의 줄 번호. 얼마나 찾으면 멈추는가: hint까지 맞는 줄이 나오면 그 줄 하나, `near`만 있으면 1개(찾은 줄 위아래 2줄에 같은 이름이 또 있는지만 더 본다). `nth`(k/n)로 고를 때와 출발점이 없을 때는 끝까지 읽는다 — 같은 이름 줄을 다 세어야 「정확히 n개」인지, 하나뿐인지 안다(n개를 찾은 데서 멈추면 DB가 세지 않은 같은 이름 줄이 더 있을 때 엉뚱한 줄을 고른다). 출발점이 빗나가도 넓혀 가다 보면 결국 다 읽으므로 따로 「다시 다 읽기」가 없다. 실측(661줄 목록, 24번째 줄의 방): 짐작이 맞으면 0.40초(6줄 읽음), hint로 0.63초, 짐작이 300번째로 빗나가도 적어 둔 줄이 맞으면 0.40초(5줄), 적어 둔 것 없이 300번째로 빗나간 짐작이면 7.6초(556줄), 출발점 없이 끝까지 9.0초. 이름이 같은 방(쌍둥이)은 예전처럼 그쪽 목록을 끝까지 읽는다(661줄이면 약 9초, 61줄이면 약 1초 — 예전 System Events 길은 661줄에 약 80초).
- **읽은 줄 번호는 적어 둔다**(환경변수 `KAKAO_LIST_CACHE`, 없으면 `~/.cache/kakaocli-skill/list-rows.json`). 방 이름이 아니라 이름의 지문(해시)과 줄 번호만 남긴다 — 찾은 방은 그 줄 번호를, 끝까지 읽었으면 모든 줄을. 미리 읽어 두려면 `kakao-open-ui.js '' index`(지금 보이는 쪽 목록을 끝까지 읽어 적기만 한다, 아무것도 누르지 않는다). 새 글이 오면 목록 차례가 바뀌어 적어 둔 번호는 낡는다 — 그래서 정답이나 개수의 근거가 아니라, DB 짐작이 빗나갔을 때의 또 하나의 출발점으로만 쓴다. 실측 한 번(새벽, 15.7분 사이): 이름이 하나뿐인 585줄이 모두 같은 자리였다(낮에는 더 많이 밀릴 것이다 — 재지 않았다). 본창 목록 순서(2026-11-18 앱 목록과 DB 대조): 묶음 줄(조용한 채팅방 type 10000, 댓글 모아보기 10001) → 상단 고정 방(`pin` 0 이상, 큰 값 먼저) → 나머지는 `NTChatRoom.lastUpdatedAt` 내림차순, 「안 읽은 방 먼저」 정렬이면 안 읽은 글이 있는 방이 그 안에서 먼저. 이 정렬 설정 값은 DB 설정 표(`NTSetting`)에 없어서 두 경우의 줄 번호를 둘 다 넘긴다(출력 `near.guess`). `vtype = 1`인 방은 본창 목록에 없다 — 조용한 채팅방이나 오픈프로필 묶음(type 9999, linkId가 같은 type 3 방들) 안에 들어 있다. 그 가운데 내 오픈프로필로 온 1:1은 프로필 줄 → 대화 목록 창을 거쳐 연다(아래 「오픈프로필로 온 1:1 대화」 항목 — 2026-12-07 글 전송 여러 번, 12-08 창만 열기 1번 `OPEN_OK … OPENED`). 「조용한 채팅방」 안의 방만 `ROOM_IN_FOLDER`로 바로 멈춘다 — 여는 길을 아직 만들지 않았다(2026-11-18 본창의 「조용한 채팅방」 줄을 골라 Return으로 제목이 「조용한 채팅방」인 목록 창을 열어 줄 이름까지는 읽었고, 그 안의 방 창을 연 적은 없다).
- **우클릭 메뉴(`AXShowMenu` → 「채팅방 열기」)는 쓰지 않는다.** 목록 줄 선택 → Return은 선택된 줄이 그 방 하나이고 본창이 카톡의 주 창이며 초점이 본창 목록에 있을 때만 카톡 PID로 보낸다. 확인이 안 되면 키를 보내지 않고 `RETURN_<단계>`로 멈춘다. 화면 밖 줄도 선택되므로 스크롤할 필요가 없다. 다른 앱의 창을 올려 복구하지 않는다. 창 열기 중 앞 앱·입력 초점과 실제 창 겹침은 각각 측정한다.
- **카톡 설정 「오픈채팅 목록 분리」(설정 > 채팅 > 채팅방 관리)에 따라 본창 목록 모양이 다르다.** 값은 DB `NTSetting`의 `openchatlist_issperated`(카톡 철자 그대로, `boolValue` 1=분리) — 2026-11-18 설정을 끄자 이 값이 0이 되고 `updatedRefAt`이 누른 시각으로 바뀌었다. 앱 plist에는 없다. 꺼져 있으면 채팅 탭에 「오픈채팅」 단추가 없고 한 목록에 다 있다(실측 704줄 = 채팅 655 + 오픈채팅 49) — 바꿀 것이 없다(출력 `listSide: "none"`).
- **분리가 켜져 있으면 「채팅」·「오픈채팅」 두 쪽 중 한쪽만 보인다.** 「창 → 채팅」은 채팅 탭으로만 옮기고 지금 보이는 쪽은 그대로 두어, 오픈채팅 쪽(한 기기 49줄)일 때는 1:1·일반방·나와의 채팅 줄이 없다(예전 판은 여기서 `NOT_IN_LIST`로 멈췄다). 그래서 그 방 쪽부터 찾고, 없으면 본창의 `AXButton 채팅`·`AXButton 오픈채팅` 중 다른 쪽을 AXPress해 다시 찾는다. 그 방 쪽은 `kakao-send.py`가 `--chat-id`의 `NTChatRoom.linkId`(0보다 크면 오픈채팅)로 정해 5번째 인자 `side`로 넘긴다(env에 열쇠가 있을 때만, 없으면 지금 쪽부터). 그쪽 목록을 끝까지 읽어도 없으면 그쪽엔 없다고 본다(661줄에 약 9초 — 2026-12-09. 예전 System Events 길은 655줄에 약 83초였다). `kakao-send.py`는 창 열기를 240초까지 기다린다.
- 누르기 전에 스크롤이 멈췄는지(줄 y를 0.3초 간격으로 두 번 읽어 같은지, 아니면 `ROW_NOT_SETTLED`)와 그 자리 줄 이름이 여전히 창 제목인지(아니면 `ROW_MOVED` — 새 글이 오면 목록 순서가 바뀐다) 다시 본다. 눌렀는데 그 제목 창 대신 다른 창이 생기면 `OPENED_OTHER_WINDOW`와 그 창 이름(`other`)을 낸다 — 2026-11-18 704줄 목록 시험에서 나와의 채팅을 열려다 다른 오픈채팅 창이 뜨고 그 제목 창은 안 열린 일이 한 번 있었다(같은 때 다른 프로그램도 본창을 읽고 있어 원인은 가리지 못했다). 그 방은 읽음 처리됐을 수 있으니 보고에 적는다. 보이는 쪽은 목록 이름 옆 ▼ 그림(`AXImage` 설명 `common icon triangledown dark`)의 x가 「오픈채팅」 단추 x보다 크면 오픈채팅이다(실측 채팅 127·오픈채팅 211, 단추 152). **단추의 AXHelp 「채팅 목록 전환」은 목록을 바꿔도 그대로 남을 때가 있어 판정에 쓰지 않는다**(2026-11-18 실측: 목록은 0.3초 안에 바뀌었는데 도움말은 어느 쪽이든 「오픈채팅」 단추에 붙어 있었다). 출력 `listSide`(처음 쪽)·`listSwitched`(바꾼 쪽)·`listRestored`(되돌렸는지). 바꾼 뒤 ▼가 옮겨 가지 않으면 `LIST_NOT_SWITCHED`. ▼ 설명의 `dark`는 어두운 화면에서 본 값이라 스크립트는 `common icon triangledown`으로 시작하는지만 본다.
- 줄 이름은 줄마다 첫 글자칸 하나만 읽는다(줄 → 칸 → 첫 글자칸, 줄당 접근성 호출 4번). 미리보기 글은 hint를 맞춰 볼 줄에서만 읽는다.
- 화면 밖 줄도 줄 선택 → Return으로 열린다(스크롤하지 않는다). 참고: 표가 32767px(74px 줄로 약 440줄)를 넘으면 AX가 주는 y·높이가 16비트로 접혀 나온다(2026-11-18 704줄 목록: 표 높이 -13438, 마지막 줄 y -13162 — 진짜 값에서 65536을 뺀 값). 줄을 좌표로 다룰 일이 생기면 두 좌표의 차이를 65536으로 펴서 쓴다.
- **같은 이름 줄이 둘이면 `AMBIGUOUS`로 멈춘다.** 흔한 경우는 나와의 채팅 — 줄 이름이 내 이름이라 내 오픈프로필 줄과 겹친다. 줄의 배지 이미지 설명이 나와의 채팅은 `badge me`, 오픈채팅은 `badge openchat room`이라 `--open-hint "badge me"`로 고른다. 힌트는 줄 미리보기 글(줄 안 `textArea`)에도 맞춰 본다. 카톡 26.10 목록 줄에는 배지 그림이 없고 이름 앞에 종류 말(「나와의 채팅, 」·「오픈채팅, 」)이 붙는다(2026-12-09 사람이 쓰는 계정 목록에서 확인) — 스크립트가 그 종류 말을 옛 배지 설명(`badge me`·`badge openchat room`)으로도 쳐서 같은 hint가 그대로 통한다. hint는 같은 이름 줄이 여럿일 때 고르는 데만 쓴다 — hint가 안 맞아도 그 이름 줄이 하나뿐이면 그 줄이다.
- 오픈프로필로 온 1:1 대화는 본창 줄 이름이 내 오픈프로필 이름이고, 그 줄을 열면 대화 창이 아니라 제목 없는 「오픈프로필 대화 목록」 창을 연다. 진짜 대화 창 제목은 상대 이름이다. 이때는 `kakao-open-ui.js <상대 이름> open "" <내 오픈프로필 이름>`(4번째 인자 via)으로 목록 창을 거쳐 연다 — `kakao-send.py`가 DB로 알아서 넘긴다(2026-12-07 카톡 26.10에서 오픈프로필 1:1에 글 전송 8.7초, 받은 쪽 DB와 대조). 대화 목록 창은 열린 채로 남는다.
- **창을 열면 그 방의 안 읽은 글이 읽음 처리된다**(상대 화면의 숫자 1이 사라진다). 남의 1:1 방을 시험으로 열지 않는다.

### 8-3. 답장(일반 채팅)·댓글(오픈채팅 스레드) — `kakao-reply-ui.js` (`--reply-to <원글 logId>`)

- **이름을 섞지 않는다**: 1:1·일반 그룹 채팅은 「답장」(DB type 26 + `attachment.src_logId`), 오픈채팅은 「댓글」(스레드, DB `scope=3` + `threadId`)이다. 카톡 설정 이름도 「답장/댓글」로 나눈다. 옵션 이름(`--reply-to`)과 아래 설명의 「답장」은 둘을 함께 가리키고, 끝 줄 `REPLY_OK … as=답장|댓글`이 실제로 무엇이 됐는지 말한다. 카톡 설정 「간편 답장/댓글」(말풍선 더블클릭)은 마우스 더블클릭이라 뒤에서 쓸 수 없어 쓰지 않는다(카톡 PID로 보낸 마우스 클릭은 먹지 않았다 — §8-6 「해 봤지만 안 되는 것」).

- 원글은 DB에서 내용·작성자를 읽어 화면 말풍선과 맞춘다. 대화 표의 말풍선(`AXTextArea`) 값이 원글과 **똑같은 것이 정확히 하나**일 때 진행한다. 글자 글(type 1·26)과 사진(2·27)·동영상(3)·파일(18)이 된다.
- **같은 내용 글이 둘 이상이거나 원글이 사진·동영상·파일이면 앞뒤 글로 자리를 정한다.** `kakao-send.py`가 DB에서 원글 앞뒤 글 5개씩을 `T:<글>`(글자 글)·`M`(사진·동영상·파일)로 넘기고, UI 스크립트는 표의 후보 말풍선마다 앞뒤 글을 같은 꼴로 읽어 맞춘다. 볼 수 있는 앞뒤가 전부 같고 합쳐 2개 이상 맞는 자리가 **하나**일 때만 그 말풍선을 고른다. 둘 이상이면 `TARGET_AMBIGUOUS`. 출력 `ctx.scores`는 `[후보 자리, 맞은 앞 글 수, 맞은 뒤 글 수]`다. 날짜 줄·입장 안내처럼 글칸도 「공유」 단추도 없는 행은 양쪽 다 뺀다.
- 표에서 사진·동영상·파일 말풍선은 글칸 없이 `AXButton 공유` + `AXImage`만 있는 행이다. 메뉴는 그 행의 칸(`AXCell`)에 `AXShowMenu`로 연다. 답장 인용은 「사진」·「동영상」·「파일: <파일 이름>」처럼 보여, 그중 하나(파일은 DB `attachment.name`)가 들어 있는지 본다.
- 말풍선은 대화 표 줄마다 글칸·단추를 같이 읽는다(`kakao-ax.js`의 `rowCells`·`tableCells` — 요소 하나에 역할·값·설명을 한 번에 묻는다). **줄 하나에 수십 ms가 든다** — 늘 열어 둔(keep_open) 바쁜 방 창은 줄이 쌓여 1,279줄을 다 읽는 데 40.8초가 걸렸고(2026-12-12 실측), 답장 연습+보내기가 220초가 됐다. 그래서 원글이 그 방에 하나뿐인 글자 글이면 끝 줄부터 올라가며 읽다가 처음 맞는 줄에서 멈추고(최대 150줄, 출력 `fromEnd`), 그 안에 없거나 같은 내용 글·사진·파일이면 예전처럼 표 전체를 본다. 보내기 전 창 확인(`kakao-stage-ui.js prep`의 「이 방에만 있는 최근 글」)도 끝 줄부터 읽는다(같은 창 31.4초→0.37초).
- 표에서 원글이 안 보이면 먼저 스크롤 막대를 1(맨 아래)로 내려 다시 본다 — 창이 위로 올라가 있으면 표에 최신 글이 빠져 있어서, 바쁜 방의 몇 분 전 글도 `TARGET_NOT_ON_SCREEN`이 났다(출력 `bottomFirst`). 그래도 안 보이면 **돋보기(대화 내 검색)**로 찾는다: 창 머리의 `AXButton 검색`을 누르면 `텍스트 필드 검색` 칸이 생기고, 값을 넣고 `AXConfirm`하면 카톡이 그 글 근처 한 묶음(실측 54줄)만 불러와 그 글로 옮긴다. 검색어는 원글 첫 줄 앞 30자인데, 그 방 DB에서 그 말이 든 글이 하나뿐일 때만 쓴다(검색은 가장 최근 것으로 간다). 원글이 같은 내용 글이거나 사진·파일이면 앞뒤 8개 안에서 그런 옆 글을 골라 검색한다(출력 `search`·`anchor`). 실측으로 400줄 넘게 위인 18일 전 글이 맨 위 넘기기로 120초, 돋보기로 17초 걸렸다. **검색 칸이 열린 채 검색어만 바꾸면 이동하지 않는다** — `검색` 단추를 한 번 눌러 닫고 다시 연 뒤 넣는다. 검색 뒤 표에는 그 묶음만 남아 막대를 1로 옮겨도 최신 글이 안 오므로, 끝나면 칸을 닫고 `AXButton 최하단으로`를 `AXPress`한다(동작 목록에는 없어도 눌린다). 검색으로도 안 나오면 최신 글로 돌려놓고 막대 값을 0(맨 위)으로 옮겨 이전 기록을 더 불러온다(최대 5번). **`AXScrollUpByPage`는 이 표에서 아무 일도 안 한다.** `close`·`restore`와 보낸 뒤에는 검색 칸을 닫고 최신 글·맨 아래로 돌려 놓는다.
- **표에는 화면 밖 말풍선도 들어 있는데, 화면 밖 말풍선에는 `AXShowMenu`가 메뉴를 안 띄운다.** 첫 번째는 스크롤 막대 값 = (말풍선 위 − 표 위 + 말풍선 높이/2 − 영역 높이/2) / (표 높이 − 영역 높이)로 옮긴다. **표가 커지면(천 줄 안팎) 막대 값과 표 높이가 비례하지 않아** 이 계산이 계속 빗나간다(막대 0.99→0.607에 표가 표 높이보다 더 움직인 실측). 그래서 두 번째부터는 방금 움직인 거리(표 y 변화 ÷ 막대 값 변화)로 남은 거리를 나눠 다시 옮긴다(최대 8번, 넘으면 `TARGET_NOT_VISIBLE`).
- **답장·댓글은 잠깐 보인다.** 말풍선 우클릭 메뉴(`AXShowMenu`)는 키 입력이 멎어 있어도 그 채팅 창과 메뉴를 보던 창 위로 올린다. 메뉴 항목을 누르자마자 창을 다시 내려(앱을 숨겼다 보이기 — 출력 `lowered`) 보이는 시간을 줄인다: 2026-12-07 초당 60번 창 순서 기록으로 메뉴가 0.43~0.76초, 그 채팅 창이 보던 창 위에 0.15~0.80초(답장 3번·댓글 2번). 다른 길(키·PID 마우스 클릭·숨긴 채 조작)은 없었다. 키 입력 중에는 메뉴를 열지 않고 기다린다(§8-6).
- 말풍선 메뉴: 1:1·일반방은 「답장」, **오픈채팅은 「댓글」**만 있다. 누른 뒤 입력칸 위 인용이 원글 앞부분(앞 10자 이상, 또는 첫 줄이 10자보다 짧은 여러 줄 글이면 첫 줄 전체)과 같고 머리글이 「<작성자>에게 답장」(내 글이면 「나에게 답장」)인지 다시 보고, 아니면 닫고 멈춘다. 답장 상태 입력칸 설명은 「답장 메시지 입력」, 답장 닫기 단추 설명은 「닫기」(창 닫기 단추는 「닫기 버튼」이라 정확히 비교한다).
- 전송 직전에 답장 상태가 풀렸으면 보통 글로 나가므로 멈춘다. 판정은 DB로만: 새 글이 type 26 + `attachment.src_logId`=원글이거나 scope 3 + `threadId`=원글(§5 오픈채팅 스레드). 원글이 이미 스레드 댓글(scope 3)이면 새 글이 그 스레드 뿌리 `threadId`로 들어갈 수 있어 그것도 답장으로 본다(`threadId(root)`).
- 값 지우기가 한 번에 안 먹을 때가 있다(긴 글의 앞 14자만 읽힌 뒤 지우기가 빗나가 다음 보내기가 `BOX_NOT_EMPTY`로 줄줄이 막혔다). 그래서 두 UI 스크립트는 지운 뒤 다시 읽어 0자가 될 때까지 최대 4번 지우고, `clear`는 넣다 만 우리 글(원고의 앞부분)도 우리 것으로 보고 지운다. 남이 친 글은 여전히 지우지 않는다. 뒷정리를 시험하려면 `KAKAO_FAULT=partial`(넣은 뒤 일부러 앞 14자만 남김)을 환경에 넣고 `--dry-run`.
- **`--reply-fallback`**: 답장을 못 붙이면(원글이 화면·DB에서 안 보이거나, 인용·머리글이 다르거나, 메뉴에 「답장」이 안 나오는 등) 답장을 닫고 입력칸 0자·내 새 글 0개를 확인한 뒤 같은 글을 답장을 빼고 보낸다. 끝 줄에 `REPLY_FALLBACK=<이유>`가 붙어 끝 줄만 봐도 답장이 아닌 것을 안다. 입력칸에 남이 친 글이 있거나(`BOX_NOT_EMPTY`) 답장이 이미 열려 있으면(`REPLY_ALREADY_OPEN`) 대신 보내지 않고 멈춘다. 이 옵션을 안 주면 예전처럼 `FAIL`로 멈춘다 — 답장이냐 아니냐가 중요한 글이면 붙이지 않는다.

### 8-4. 진짜 멘션 — `kakao-mention-ui.js` (`--mention <이름>`, `--mention-user <USER_ID>`)

- **사람은 이름이 아니라 사용자 ID로 고른다 — `--mention-user`.** 오픈채팅에서는 같은 사람도 방마다 ID가 다르고(오픈프로필 ID), 닉네임은 겹치거나 바뀐다. `kakao-send.py`가 그 방 DB에서 그 ID의 지금 닉네임을 읽어 고르기 창에 넣고, 보낸 뒤 DB `attachment.mentions`의 user_id가 그 ID인지 확인한다(`MENTION_OK user_id=…`). 그 방에 같은 닉네임이 또 있으면 화면을 건드리기 전에 `FAIL MENTION_DUPLICATE_NAME`으로 멈춘다(2026-12-07 같은 닉네임 7명인 방에서 0.14초 만에 멈춤, 화면 단계 0) — 고르기 창에서는 같은 이름 줄을 구별할 수 없기 때문이다. 이때는 멘션 대신 그 사람 글에 댓글(오픈채팅 스레드, §8-3)을 단다 — 닉네임이 겹치는 것은 오픈채팅 일이다. 일반 그룹 채팅에서 같은 이름이면 그 글에 답장한다.

- **붙여 넣은 「@이름」 글자는 멘션이 아니다.** 입력칸에서 「@」를 쳐서 뜨는 고르기 창에서 사람을 골라야 칩(입력칸 값에 U+FFFC 한 글자)이 생기고, DB `attachment.mentions`에 user_id가 들어간다.
- 순서: 대상 창을 그 앱의 주 창(`AXMain`)으로 → 입력칸 초점 → Shift+2 키 이벤트를 **카톡 PID에만**(`CGEventPostToPid`, 창을 앞으로 올리지 않는다) → 고르기 창(입력칸 위 두 번째 표) → 이름을 `AXSelectedText`로 넣어 거른다(입력기를 거치지 않아 한글도 그대로) → 이름이 똑같은 줄이 정확히 하나일 때만 선택 → **Return 직전에 고르기 창을 새로 읽어** 그 줄이 여전히 하나이고 선택돼 있는지, 입력칸에 이름이 남았는지 다시 본다 → Return → 칩 수가 늘었는지 확인 → 글을 `AXSelectedText`로 이어 붙인다(값을 통째로 바꾸면 칩이 지워진다).
- **PID로 보낸 키는 그 앱의 주 창으로 간다.** 입력칸 초점만 주고 키를 보내면 「@」가 다른 방 입력칸에 들어간다(2026-10-31 실측: 다른 창이 주 창일 때 그 창 입력칸에 「@」가 쌓였다). 그래서 키 전에 대상 창을 `AXMain`으로 만들고, 안 되면 `WINDOW_NOT_MAIN`으로 멈춘다.
- Return 직전 재확인은 실제 사고에서 나왔다: 사람이 많은 방에서 「@이름」 글자만 그대로 나갔다. 고르기 창이 다시 걸러지는 사이 Return이 입력칸에 들어간 것으로 보인다. 출력의 `returned`(보낸 Return 수)가 0이 아닌데 실패했으면 `kakao-send.py`가 DB에서 내 새 글을 찾아 `FAIL LEAKED`로 알린다.
- 1:1 방·나와의 채팅에는 고르기 창이 뜨지 않는다(`PICKER_NOT_SHOWN`). 이름은 그 방에 보이는 이름 그대로 쓴다.

### 8-5. 카톡 앱을 둘 쓸 때 — 계정 설정(프로필) `--profile`, 또는 `--bundle-id`·`--pid`

- 한 맥에서 카톡 앱을 둘(본 계정, 복제한 앱의 다른 계정) 쓰면 계정마다 번들 ID·DB·열쇠·내 user id·잠금 파일이 다르다. 이것을 JSON 파일 하나에 이름을 붙여 적어 두고 `--profile <이름>`(또는 환경변수 `KAKAO_PROFILE`)으로 고른다. 파일 위치는 환경변수 `KAKAO_PROFILES`, 없으면 이 스킬 폴더의 `profiles.local.json`(저장소에 올리지 않는다). 항목은 `scripts/kakao_engine.py` 머리말에 있다: `bundle_id`, `app`(꺼져 있으면 뒤에서 켤 앱 경로), `env_file`과 그 안의 이름(`key_env`·`db_env`·`user_env`), `keep_open`(연 창을 열어 둘지), `agent_only`(사람이 직접 쓰지 않는 계정 — 헷갈리는 창을 엔진이 닫아도 된다), `front_open`(사용자가 그 카톡을 쓰는 중에 닫힌 다른 방 창을 열어 글을 넣을지, 기본 true), `front_borrow`(사용자가 그 카톡을 쓰는 중에도 사진·파일·답장·멘션을 초점을 빌려 할지, 기본 false), `restore_front`(뒤에서 창을 다룬 뒤 「다음 앞 창」을 되돌릴지, 기본 true) — 셋 다 §8-6. `send_guard`(보내기 검사 파이썬 파일)를 적으면 미리보기·`--dry-run`·`--send` 직전에 그 파일의 `check(info)`를 부르고, 까닭을 돌려주면 `BLOCKED_<까닭>`·종료 코드 4로 카톡을 건드리지 않고 멈춘다 — 그 계정만의 규칙(예: 단체방에는 주인이 부른 때만 보내기)을 스킬 밖에 둔다.
- 에이전트 전용 계정이 따로 있어도 보내는 코드를 복사해 두 벌로 두지 않는다. 얇은 실행 파일이 프로필만 정해 `kakao-send.py`의 `run()`을 부르게 한다(예: 본 계정용 문은 에이전트 계정과의 1:1을 막고, 에이전트용 문은 답장이 안 붙으면 보통 글로 보내기를 기본으로 켠다).
- 꺼져 있는 대상 카톡은 `open -g -j`로 뒤에서 켠다(프로필에 `app`이 있을 때, `--no-launch`면 켜지 않는다). 자동 로그인이 켜져 있어야 본창이 뜬다. 2026-12-07 둘 다 꺼진 상태에서 켜고 글 보내기까지 6.1초·17.5초(목록 700줄 계정), 보던 창을 가린 시간 0초.

- 모든 UI 스크립트(`kakao-send-ui.js`·`kakao-attach-ui.js`·`kakao-open-ui.js`·`kakao-reply-ui.js`·`kakao-mention-ui.js`)는 환경변수 `KAKAO_BUNDLE_ID`(기본 `com.kakao.KakaoTalkMac`)·`KAKAO_PID`로 대상 앱을 고른다. `kakao-send.py`의 `--bundle-id`·`--pid`가 이 둘을 넘긴다.
- `--pid`를 주면 그 PID 하나만 건드리고, 그 PID의 번들 ID가 `--bundle-id`(없으면 기본값)와 다르면 `WRONG_APP`으로 멈춘다. 같은 맥에서 두 카톡(본 계정·에이전트 계정)을 띄울 때 엉뚱한 계정으로 보내지 않게 하는 장치다. PID 없이 번들 ID로 찾을 때 그 앱이 둘 이상이면 `APP_COUNT`.
- DB 확인은 그 앱 계정의 DB여야 한다 — `KAKAO_DB_KEY`·`KAKAO_DB_PATH`·`KAKAO_USER_ID`를 그 계정 값으로 준다(§7). 복제한 앱은 컨테이너 경로가 달라 DB 경로도 다르다.
- 시험 전송은 그 계정의 나와의 채팅이나 두 계정끼리의 방에만 한다(남에게 안 나간다). 다른 방은 `--dry-run`과 이미 열린 창까지만.

### 8-6. 카톡 창이 보던 창을 가리는 시간 줄이기 — `kakao_click.py`·`kakao-click-watch.swift`·`kakao-stage-ui.js`, `--raise-wait`·`--quiet-gate`·`--quiet-wait`·`--front-wait`

**단일 실행 파일 대안**: 기존 Swift 기록기와 같은 상태 형식의 Objective-C++ 판은 아래처럼 빌드한다. 자동 실행에서 직접 실행 권한이 부족하다면 기존에 허용된 실행 구성을 유지하고 기록기만 바꿔 비교한다.

```bash
mkdir -p ~/.cache/kakaocli-skill
clang++ -std=c++17 -Oz -fobjc-arc -framework Foundation -framework ApplicationServices scripts/kakao-click-watch.mm -o ~/.cache/kakaocli-skill/kakao-click-watch-native
```

기존 감시는 끄지 말고 별도 LaunchAgent 이름과 별도 `KAKAO_CLICK_STATE`로 병행한다. 직접 실행할 때는 `ProgramArguments`에 새 실행 파일의 절대 경로 하나만 넣고 아래와 같은 재시작 설정을 쓴다. 터미널에서 맞아도 로그인 자동 실행에서는 권한이 다를 수 있다. `START`의 `ax=1`, 실제로 떠 있는 화면 키보드의 `panels`, 같은 클릭의 `osk`·`dock`·`top`·`layer`·`recv`·`panel`을 비교한다. `blind:false`만으로는 부족하다. 다르면 기존 것을 유지한다. 맞으면 기존 설정과 실행 파일을 백업하고 시험 등록을 해제한 뒤 운영 설정의 실행 경로만 바꾼다.

**메모리 누적 회귀 확인**: `last-click.json`의 `pid`를 기준으로 `footprint <pid>`의 `phys_footprint`와 `heap -s --noContent -q <pid>`의 `_NSJSONWriter` 개수를 처음과 10분 간격으로 두 번 이상 비교한다. 같은 PID에서 `beat`가 갱신되는데 작성기가 저장 횟수만큼 늘면 실패다. `leaks -quiet -noContent <pid>`도 따로 본다. `ps`의 RSS만 보면 압축된 부분을 놓치며, 해제 대기 중인 객체는 누수 검사만으로 놓칠 수 있다. Swift판의 상태·로그 저장과 C++판의 루프마다 임시 객체를 정리하는 범위를 유지한다.


- **(2026-12-08 가려냄) 뒤에 있는 앱의 창이 보던 창 위로 가느냐는 사용자가 마지막으로 누른 곳으로 갈린다 — 손쉬운 사용 화면 키보드로 입력하는 맥에서 잰 것.** 마지막 마우스 누름이 화면 키보드(Assistive Control의 떠 있는 판) 위였으면, 뒤 앱이 창을 앞으로 내는 동작(창 올리기·새 창·시트·숨겼다 보이기·이미 주 창인 창에 `AXMain` 다시 넣기)이 전부 앞 앱 창 **위**로 간다. 마지막 누름이 보통 창이었으면 앞 앱 창 바로 **아래**까지만 간다. 시간이 지나도 바뀌지 않고(화면 키보드 누름 뒤 79초에도 위), 화면 키보드가 화면에 떠 있는지와 상관없고, 보통 창을 한 번 누르면 바로 풀린다(0.5초 안). 근거: 카톡이 아닌 거의 투명한 시험용 창으로 `orderFront`를 되풀이해, 마지막 누름이 앞 앱 창일 때 25번 모두 아래·화면 키보드일 때 134번 모두 위(아래→위→아래로 누름이 바뀌는 순간마다 뒤집힘). 「방금 키를 쳤느냐」가 아니다 — 키 입력 뒤 5~11초인데 마지막 누름이 보통 창이던 4번은 아래, 화면 키보드 누름 뒤 13~79초이던 5번은 위였다. 카톡 창도 같다: 12-07 22:29·23:08과 12-08 00:30(파일 전송, 2분 36초 가림)에 올라온 세 번은 모두 마지막 누름이 화면 키보드였고(키 입력 뒤 초 = 누름 뒤 초), 올라오지 않은 시험·동작 20번은 모두 마지막 누름이 다른 곳이었다. 예측을 먼저 적고 한 카톡 창 시험도 그대로였다(이미 주 창인 창에 `AXMain`을 다시 넣기 — 마지막 누름이 화면 키보드일 때 2번 모두 올라옴, 보통 창일 때 2번 모두 안 올라옴). 카톡 앱의 상태(주 창·초점 창·숨긴 이력)는 올라온 때와 안 올라온 때가 같았고, 창 서버의 앞 프로세스·접근성 초점 앱 값도 그대로였다(왜 그런지는 모른다). **키 입력 뒤 15초를 기다리던 옛 기준(`--quiet-gate`)은 이 경우를 막지 못했다** — 00:30에는 화면 키보드 누름 뒤 16.5초에 창을 열어 위로 갔고, 숨겼다 보이기도 다시 위로 왔다. 그때는 카톡을 숨기면 가림이 풀리고, 사용자가 보통 창을 누른 뒤에 다시 보이면 아래에 놓인다. 전체 화면 공간에서는 마지막 누름이 보통 창이었는데도 시험용 창이 위에 놓인 것을 2번 봤다(더 재지 않음). 화면 키보드를 쓰지 않는 맥에서는 재지 않았다.
- **엔진이 하는 일 — 오래 기다리다 실패시키지 않고, 올라온 창을 곧바로 치운다.** 채팅 창 열기, 사진·파일 시트, 답장·댓글 메뉴, 멘션, 공지 창, 숨겨진 앱 보이기 전에 창이 위로 올지 본다. 위험하면 보통 창을 누르기를 `--raise-wait`초(기본 10, 한 실행 전체)까지 기다린다(`RAISE waited=…s`).
  - 그래도 위험할 때만(`RAISE_RISK`) 마지막 키 입력 또는 화면 키보드 누름(`OSK_CLICK`, 키 신호가 없는 누름 포함) 뒤 4초가 지났는지 본다. Dock 등 다른 판 누름이나 포인터를 올려둔 것 자체는 입력이 아니다. 입력이 없거나 위험이 풀리면 추가 대기 없이 진행한다. 계속 입력해도 추가 대기는 한 실행 전체에서 최대 5초다. 0.25초 간격으로 확인하고 한도에 닿아도 실패시키지 않는다. 창을 올리기 전 검색 도중에 새로 시작한 입력까지 보호하는 것은 아니다.
  - 조작이 끝나는 즉시 DB 확인 전에 겹침을 본다. 가렸으면 마지막 누름이 보통 창일 때 숨겼다 바로 보이고(`COVER_LOWERED`), 아니면 숨겨 둔다(`COVER_HIDDEN` — 바로 보이면 다시 위로 온다). 숨긴 채로는 조작할 수 없어 같은 실행의 다음 조작 앞에서 잠깐 다시 보인다. 끝날 때 가려서 숨겨 두었으면 `STAGE`가 `HIDDEN_COVERED`로 나온다.
- **사람이 쓰는 계정의 숨긴 카톡을 엔진이 스스로 다시 보이지 않는다. 다른 앱의 창을 「맨 뒤」로 보내는 길이 없어서다(2026-12-08).** 다시 보인 창은 맨 앞 앱 창 바로 아래에 놓인다 — 맨 앞이 작은 창이면 사용자가 보던 다른 창을 덮고(2026-12-08 실측: 보통 창을 누르면 다시 보이던 예전 판에서 카톡 창 6개가 그 뒤의 큰 창 위에 깔렸다), 맨 앞 창을 옮기거나 닫으면 그 뒤에서 드러난다. 근거 둘: 창의 접근성 동작은 `AXRaise`(앞으로 올리기) 하나뿐이고 바꿀 수 있는 속성은 최소화·자리·크기·전체 화면뿐이다(12-08 에이전트 계정 창 5개에서 읽음). 창 서버 비공개 호출도 거절된다 — 12-08에 보이는 상태의 에이전트 계정 창 6개(맨 앞 앱 창 바로 아래, 창 26개 중 1~6번째)에 `SLSOrderWindow`·`CGSOrderWindow`를 「맨 뒤로」 불렀더니 12번 모두 오류 1000을 돌려주고 차례는 그대로였다(다른 앱의 창은 그 앱이나 Dock만 차례를 바꾼다). 창의 층 바꾸기는 해 보지 않았다. 다른 데스크톱(공간)에 두는 길은 12-08에 해 봤고 쓸 수 없었다(아래 「다른 데스크톱(Space)에 두는 것도 안 된다」). 그래서 「맨 뒤」에 가장 가까운 것은 숨겨 두는 것이다: 숨겨져 있던 카톡(사람이 숨겼든 엔진이 가려서 숨겼든)은 다음 보내기 때 잠깐 보였다가 끝나면 다시 숨기고(`STAGE` `REHIDDEN`). 사람이 직접 쓰지 않는 계정(프로필 `agent_only`)은 숨기지 않는다(아래 항목). 사람이 쓰는 계정이 가려서 숨겨졌으면 사용자가 Dock에서 꺼낼 때까지 숨겨진 채다. 그사이 사용자가 그 카톡을 앞에 꺼내 쓰고 있으면 숨기지 않는다. 숨기느라 닫지 못한 창은 열린 채(숨겨진 채) 남는다(`STAGE`의 `left_open`). 숨겨 둔 동안에도 카톡은 글을 제때 받는다(12-08 확인: 숨긴 동안 온 글이 보낸 시각과 같은 초에 DB에 들어왔다).
- **에이전트 전용 계정(프로필 `agent_only`)은 숨기지 않고 뒤에 보이는 채로 둔다(2026-12-25).** 방 창이 열려 있으면 글은 창을 앞으로 내지 않고 나가므로 숨길 까닭이 없다. 숨기는 것은 창을 앞으로 낸 실행(닫힌 방 열기, 사진·파일 시트, 답장·멘션·공지)이 다른 앱 창을 보내기 전보다 많이 덮은 채일 때뿐이다(`COVER_HIDDEN`·`HIDDEN_COVERED`). 맨 앞이 작은 창이어서 그 뒤의 큰 창을 덮는 경우도 센다(`STAGE`의 `spill`).
  - 그렇게 숨겼으면 따로 도는 프로세스(`kakao_engine.py --rest <프로필>`, 한 계정에 하나, 최대 6시간)가 뒤로 되돌린다. 마지막 누름이 보통 창이고, 맨 앞 앱 창 바로 아래에 놓였을 때 아무 창도 덮지 않는 배치일 때만 보인다. 보인 뒤 0.3초 동안 덮으면 다시 숨기고, 그것이 세 번이면 그만둔다. 맨 앞 앱이 전체 화면이거나 보통 창이 없으면 기다린다. 결과는 `osa-times.log`의 `mode` `rest` 줄(`RESTED`·`WOULD_COVER`·`BOUNCED`)에 남는다. 손으로 되돌릴 때도 같은 명령을 쓴다.
  - 남는 올라옴: 마지막 누름이 화면 키보드 판 위일 때 창을 앞으로 내는 조작은 여전히 보던 창 위로 온다. 글만 보내는 일은 방 창을 열어 두면 해당하지 않는다.
  - 실측(2026-12-25, 창 순서를 약 0.02초마다 기록, 가장 긴 빈틈 0.075초): 숨겨 둔 앱을 되돌림 — 맨 앞 앱 창 바로 아래에 놓이고 덮은 시간 0초. 화면 키보드로 입력하는 동안(전송 직전 마지막 누름이 판 위) 열린 나와의 채팅에 글 한 번 — 덮은 시간 0초, 창 차례 변화 없음, 끝난 뒤에도 보임. 닫힌 방 열기·시트 뒤에 숨겼다 되돌리는 길은 단위 시험만 했다.
  - 누름 기록의 `dock`은 Dock을 누른 것이 아닐 수 있다: Dock이 화면 전체를 덮는 창을 띄워 둔 동안에는 다른 앱의 보통 창을 눌러도 맨 위 창이 Dock으로 적힌다(기록에서 한 앱이 받은 누름의 절반쯤이 그랬다). 되돌리기는 실제로 받은 앱(`recv`)을 보고 해 본다(`through`) — 그 상태에서 한 번 되돌렸고 아래에 놓였다. 보내기 앞의 기다림(`RAISE_RISK PANEL_CLICK`)은 예전 판정 그대로다.
- **「지금 내면 위로 가는가」 판정 — `kakao_click.py`와 누름 기록기 `kakao-click-watch.swift`.** 지난 누름이 어디였는지는 나중에 물어볼 길이 없어 누를 때 적어 둔다. 기록기는 0.05초마다 「마지막 왼쪽 누름 뒤 초」만 보다가 새 누름이 생기면 포인터 자리가 화면 키보드 판(AssistiveControl의 층 101, 폭 300 이상인 창 — 같은 프로그램이 화면 전체를 덮는 층 2996·2997 창도 갖고 있어 층을 가려 본다) 안이었는지를 상태 파일(`~/.cache/kakaocli-skill/last-click.json`, 환경변수 `KAKAO_CLICK_STATE`)에 적는다. 창을 띄우지 않고 키 내용·창 제목·화면을 읽지 않으며 이벤트 탭을 쓰지 않아 권한 창이 뜨지 않는다. 빌드와 등록: `swiftc -O scripts/kakao-click-watch.swift -o ~/.cache/kakaocli-skill/kakao-click-watch` 뒤 로그인 때 뜨게 LaunchAgent로 건다(`ProgramArguments`에 그 실행 파일, `RunAtLoad`, `KeepAlive`의 `SuccessfulExit` false — 같은 상태 파일로 이미 하나 돌면 새로 뜬 것은 바로 끝난다). 기록기가 없어도 엔진은 돈다 — 그때는 「키 누름과 마우스 누름이 0.3초 안에 같이 찍혔나」로 짐작한다(화면 키보드로 글자를 누르면 둘이 같은 때에 찍힌다). 이 짐작은 기록기가 있을 때도 같이 본다(기록기가 판을 못 알아보는 경우에 대비). 2026-12-08 표본 160개(시험용 창)를 다시 넣어 보니 기록기가 있으면 159개, 짐작만으로는 152개가 실제 결과와 맞았다(짐작이 놓친 것은 글자가 안 찍히는 판 누름 7개와 전체 화면 공간 1개, 기록기가 있어도 놓친 것은 전체 화면 공간 1개). 카톡 창 사례 22개는 짐작만으로 모두 맞았고, 기록기를 켜 놓고 받은 실제 누름 47번(판 36·보통 창 11)에서는 기록과 짐작이 모두 같았다. 포인터가 지금 판 위에 있으면 곧 누를 것으로 보아 위로 간다고 친다(`OSK_HOVER`). **화면 키보드만이 아니다 — Dock과 스크린샷 도구의 판을 누른 뒤에도 위로 갔다**(12-08 11:10 Dock 아이콘을 누른 14초 뒤 숨긴 앱을 보이자 창 5개가 맨 앞 앱 위에, 11:18 스크린샷 도구 판을 누른 직후 보이자 창 6개가 위에 — 한 번씩). 앱을 앞으로 가져오지 않는 떠 있는 판을 누른 뒤가 그런 것으로 보인다. 반대로 누른 자리의 맨 위 창이 다른 앱의 투명 덮개였어도 누름이 그 아래 창으로 가면 보통 누름과 같았다. 그래서 기록기는 맨 위 창이 아니라 「그 누름을 받는 앱」을 접근성으로 물어(읽기만 한다) 그 앱이 그 자리에 가진 창의 층이 0이 아니면 `panel`로 적고(12-08 실제 누름 6번: 투명 덮개가 맨 위였던 2번은 아래 앱이 받은 것으로, Dock 1번은 Dock이 받은 것으로 적혔다), 판정은 `PANEL_CLICK`이다. 기록기에 접근성 권한이 없으면 Dock만 맨 위 창 이름으로 알아본다(`dock`). 기록기 없이 짐작만으로는 이런 판 누름을 가려내지 못한다. 메뉴 막대는 잰 적이 없다. 판정이 이렇게 틀릴 수 있어서 엔진은 판정과 상관없이 창을 낸 조작 뒤에는 늘 실제로 가렸는지 확인한다. 머물러 누르기(포인터를 멈추면 눌리는 손쉬운 사용 기능)를 쓰는 맥에서는 누름이 포인터가 멈춘 시각을 달고 약 0.5초 뒤에 나타난다(기록의 `lag`, 0.01초 간격으로 재도 같음) — 그동안 포인터가 움직이지 않으니 읽은 자리는 누른 자리다. 왼쪽 누름만 본다(오른쪽 누름이 놓이는 자리를 바꾸는지는 재지 않았다).
- **키 입력 뒤 기다림(`--quiet-gate`·`--quiet-wait`)은 사용자가 그 카톡을 직접 쓰는 중에 다른 방 창을 열 때(`FRONT_OPEN`)만 쓴다** — 치던 글을 지키려는 것이고 창이 놓이는 자리와는 상관없다. 2026-12-07에는 「새 창이 위에 뜨느냐는 마지막 키 입력 뒤 시간으로 갈린다」(창 순서를 초당 60번 기록한 27건: 9초 안 10건은 위, 13초 넘은 17건은 아래)고 보고 창을 여는 일마다 키 입력이 15초 멎기를 기다렸는데, 화면 키보드로 입력하는 맥이라 키 입력이 곧 판 누름이어서 그렇게 보인 것이었다(위 첫 항목). 그 기다림은 창을 막지 못하면서 2분 뒤 `FAIL QUIET_TIMEOUT`으로 보내기를 실패시켰다.
- **앞 앱 확인은 조작마다 다시 한다(2026-12-12).** 시작할 때 카톡이 뒤에 있어 여러 파일을 뒤에서 보내는 사이, 사용자가 카톡을 앞으로 꺼낼 수 있다. 이때 초점은 사용자가 쓰던 방이 아니라 엔진이 방금 다룬 방 창 입력칸에 내려앉는다. 예전 엔진은 시작 때 한 번 본 앞 앱 판정대로 다음 사진 시트를 열어 시트가 초점을 가져갔다. 그래서 시트·메뉴를 내기 전과 글을 넣기 전에 앞 앱을 다시 본다(`FRONT_CAME`, 위 표).
- **뒤에서 창을 다룬 뒤에는 그 카톡의 「다음 앞 창」을 되돌린다(2026-12-12, 프로필 `restore_front`, 기본 켬).** 엔진이 카톡을 뒤에 둔 채 본창 목록 줄을 고르고 창을 열고 시트를 쓰면, 카톡의 `AXFocusedWindow`·`AXMainWindow`(Dock으로 꺼낼 때 초점이 가는 창)가 사용자가 마지막에 쓰던 창에서 엔진이 다룬 창으로 바뀌어 남는다 — 2026-12-12 나와의 채팅 사진 1장 시험에서 쓰던 방 창 → (목록 고르기) 본창 → (창 열기·시트) 나와의 채팅 창으로 바뀌었고 보낸 뒤에도 그대로였다. 그래서 시작 때 카톡이 뒤에 있으면 `prep`이 두 창(화면 창 번호·제목·자리)을 적어 두고(`prior`), 창을 앞으로 내는 일을 한 실행이면 `finish`가 연 창을 닫은 뒤 그 창에 `AXMain`(안 따라오면 `AXFocused`)을 넣는다(`restoreFront`). 이미 주 창이면 넣지 않는다(아래 항목 — 다시 넣으면 올라온다). 넣기 전 이번 실행의 남은 `--raise-wait`만큼만 보통 창 누름을 기다리고, 그래도 창이 보던 창 위로 오면 같은 `finish`의 겹침 풀기가 치운다. 결과는 끝 줄 앞 `FRONT_WIN …`·`FRONT_WIN_NOT_RESTORED …` 줄과 `STAGE`의 `restore`. 하지 않는 경우: 열려 있는 창에 글만 넣은 실행(바뀐 것이 없다), 시작 때 카톡이 앞이었거나 빌려 쓰기로 바뀐 실행(쓰던 창은 `refocus`가 돌려놓는다), 그사이 사용자가 카톡을 앞에 꺼낸 때(`APP_IS_FRONT`), 가려서 숨겨 둔 때(`HIDDEN` — 숨긴 앱의 창은 접근성 트리에서 사라져 조작할 수 없다, 아래 「해 봤지만 안 되는 것」), `agent_only` 계정.
- **사용자가 다른 앱을 전체 화면으로 쓰는 동안에는 카톡 창을 읽을 수 없다(2026-12-12 실측).** 다른 앱이 전체 화면이던 때 카톡 `AXWindows`는 0개였고 화면 밖까지 담는 창 목록(`CGWindowListCopyWindowInfo`)에는 채팅 창이 그대로 있었다(`AXFocusedWindow`는 읽혔다). 엔진이 열린 채팅 창을 닫힌 것으로 보고 열려다 메뉴 「창 → 채팅」을 누른 뒤 `NO_CHAT_TAB`으로 실패했고, 그 누름이 다음 앞 창을 본창으로 바꿨다(사진은 안 나감, 사용자 화면은 그대로). 그래서 `kakao-ax.js` `onOtherSpace`(판정은 `otherSpaceFrom`)가 「숨겨지지 않았고, `AXWindows`가 0개이고, 본창(「카카오톡」)·「Window」가 아닌 제목 붙은 카톡 창이 화면 밖에만 있다」면 다른 공간으로 본다 — 본창만 닫아 둔 카톡은 예전처럼 연다. `prep`이 `otherSpace`를 알리면 엔진은 아무것도 누르지 않고 `--front-wait`초 기다렸다 `FAIL OTHER_SPACE`, `kakao-open-ui.js`는 메뉴를 누르기 전에 `OTHER_SPACE`, 되돌리기는 `OTHER_SPACE`로 건드리지 않는다. 채팅 창이 하나도 없이 본창만 있는 카톡이 다른 공간에 있으면 이 판정으로 가려지지 않는다(재지 않았다). 창 제목을 못 읽는 맥(화면 기록 권한 없음)에서는 가리지 않고 예전처럼 간다.
- **키 입력이 멎어 있어도 카톡 창이 앞 앱 위로 올라간 일이 있다 — 뒤에 있는 앱의 이미 주 창인 창에 `AXMain`을 다시 넣었을 때 두 번. 그때는 그 앱이 하는 창 올리기·새 창·숨겼다 보이기가 전부 앞 앱 위로 갔다. 어떤 때 그러는지는 12-08에 가려졌다 — 위 첫 항목(마지막 누름이 화면 키보드).** 2026-12-07 22:29 뒤에 있는 카톡의, 이미 주 창인 채팅 창에 `AXMain`을 다시 넣고 입력칸에 초점을 준 직후(같은 앱의 다른 창을 닫은 지 약 0.2초) 그 창이 앞 앱 창 위로 올라왔다(마지막 키 입력 뒤 약 24초). 그 뒤 같은 앱이 한 본창 주 창 만들기·새 창 열기·창 다시 주 창 만들기(28초 안팎)와 숨겼다 보이기(34초)가 모두 앞 앱 창 위에 쌓였고, 사용자가 앞 앱을 누를 때까지 37.6초 가렸다. 같은 날 키 입력 뒤 10.9~20.5초에 창을 새로 열거나 창 차례가 바뀐 6건(새 창 3건)은 모두 앞 앱 창 아래였으니 키 입력 시간만으로는 설명되지 않는다. 같은 날 23:05~23:38에 동작을 한 가지씩 떼어 시험했다. 올린 동작은 「이미 주 창인 창에 `AXMain`을 다시 넣기」였다 — 22:29와 23:08 두 번(23:08은 입력칸 초점 없이 이 지정 하나로, 42ms 만에). 주 창이 아닌 창을 주 창으로 만들기(다섯 번)·맨 위가 아닌 창 닫기(두 번)·입력칸 초점 주기(한 번)는 올리지 않았다. 그런데 같은 지정이 23:10 뒤로는 여덟 번 모두 올리지 않았다. 「그 창과 앞 앱 창 사이에 다른 앱 창이 끼어 있을 때」·「앞 앱이 무엇인가」·「마지막 키 입력 뒤 약 24초」를 차례로 조건으로 세우고 예측을 먼저 적은 뒤 맞춰 봤는데 네 번 모두 빗나갔다(사이에 창이 있으면 앞 앱 창 바로 아래까지만 올라왔다). 두 번 올라간 때는 사용자의 마지막 누름이 화면 키보드였다(위 첫 항목 — 카톡 앱의 상태가 아니었다) — 22:29에는 숨겼다 0.1초 뒤 보이자 숨기기 전 앞 앱 창 아래에 있던 창까지 위로 올라왔다(그래서 숨겼다 보이기로 내려가지 않았다). 23:08에 올라온 직후 앱을 숨기고(가린 시간 0.03초 안) 75초 뒤 보인 다음부터는 그 상태가 없다. 그 상태가 무엇에서 생기는지는 가리지 못했다(그 카톡 앱이 마지막으로 맨 앞 앱이었던 것은 22:29의 36분 전, 오픈채팅 참여 시험(§8-8)을 하던 시간대다). 그래서 스크립트는 `AXMain`을 넣기 전에 이미 주 창인지 보고 주 창이면 넣지 않으며(`kakao-open-ui.js`·`kakao-mention-ui.js`·`kakao-notice-ui.js`), 숨겼다 보이기는 마지막 누름이 보통 창일 때만 하고(아니면 숨겨 둔다 — `kakao-stage-ui.js` `duck`·`finish`), 초점을 돌려놓는 동작(`refocus`)은 카톡이 맨 앞 앱일 때만 하고, 뒤에 있는 카톡의 창을 주 창으로 만들어 「사용자가 쓰는 중」을 흉내 내는 시험은 하지 않는다.
- **이미 아래에 열려 있는 창**에 글을 넣고 보내는 일과 창 닫기는 창을 앞으로 내지 않는다(가린 시간 0초). 사진·파일 시트는 창을 앞으로 낸다 — 마지막 누름이 판 위였을 때 시트와 채팅 창이 보던 창 위로 왔다(2026-12-07~08 입력 중 시험). 그래서 에이전트 전용 계정은 숨기지 않고 뒤에 둔 채 창을 열어 둔다(`keep_open`) — 다음부터 글은 창을 앞으로 내지 않고 나간다.
- 끝날 때 `STAGE {…}` 줄이 창 상태를 알린다: `CLEAR`(가리고 있지 않다, `closed`는 닫은 창 수), `LOWERED`(위에 있던 것을 숨겼다 보여 내림), `HIDDEN_COVERED`(보던 창을 가려 카톡을 숨겨 두었다), `REHIDDEN`(사람이 쓰는 계정에서 숨겨져 있던 앱을 다시 숨겼다), `APP_IS_FRONT`(사용자가 그 카톡을 앞에 두고 쓰는 중이라 그대로 두었다).
- **사용자가 그 카톡을 앞에 두고 쓰는 중이면**(대상 카톡이 맨 앞 앱) 사용자가 쓰는 방·창·입력칸은 건드리지 않는다. 지금 초점이 있는 창이 보내려는 방이 아니고 보낼 것이 글뿐이면:
  - 그 방 창이 열려 있으면 그 창에 글만 넣는다(`FRONT_SAFE` — 값 넣기와 「전송」 누르기는 초점을 옮기지 않는다).
  - 닫혀 있으면 열어서 넣는다(`FRONT_OPEN`, 2026-12-07 사용자 「다른 방의 열린 창에만 글을 넣어요 열어서 넣어도 돼」). 본창 목록의 줄 선택 → Return은 본창을 카톡의 주 창으로 만들어야 해서(목록 줄에는 누르기·열기 동작이 없다 — 칸은 `AXShowMenu`뿐, `AXCustomActions` 빈 값, 2026-12-07 두 계정 확인) 사용자가 쓰던 창의 초점을 잠깐 가져간다. 그래서 키 입력이 `--quiet-gate`초 멎었을 때만 열고, `kakao-open-ui.js`가 **초점을 가져가기 직전에** 쓰던 창(제목·자리·크기·초점 요소)을 읽어 두었다가 끝나자마자(열었든 못 열었든) 카톡 안에서만 그 창을 다시 주 창으로 올리고 그 입력칸에 초점을 돌린다(부른 쪽이 환경변수 `KAKAO_FRONT_OPEN=1`로 허락한 경우만, 출력 `refocus`). 미리 읽어 넘기지 않는 것은 키 입력이 멎기를 기다리는 동안(최대 `--quiet-wait`초) 사용자가 다른 방 창으로 옮길 수 있어서다 — 옛 창으로 초점을 돌리면 치던 글이 그 방 입력칸으로 간다. 돌리지 못하면 보내지 않고 `FAIL FRONT_REFOCUS`(연 창은 닫는다). 그사이 사용자가 다른 앱으로 갔으면 초점을 돌리지 않고(`refocus` `LEFT`) 그대로 보낸다.
  - 창을 열기 직전에 다시 보아 열지 않는 경우(아무것도 건드리지 않고 `FAIL APP_IS_FRONT <까닭>`): 사용자가 쓰는 창이 본창(열기가 본창 목록의 줄을 고르고 검색 칸을 닫는다)·보내려는 그 방 창·오픈프로필 대화 목록 창일 때, 쓰는 창을 못 읽었을 때(`FOCUS_UNKNOWN`), 본창이 채팅 탭이 아닐 때(「창 → 채팅」은 본창을 맨 위로 올린다), 처음엔 카톡이 앞이 아니었는데 기다리는 사이 사용자가 카톡을 쓰기 시작했을 때.
  - 사용자가 쓰는 바로 그 방이거나, 사진·파일(열기 시트가 초점을 가져가 치던 글·Return이 파일 고르기로 간다)·답장(메뉴가 키를 받는다)·멘션(그 창을 주 창으로 두고 키를 보내는 동안 치던 글이 우리 글에 섞여 다른 방으로 나갈 수 있다)·공지·창만 열기(`--open-only`)면 다른 방이어도 `--front-wait`초(기본 20) 기다리고, 그래도 쓰는 중이면 `FAIL APP_IS_FRONT <까닭>`으로 멈춘다 — 프로필 `front_borrow`가 꺼져 있을 때(기본). 켜져 있으면 바로 아래 「빌려 쓰기」다(사용자가 쓰는 바로 그 방은 그래도 기다린다).
  - **빌려 쓰기(`FRONT_BORROW`, 프로필 `front_borrow: true`, 2026-12-08)** — 사진·파일·답장/댓글·멘션·공지·창만 열기도 쓰는 중에 한다. 초점을 가져가는 조작 하나마다(`kakao-send.py` `borrow()`): 키 입력이 `--quiet-gate`초 멎기를 기다리고(못 기다리면 `FAIL QUIET_TIMEOUT`) → 그 조작 바로 직전에 쓰던 창을 읽는다(`kakao-open-ui.js <방> focus` — 창 열기와 같은 검사라 사용자가 그 방·본창·대화 목록 창을 쓰고 있으면 아무것도 안 하고 `APP_IS_FRONT <까닭>`, 그사이 카톡을 떠났으면 빌리지 않고 그냥 한다) → 조작 → 그 창·입력칸으로 돌려놓는다(`kakao-open-ui.js <방> refocus <focus가 준 JSON>`, 창 열기의 `refocus`와 같은 함수). 출력 `FRONT_BORROW <일> refocus=<단계>`, 못 돌렸으면 `FRONT_REFOCUS_FAILED <단계>`(조작은 이미 끝났다 — 치는 글이 다른 방 창으로 갈 수 있어 사용자에게 알린다). 닫힌 방은 `FRONT_OPEN`과 같은 길로 먼저 연다. 카톡이 맨 앞 앱이라 창이 다른 앱 창을 가릴 일이 없어 화면 키보드 기다림(`--raise-wait`)은 건너뛴다.
    - 조작하는 동안 사용자가 키나 마우스를 누르면 멈춘다: 부른 쪽이 환경변수 `KAKAO_FRONT_T0`에 시작 시각을 주고, 화면 스크립트가 키를 받는 단계 — 열기 시트의 「열기」·확인 시트의 「N개 전송」(`kakao-attach-ui.js`), 말풍선 메뉴 항목·「전송」(`kakao-reply-ui.js`), 「@」 키·Return·「전송」(`kakao-mention-ui.js`) — 앞에서 「마지막 키·왼쪽 누름 뒤 초」이 시작 뒤 지난 초보다 작으면 시트를 취소하거나 메뉴·답장 칸을 닫고 입력칸을 비운 뒤 `USER_ACTED`(보내지 않음). 시트·메뉴는 키를 받기 때문이다(열기 시트에 친 글자는 다른 파일을 고르고, Return은 「열기」·「N개 전송」을 누른다). 이 스크립트들이 카톡 PID로 보내는 키(멘션의 Shift+2·Return)는 이 시계에 잡히지 않는다(2026-12-08 실측: PID로 Shift를 누른 뒤에도 「마지막 키 뒤 초」가 그대로 늘었다).
    - 시험: 판정 갈래는 단위 시험(프로필에 따라 빌리기/기다리기, 돌려놓기 대상, 카톡을 떠난 사용자, 쓰는 창을 건드리면 안 되는 경우). 실제 화면(2026-12-08 23:32~23:34, 에이전트 전용 계정을 맨 앞 앱으로 두고 자기 나와의 채팅 입력칸에 화면 키보드로 친 확정 안 된 단어를 둔 채 — 사용자가 쓰는 중을 흉내, 한 번씩): 다른 방 1:1로 사진 1장 실제 전송 `FRONT_BORROW 사진·파일 시트 refocus=RESTORED` → `PHOTO_OK type=2`, 같은 방 답장 dry-run과 오픈채팅 멘션 dry-run 모두 `refocus=RESTORED`·`DRYRUN_OK`·내 새 글 0개. 세 번 모두 끝난 뒤 화면 키보드로 친 글자가 쓰던 칸에 이어 붙었다(키 입력이 멎기를 8~10초 기다린 뒤 진행). 사람이 쓰는 계정은 아래 `FRONT_OPEN` 뒤 입력 막힘의 원인을 못 가렸고 접근성 응답이 느릴 수 있어(아래) 기본은 끈다(돌려놓기가 같은 함수다).
  - 시험(2026-12-07): 카톡을 맨 앞으로 옮기는 시험은 사용자 화면의 창 순서를 바꾸므로 하지 않았다. 처음 판(쓰던 창을 부른 쪽이 넘겨주던 판)은 뒤에 있는 카톡에서 다른 창을 주 창·입력칸 초점으로 두고(「쓰는 창」 흉내) 닫힌 방을 두 번 열어 봤다 — 카톡 안에서는 본창·새 창이 잠깐 위로 왔다가 쓰던 창이 다시 맨 위·초점으로 돌아왔고, 초점이 쓰던 입력칸을 떠난 시간은 0.59초였다(본창 목록 0.37초 + 새 창 0.22초). 다만 두 번째에는 그 흉내 준비(뒤 창을 주 창으로) 때문에 카톡 창이 앞 앱 창을 37.6초 가렸다(위 굵은 글씨 항목). 지금 판(초점을 가져가기 직전에 스크립트가 직접 읽고, 카톡이 맨 앞 앱일 때만 돌려놓는 판)은 카톡이 맨 앞 앱인 상태로는 화면에서 돌려 보지 못했다 — 판정 갈래는 `front_plan`·`staged` 단위 시험으로, 화면 스크립트는 문법 검사와 카톡이 뒤에 있을 때의 창 열기 한 번(23:12, 3.9초, 새 창이 앞 앱 창 아래)까지만 했다. 카톡이 진짜 앞 앱일 때의 동작과 초점이 떠나는 시간은 그 길로 처음 보낸 실제 기록(`FRONT_OPEN` 줄과 창 열기 줄의 `refocus`)으로 확인한다.
  - 실제 동작(2026-12-08, 사람이 쓰는 계정이 맨 앞 앱, 사용자가 한 오픈채팅 대화 창 입력칸에 5글자를 쳐 둔 채 20초쯤 가만히 있을 때, 제목이 같은 방이 둘인 닫힌 오픈채팅방으로 글 1개): `FRONT_OPEN` → 창 열기 `OPENED`·`refocus` `RESTORED` → `TEXT_OK`·`CONTENT SAME` → `STAGE` `APP_IS_FRONT`(이번에 연 창 1개 닫음), 종료 코드 0. 창 순서를 0.1초 간격으로 적은 기록으로는 본창이 쓰던 창 위로 온 뒤 0.65초, 새 방 창이 뜬 뒤 0.46초 — 쓰던 창이 맨 위에서 벗어난 시간은 1.11초였고 그 뒤 쓰던 창이 다시 맨 위·입력칸 초점으로 돌아왔다. 입력칸 글자 수는 전후 5자로 같았다(약 0.7초 간격으로 읽은 표본 20개 가운데 다른 창이 초점이던 것은 1개). 새 방 창은 쓰던 창 아래에 22초 열려 있다가 닫혔다. 처음부터 끝까지 53.9초 — 창 열기 스크립트가 31초(채팅 탭 확인 9.0초, 줄 선택 뒤 Return까지 12초, 초점 되돌리기 9.4초)로 뒤에 있을 때(3.9초)보다 훨씬 느렸다. 한 번 해 본 값이다. **그 직후 사용자의 화면 키보드 입력이 그 입력칸에 들어가지 않았다**: 끝난 5초 뒤부터 13초 동안 19번 눌렀는데 글자 수가 그대로였고, 그 창을 다시 눌러도(2번) 그대로였다. 사용자가 다른 앱으로 갔다가 돌아온 뒤(끝난 지 약 8분) 다시 들어갔다. 그동안 접근성으로는 내내 그 창이 주 창, 그 입력칸이 초점으로 읽혔고 걸린 메뉴·시트·보안 입력은 없었다 — 접근성으로 주 창·초점을 돌려놓는 것만으로는 키 입력을 받는 상태까지 돌아오지 않는 것으로 보인다(원인을 확인한 것은 아니다, 한 번). 「초점이 돌아왔다」(`refocus` `RESTORED`)는 글자가 들어간다는 뜻이 아니다. 고쳐서 실제 입력까지 확인하기 전에는 사람이 쓰는 계정에서 이 길(`FRONT_OPEN`)을 쓰지 않는 편이 안전하다.
  - **그 입력 막힘을 다시 내 보려 한 시험(2026-12-08 밤) — 네 번 모두 재현되지 않았다. 원인은 못 가렸다.**
    - 뒤에 있는 카톡에서는 시험할 수 없다: 카톡 PID로 보낸 글자 키(`a`)는 뒤에 있는 카톡의 주 창 입력칸에 들어가지 않았다(초점·주 창을 맞춘 뒤에도 0글자, 멘션의 Shift+2와 다르다). 그래서 카톡을 맨 앞 앱으로 두고만 시험했다(사용자 허락 뒤, 에이전트 전용 계정, 각 20~30초).
    - 에이전트 전용 계정 세 번: ① 보통 키 신호(HID 탭으로 보낸 키) ② 손쉽게 사용 화면 키보드의 키를 실제로 누름(사용자와 같은 입력 길 — 화면 키보드는 맥 입력 소스 목록에 입력기로 등록돼 있고, 키 단추에는 접근성 누르기 동작이 없어 포인터로 눌렀다) ③ ②에 더해 여러 언어를 단어 단위로 가르는 입력기가 확정하지 않은 단어를 둔 채. 세 번 모두 `FRONT_OPEN`(닫힌 방 창 열기 → `refocus RESTORED`) 뒤에도, 연 창을 닫은 뒤에도 글자가 쓰던 칸에 들어갔다.
    - 사람이 쓰는 계정 한 번: 사용자가 칸에 글자를 쳐 두고 멈춘 뒤 열기를 시작했는데, 그 계정은 접근성 응답이 매우 느려(채팅 탭 확인 52초, 초점 되돌리기 48초 — 원인은 카톡이 아니라 System Events로 초점 요소를 읽은 것이었다, 위 §8 끝 「초점 요소」 항목. 직접 읽기로 바꾼 뒤 그 단계는 0.1초다) 그사이 사용자가 다시 치기 시작해 Return을 보내지 않고 멈췄다(`RETURN_NOT_QUIET` → `FAIL QUIET_TIMEOUT`). 본창이 초점을 가져갔다 `RESTORED`된 뒤 사용자가 친 글자는 들어갔다(25초에 누름 5번·글자 수 6번 바뀜).
    - 그 시험에서 찾은 결함과 고침: 「사용자가 다시 치는가」를 본창을 주 창으로 만든 뒤 Return 직전에야 봐서, 접근성이 느린 계정에서는 치던 글이 수십 초 동안 본창 목록으로 갔다. 이제 `kakao-open-ui.js`는 초점을 가져가기 전에 먼저 본다(`NOT_QUIET`).
    - 막혔던 한 번과 다른 점으로 남은 것: 그때는 같은 맥에서 약 8분 전에 Dock을 두 번 다시 띄웠다(그 뒤에도 입력은 됐다). 그날 밤 허락을 받아 Dock을 한 번 다시 띄웠다(23:55): 두 카톡의 접근성 응답은 앞뒤가 같았다(직접 읽기 0.12→0.11초, System Events 초점 읽기 4.2→4.3초) — Dock 재시작은 접근성 느림의 원인이 아니다. 사람이 쓰는 계정의 새 창 열기·닫기까지 다 한 재현은 아직 없다.
    - 막혔을 때 푸는 법(실측 한 번): 다른 앱으로 갔다가 Dock의 카톡 아이콘을 눌러 돌아온다. 그 창을 다시 누르는 것으로는 안 풀렸다.
    - 그래서 프로필 `front_open`(기본 true)을 두었다: false면 사용자가 그 카톡을 쓰는 중에는 닫힌 방 창을 열지 않고 `--front-wait`초 기다렸다 `FAIL APP_IS_FRONT NEEDS_OPEN`(열려 있는 창에 글만 넣는 `FRONT_SAFE`는 그대로). 사람이 쓰는 계정에서 켜 둘지는 그 사람이 정한다.
- **실측(2026-12-08, 에이전트 전용 계정의 나와의 채팅, 창 순서를 0.02초 간격으로 기록, 사용자는 화면 키보드로 입력하며 머물러 누르기를 쓴다).** 마지막 누름이 보통 창일 때 닫힌 방 창을 열어 글을 넣었다 지우기: 보던 창 위에 있던 시간 0초(`STAGE CLEAR`). 마지막 누름이 판 위일 때 같은 일: 10.2초 기다린 뒤 열었고 위에 2.07초 → 끝에서 숨김(`HIDDEN_COVERED`). 같은 조건에서 실제 글 전송: 위에 1.76초(창 열기부터 전송 단추까지) → `COVER_HIDDEN` → DB 확인(`SENT_OK`). 답장 메뉴를 띄워 답장 칸에 글을 넣었다 지우기: 위에 4.01초(메뉴부터 답장 칸 닫기까지) → 숨김. (이 세 번은 숨긴 카톡을 사용자가 보통 창을 누른 뒤 다시 보이던 판으로 재었다 — 누른 1.2~2.1초 뒤 맨 앞 앱 창 바로 아래에 다시 나타났다. 그 다시 보이기는 위 항목의 10:50 일로 없앰다.) 사진 1장 전송(창은 이미 열려 있음): 파일 고르기 시트와 채팅 창이 위로 온 지 0.69초에 사용자가 마침 보통 창을 눌러 스스로 내려갔고, 그 뒤에 뜬 확인 시트는 아래에 놓였다(`STAGE CLEAR`, `PHOTO_OK`). 숨겨 둔 앱에서 시작한 사진 고르기 시트 열었다 취소(사용자가 스크린샷 도구 판을 누른 직후): 앱을 보인 뒤 닫힌 방 창을 여는 동안 위에 7.22초, 시트가 떠 있던 0.99초 → 끝에서 다시 숨김(`REHIDDEN`). 누른 자리의 맨 위 창이 다른 앱의 투명 덮개(층 25)나 알림 센터(층 23)였던 누름도 보통 창 누름과 같았다(그 뒤에 보인 창이 아래에 놓임). 숨겨 두는 판으로 바꾼 뒤의 실제 답장 전송(닫힌 오픈채팅 방, 사용자는 화면 키보드로 입력 중): 10초 기다린 뒤 진행, 에이전트 계정 창 5~6개가 보던 창 위에 18.25초(앱 보이기 → 방 창 열기 → 답장 붙이기 → 전송) → 숨김, 답장으로 붙었고 DB 글이 파일과 같았다. **오래 걸리는 조작은 그 시간만큼 가린다** — 숨긴 앱은 조작할 수 없어 조작하는 동안은 보여야 하고, 앱을 보이면 열려 있는 창이 모두 보인다.
- **2026-12-08 오전에 실제 화면으로 확인하지 못했던 것과 오후에 돌려 본 결과.** ① 숨겨 둔 앱을 보인 직후의 조작: 한 번 해 본 사진 전송에서 파일 고르기 시트가 단추를 누른 뒤 약 5초 늦게 떠서, 4초만 기다리던 스크립트가 오류로 끝나며 시트를 열어 둔 채 남겼다(사진은 안 나감). 그 뒤 스크립트를 고쳤다 — 시트를 12초까지 기다리고, 포기할 때는 열려 있거나 뒤늦게 뜨는 시트를 「취소」로 닫는다(§8-1). ② 에이전트 전용 계정을 보낸 뒤 늘 숨기는 동작과, 숨긴 채로 사진·파일 올리기가 끝까지 되는지. ③ 진짜 멘션·공지 창 경로. **오후 결과(에이전트 전용 계정, 숨겨 둔 상태에서 시작, 마지막 누름은 보통 창, 맨 앞 앱은 화면 전체 크기 창을 가진 보통 앱, 창 순서를 0.02초 간격으로 기록 — 한 번씩):** 나와의 채팅에 사진 1장 — 닫힌 방 창을 열고 시트가 제때 떠 `PHOTO_OK type=2`, 창이 화면에 15.7초 있었고 보던 창 위에 있던 시간 0초, `STAGE REHIDDEN`. 파일 1개 — `ATTACH_OK type=18`, 8.3초·위 0초. 사람이 둘뿐인 오픈채팅방에서 진짜 멘션 — 닫힌 방 창을 열어 `MENTION_OK`·`CONTENT SAME`, 8.7초·위 0초. 내 오픈프로필 묶음 안의 1:1 창만 열기 — `OPEN_OK … OPENED`(프로필 줄 → 대화 목록 창), 마지막 누름이 화면 키보드 판이어서 10.2초 기다린 뒤 진행했고 위에 5.15초 → `REHIDDEN`. 공지 창 경로는 §8-7.
- **맨 앞 앱이 보통 창이 없는 덮개 앱일 때도 위로 간다(2026-12-08 오후, 2번) — 가림 확인은 같은 날 저녁에 고쳤다(아래 끝).** 노치에 붙는 덮개 앱(층 25 창을 가진 앱)을 사용자가 눌러 그 앱이 맨 앞 앱이 된 상태에서 숨긴 앱을 보이자, 창이 다른 앱의 보통 창 전부 위에 놓였다. 한 번은 엔진의 공지 읽기였고 그 덮개 앱의 보통 창이 창 순서 목록에 아예 없었다(40.2초 내내 위, `COVER_HIDDEN` 없음, 끝에서 `REHIDDEN`). 한 번은 시험 도구로 숨긴 앱을 보였을 때였고, 잠깐 떠 있던 그 앱의 작은 창 바로 아래에 놓였다가 그 창이 닫히자 맨 위가 되었다(12.8초). 두 번 다 `raise_risk` 판정은 「위험하지 않음」이었다. 가림 확인(`kakao-stage-ui.js`의 `covering`)은 맨 앞 앱의 맨 위 창과 견주고 맨 앞 앱에 보이는 창이 없으면 0을 돌려주므로, 이 경우에는 조작이 끝날 때까지 숨기지 않는다 — 에이전트 전용 계정은 끝에서 숨기니 가린 시간 = 조작 시간이다. **고친 뒤(2026-12-08 저녁)**: 가림 확인은 맨 앞 앱이 아니라 「대상 카톡이 아닌 맨 위 보통 창(층 0)」을 사용자가 보던 창으로 보고, 그보다 위에 있고 겹치는 카톡 창을 층과 상관없이 센다(`kakao-stage-ui.js` `coveringIn`) — 맨 앞이 노치 앱·Aside·피클·디스코드 무엇이든 같다. 50×50보다 작거나 거의 투명한 창(덮개)은 뺀다. 가상 장면 11개(디스코드 앞·노치 앱(층 25) 앞·Aside 앞 큰 창/작은 창·피클 창·사용자 카톡 창·「항상 위」 창(층 3)·화면 키보드 판(층 101)·보통 창 없음)를 실제 함수로 돌려 모두 기대대로 나왔고, 실제 화면 한 번(맨 앞 디스코드, 에이전트 계정 파일 2개 전송)에서 `COVER_HIDDEN covered=6`을 냈다. 맨 앞 앱이 노치 앱·Aside·피클인 채로 실제 화면을 돌린 것은 아직 없다(사용자 화면의 앱 순서를 바꾸는 시험은 하지 않는다). `raise_risk`(미리 판정)는 그대로라 그 경우에도 「위험하지 않음」으로 나올 수 있지만, 창을 낸 조작 뒤 가림 확인이 잡아 숨긴다.
- **방마다 「항상 위에 유지」(채팅 창 ⌘T)가 있다 — 켜진 방의 창은 다른 앱 창 위(층 3)에 떠 있다.** 카톡은 방마다 DB `NTSetting`의 `chat.window.alwaysontop:<chatId>`에 적고(끄면 값 0), 방 창을 다시 열 때 되살린다. 2026-12-08 20:25 에이전트 계정의 한 1:1 방 창이 디스코드 위에 떠 있었다: 그 방은 10-27에 「항상 위」가 켜졌고, 엔진이 20:23에 닫힌 그 창을 열어 보낸 뒤 열어 두는 계정이라 열어 두었고, 앱이 다시 보이자 다른 앱이 앞으로 와도 그 창만 위에 남았다(사용자가 ⌘T로 끔). 층 0 창만 적는 창 순서 기록에는 이 창이 나오지 않는다. 그래서 엔진은 방 정보를 읽을 때 이 값을 보고(`ALWAYS_ON_TOP chat=…`), 켜진 방은 이번에 연 창을 열어 두는 계정이어도 끝나면 닫는다. 가림 확인도 이 창을 센다(위 항목). 설정 자체는 사람이 켜 둔 것이라 엔진이 끄지 않는다. 엔진은 ⌘T를 보내지 않는다 — 화면 스크립트가 보내는 키는 멘션의 Shift+2와 창 열기의 Return뿐이다.
- **함정 — 누름 기록기를 launchd가 바로 띄우면 판을 못 알아본다.** 2026-12-08(macOS 27) LaunchAgent의 `ProgramArguments`에 실행 파일을 바로 적었을 때는 창 목록에 창 주인 이름이 없어(`?`) 모든 누름이 「판 아님」으로 적혔다(터미널에서 띄우면 잘 읽는다). 화면을 볼 권한이 있는 프로그램의 자식으로 띄운다 — 예: `ProgramArguments`를 `node -e '<자식으로 실행 파일을 띄우고 종료 신호를 넘기는 한 줄>' <실행 파일>`로(그 node가 이미 권한을 받은 경우). 기록기는 안 보이는 동안 상태 파일에 `"blind": true`를 적고 누름을 적지 않으며(틀린 기록을 남기지 않는다), 켤 때 출력에 `BLIND`를 찍는다. 그때 엔진은 짐작으로만 판정한다. 등록한 뒤 상태 파일의 `blind`와, 화면 키보드가 떠 있을 때 `panels`에 판 자리가 들어오는지 확인한다.
- **함정 — 엔진을 모듈로 읽어 둔 프로그램은 화면 스크립트를 고친 뒤 다시 켠다.** `kakao-send.py`를 모듈로 읽은 오래 도는 프로그램(감시 등)은 옛 파이썬 코드를 메모리에 들고 있고, 화면 스크립트(`kakao-*-ui.js`)는 부를 때마다 디스크에서 읽힌다. 화면 스크립트의 인자 뜻을 바꾸면 둘이 어긋난다(2026-12-08 `finish`의 끝 인자를 바꾼 뒤 7분 동안 옛 코드가 새 스크립트를 부를 수 있었다).
- **해 봤지만 안 되는 것**(2026-12-07): 앱을 숨긴 채 조작(창이 접근성 트리에서 사라진다), 창을 최소화해 두고 조작, 카톡 PID로 마우스 클릭 보내기, 스크립트로 창 자리 옮기기(`AXPosition` 설정 -25200), 창을 화면 구석에 세워 두기(새 창이 위에 뜨는 것 자체를 막지 못한다). 다른 앱의 창을 `AXRaise`하거나 다른 앱을 다시 활성화해 덮는 방법은 쓰지 않는다 — 사용자의 창 순서를 바꾼다.
- **다른 데스크톱(Space)에 두는 것도 안 된다**(2026-12-08, macOS 27.2.1, 모니터 1대, 에이전트 전용 계정 앱을 `com.apple.spaces`의 `app-bindings`로 둘째 데스크톱에 묶음 — Dock의 「옵션 → 다음에 할당」이 적는 자리이고 Dock을 다시 띄워야 적용된다. 한 번씩 해 봄). ① 묶은 앱을 켜는 순간 사용자가 보는 화면이 그 데스크톱으로 넘어갔다 — `open -g -j`로 뒤에서 숨긴 채 켜도. ② 그 데스크톱에 보이는 창은 접근성 창 목록(`AXWindows`, System Events의 `windows`)에 나오지 않는다(0개) — 엔진은 `FAIL WINDOW_OPEN_FAILED NO_CHAT_TAB`으로 끝났다. 앱을 숨기면 목록에 다시 나오고, 접근성 API로 직접 물으면 `AXMainWindow`·`AXFocusedWindow`로 본창까지는 닿는다. ③ 그 길로 본창 목록의 줄을 골라 Return으로 방을 열면 새 방 창은 묶은 데스크톱이 아니라 **사용자가 보는 데스크톱**에 열렸다(화면은 넘어가지 않았다) — 보낼 때 창이 보이는 것은 그대로다. ④ 그 방 창을 닫으면 본창이 주 창이 아니게 되어 닿는 길이 끊긴다. 숨긴 앱 보이기만으로는 화면이 넘어가지 않았다. 덧붙여 이 맥에서는 미션 컨트롤 화면의 단추(데스크톱 추가)가 Dock의 접근성 목록에 나오지 않아 스크립트로 데스크톱을 늘리지 못했다. 화면이 다른 데스크톱으로 넘어갔을 때는 System Events로 Ctrl+왼쪽(「왼쪽 Space로 이동」 단축키)을 보내 되돌릴 수 있었다. 닫힌 미션 컨트롤에 Esc를 보내면 맨 앞 앱이 그 키를 받는다 — 열려 있는지 확인한 뒤에만 보낸다.
- 확인하는 법: 「맨 앞 앱 이름이 그대로」는 증거가 아니다. 창 순서(`CGWindowListCopyWindowInfo`)를 짧은 간격으로 기록해 카톡 창이 보던 창보다 위에 있던 시간을 재거나, 화면을 60fps로 녹화해 본다.

### 8-7. 공지 읽기 — `kakao-notice-ui.js` (`--notice`)

- 공지 목록은 화면에서만 읽힌다(오픈채팅은 `NTChatMeta` type 1에 방을 만들 때의 「환영합니다…」 기본 문구(revision 0)만 있다). 대조할 원본은 DB에 있을 수 있다 — 채팅 글을 고정한 공지는 그 글(`NTChatMessage.message`), 톡보드 게시글 공지는 방에 공유할 때 생긴 `type 98` 글(「[글 공유] …」)의 `attachment.os[].ct`(그때의 글, 앞 500자까지 — 그 뒤 고친 내용은 없다). 방을 열 때마다 읽지 않는다 — 공지를 확인하라고 할 때만 `--notice`로 읽는다.
- 순서: 그 채팅 창을 카톡의 주 창으로 → 메뉴 「채팅 → 공지」 AXPress → 방 이름과 같은 제목의 공지 창이 따로 뜬다(속은 웹 화면 `AXWebArea`, 설명 「공지」) → 공지 항목을 `NOTICE_ITEM "…"`, 나머지 글자를 `NOTICE "…"` 줄로 찍는다 → 공지 창만 닫는다. 끝 줄 `NOTICE_OK <제목> <N칸> 공지<M>개`.
- **공지 항목은 글자 요소가 아니라 목록(`AXList`) 안 단추의 제목이다.** 게시글 공지는 「<글쓴이> <날짜> [중요 공지] <제목> <본문 앞 100자>…\n게시글 자세히 보기」(줄 첫 띄어쓰기는 빠진다), 채팅 글을 고정한 공지는 「<글쓴이> <날짜> <글 전문>」. 같은 목록의 「공지 해제」 같은 짧은 단추는 빼고 건드리지 않는다(누르면 공지가 풀린다). 위쪽의 「핀 고정이 중요 공지로 바뀌었어요.」 같은 안내 문구는 공지가 있는 방에서도 늘 뜬다(닫지 않았다).
- 카톡 26.10의 「채팅」 메뉴는 채팅방 서랍·공지·투표·일정·톡보드로 나뉘어 있다(그 앞 판의 「톡게시판」 이름도 찾아본다).
- **메뉴 막대에 「채팅」 메뉴가 없을 때가 있다** — 2026-12-08 16:07 두 계정 모두 Apple·앱·편집·창·도움말뿐이었고, 같은 방 창을 닫았다 다시 연 뒤(16:10)에는 있었다. 어떤 때 빠지는지는 아직 모른다. 그때는 채팅 창 위쪽 공지 띠(설명 「chatview banner …」 그림 바로 앞의 단추)를 누른다 — 중요 공지의 톡보드 게시글 창(같은 제목, 웹 화면 설명 「게시글」)이 뜬다. 그 창에는 본문 전문이 글자로 있고(한 줄에 하나), 옆줄에 공지 목록이 단추 제목으로 있다. 띠도 메뉴도 없으면 `NO_BOARD_MENU`. 띠 글(앞 100자와 「외 N개」)은 `NOTICE_BANNER` 줄로 찍는다. 이 길로 연 게시글 창을 엔진이 끝까지 읽은 것은 아직 해 보지 않았다(창 구조는 시험 도구로 읽음).
- **공지 창 찾기는 방 창을 빼고 「제목이 같은 창」·「누른 뒤 새로 생긴 창」만 훑는다.** 예전엔 누른 뒤 0.1초마다 모든 창의 요소를 8단까지 훑었는데, 메시지가 많은 방 창 하나에 3.5초(요소 979개), 창 5개에 6.9초라 60초 제한을 넘겼다(아래 ②). 같은 제목 창이 여럿이면 메시지 입력칸이 있는 창을 방 창으로 본다. 실패(`UI_TIMEOUT`·`AX_ERROR`·`UI_ERROR`·`NO_BOARD`) 뒤에는 `kakao-notice-ui.js <제목> --close`로 남은 공지·게시글 창만 닫고 `NOTICE_CLEANUP` 줄을 찍는다.
- 웹 화면 속 요소는 System Events로 읽히지 않아(역할이 null) AX C API로 읽는다. 본창에도 웹 화면(광고)이 있어 설명이 「공지」인 것만 고른다 — 2026-12-07 「웹 화면이 든 창」을 닫는 시험 스크립트가 본창까지 닫았다.
- 공지 창도 새 창이라 키 입력이 멎은 뒤에만 연다(§8-6). 2026-12-07 공지가 없는 방에서 3.4초, 가린 시간 0초, 읽힌 글 「현재 등록된 공지가 없습니다.」.
- 2026-12-08 다시 해 본 두 번(에이전트 전용 계정). ① 등록된 공지가 없는 오픈채팅방(참여자 280명대): `NOTICE_OK … 5칸`인데 42.8초 걸렸고(방 창을 연 뒤 공지 창이 뜨기까지 약 16초, 읽고 닫기까지 약 20초) 읽힌 것은 처음 한 번 뜨는 안내 문구(「핀 고정이 중요 공지로 바뀌었어요.」 등)였다. 약 6분 뒤 같은 공지 창의 요소를 다시 읽으니 「현재 등록된 공지가 없습니다.」였다. ② 다른 오픈채팅방(참여자 110명대): 공지 단계가 60초 제한에 걸려 `FAIL UI_TIMEOUT`, 그리고 같은 제목의 창이 둘 남았다 — 닫히지 않은 공지 창으로 보인다(엔진은 실패 뒤 공지 창을 닫지 않는다. 앱을 다시 켜서 없앴다). `NTChatRoom.noticeStatus`는 공지 유무가 아니다(값이 1인 방에 등록된 공지가 없었다). 공지가 있는 방은 채팅 창 위쪽에 공지 띠(설명 「chatview banner …」 그림)가 있다 — 읽기만으로 알 수 있다.
- 2026-12-08 16시, 고친 뒤(에이전트 전용 계정). ②의 방은 공지 2개(게시글 중요 공지 1·채팅 글 고정 1)가 걸린 방이었다. `NOTICE_OK … 5칸 공지2개`, 엔진 실행 6.1초, 다른 앱 창 위 0초, 숨긴 앱이 보인 시간 2.26초. 채팅 글 고정 공지는 DB 글과 220자 전부 같았고, 게시글 공지의 미리보기 100자는 DB `type 98` 공유 글·게시글 창 본문과 같고 줄 첫 띄어쓰기 1칸만 빠졌다.

### 8-8. 오픈채팅 나가기·들어가기·프로필 — `kakao-send.py`에 없는 기능, 실측 기록(2026-12-07)

- **맥 카톡에서는 오픈채팅 방 안의 내 프로필을 바꾸는 곳이 없다.** 들어갈 때 「프로필 설정」(기본프로필·카카오프렌즈)에서 고를 수만 있다. 들어간 뒤에 바꾸려면 폰에서 한다(방 메뉴 → 내 프로필 → 프로필 설정 — 기본 프로필·커스텀·오픈프로필). 바꾸면 상대 DB에서 같은 사용자 ID의 이름만 바뀐다.
- **맥에서 나가기**: 메뉴 막대 「채팅 → 채팅방 나가기」(⌘⌫)는 카톡이 뒤에 있을 때 꺼져 있어 눌리지 않는다. 채팅 창 안의 「메뉴」 단추 → 「채팅방 나가기」 → 확인 시트 「나가기」로는 된다. 단 「메뉴」 단추는 우클릭 메뉴처럼 창을 위로 올린다(`AXPress`가 1.5초 동안 대답하지 않아 1.9초 보였다). 확인 시트의 단추는 가림 0초. 나가면 그 방의 내 대화 기록이 지워진다 — 다시 들어간 직후에는 글이 하나도 없어서, 제목이 같은 방과 방 종류·인원 수까지 같으면 `TWIN_NO_UNIQUE_TEXT`로 멈춘다(방에 글이 하나 오면 그 글과 시각으로 풀린다).
- **맥에서 들어가기는 카톡이 스스로 앞으로 나온다.** 오픈채팅 참여 창을 띄우는 순간 앱이 자기를 활성화한다 — `open -g -a <앱> kakaoopen://join?l=…`로 넘겨도, 채팅 글 속 링크(`AXLink`)를 `AXPress`해도 같다(누른 뒤 0.7~2.2초). 숨기지 않고 되돌리는 길은 통하지 않았다: 그 앱의 `AXFrontmost`를 false로 넣어도(7.9초 앞에 있었다), `AXHidden`을 true로 넣어도(7.6초) 그대로였다. `AXFrontmost` 값은 누른 지 0.1~0.3초에 벌써 true로 나와 「실제로 앞에 나왔는가」 판정에도 쓸 수 없다.
  - 된 방법(화면 녹화 초당 60장으로 보인 시간 0초, 2번): 링크를 누른 뒤 System Events의 `frontmost`를 30ms마다 보다가 true가 되는 즉시(누른 지 약 0.1초 — 이때 창은 아직 전부 보던 창 아래다) `visible = false`, 앞 앱이 아닌 것을 확인하고 0.35초 뒤 `visible = true`. 그러면 2~3초 뒤 참여 창이 보던 창 아래에 뜨고 앱은 앞으로 나오지 않는다. 그 뒤 「오픈채팅 참여하기」 → 참여 코드(입력칸 `AXValue`에 넣는다 — 표준 입력으로만 넘기고 출력하지 않는다) → 「확인」 → 프로필 설정 「확인」은 모두 가림 0초다.
  - 실패한 변형: 조회가 느려(0.2초에 한 번) 1.2초에야 알아채고 0.15초 만에 다시 보이면 카톡이 또 앞으로 나와 되풀이된다(1.07초 보임). 알아채기를 기다리지 않고 누르자마자 한 번 숨겼다 보이면 나중에(1.9초) 그대로 앞으로 나온다(3.3초).
  - 맥 화면을 전혀 건드리지 않는 길은 폰에서 나가고 들어가는 것이다(들어갈 때 프로필도 그 자리에서 고른다).
- **함정 — 메뉴 막대의 하위 메뉴 항목을 `AXPress`하면 메뉴가 펼쳐진다.** 「채팅 → 채팅방 서랍」은 하위 메뉴라 누르자 「채팅」 메뉴(메뉴 층 101)가 화면 왼쪽 위에 펼쳐진 채 남았다(창 층만 재면 잡히지 않는다 — `CGWindowList`의 모든 층을 봐야 한다). `AXCancel`로 닫았지만 그 뒤 그 앱은 PID로 보낸 키(Return·화살표)와 종료 요청을 받지 않았고, 창 열기가 `NOT_OPENED_AFTER_PRESS`로 실패했다. 앱을 꺼다 켜야 풀렸다. `kakao-notice-ui.js`가 누르는 「공지」는 하위 메뉴가 아니라 괜찮다 — 메뉴 막대 항목을 새로 누르는 코드를 만들 때는 하위 메뉴가 아닌지부터 본다.

### 8-9. 사용자의 입력기 조합을 끊지 않기 — `kakao-ime-watch.py`·`kakao-ax.js` `waitImeQuiet`, `--ime-wait`

- **카톡은 뒤에 있어도 「전송」을 처리하는 순간 입력기를 카톡 입력칸에 잠깐 붙였다 뗄다.** 2026-12-09 에이전트 전용 계정 나와의 채팅에서: 「전송」 `AXPress` → 카톡 `performClick:`·`sendAction:` → 0.009초 뒤 입력기 기록 `Activate Server`(대상 앱 = 카톡) → 0.003~0.012초 뒤 `Deactivate Server`. 누름 10번 모두 그랬다(앱이 보일 때·숨긴 채, 칸에 초점을 준 뒤, 카톡 안 초점을 대화 표로 옮긴 뒤, 값을 넣고 단추가 켜진 지 4초 뒤 눌러도). 입력칸 값 넣기·지우기·읽기·초점 옮기기는 0번. 사진·파일의 시트 「전송」·창 열기는 그날 기록에서 0번. 전송 단추 대신 쓸 길은 없었다(값·선택 글에 줄바꿈을 넣어도 안 나가고, 메뉴 막대에 보내기 명령이 없다). 실행 파일에 `inputContext`·`discardMarkedText`가 있어 보낸 뒤 조합 정리를 부르는 것으로 보이나, 같은 함수를 뒤 프로그램에서 불러 보면 입력기가 붙지 않아 어느 호출인지는 정하지 않았다.
- **그래서 사용자가 다른 앱에서 단어를 조합하던 중이면 그 조합이 끊긴다.** 2026-12-09 10:18:00 사용자가 디스코드에 「바뀌」까지 치던 중(단어 단위로 언어를 고르는 입력기) 에이전트 계정이 글을 보내자, 그 뒤 친 글자가 새 단어로 잡혀 영어 「set」으로 들어갔고 커서가 풀렸다. 앞 앱·접근성 초점은 내내 그대로였다 — 「맨 앞 앱이 안 바뀜다」는 입력기를 지켜 주지 않는다.
- **「전송」(글·답장·멘션)과 멘션의 키(@·Return)는 조합 중이 아닐 때만 보낸다.** 순서: 단추가 켜지기를 기다린다(값을 넣고 약 0.05초) → `waitImeQuiet()`(kakao-ax.js) → 통과하면 곧바로 누른다. 통과 조건: 조합 기록기가 「조합 아님」이고, 마지막 입력기 기록(기록기의 `t`)과 마지막 키·누름 뒤 둘 다 2초(`IME_SETTLE`)가 지났다 — 단어를 막 확정하고 다음 글자를 치려는 참에는 누르지 않는다. 키·누름 시각만으로는 모자라다: 화면 키보드를 머물러 누르기로 누르면 시각이 약 0.5초 앞서 찍힌다(2026-12-09 사용자 화면 시험 — 처음 판의 「마지막 키 뒤 0.8초」는 단어가 확정된 지 0.044초 뒤에 통과했다). 기록기가 없거나 멈췄으면(표시 3초 넘게 낙음) 키·누름이 60초(`IME_BLIND`) 멎었을 때만. 한 번에 `--ime-wait`초(기본 90)까지 기다리고 못 기다리면 `IME_BUSY` — 엔진이 모두 `IME_TRIES`(4)번 다시 부르고, 그래도 조합 중이면 입력칸을 비우고 `FAIL IME_BUSY`(보내지 않는다). 답장이 `IME_BUSY`로 안 나간 것은 `--reply-fallback`이어도 보통 글로 바꿔 보내지 않는다. 환경변수 `KAKAO_IME_GATE=0`이면 보지 않는다(사람이 그 맥에서 글을 치지 않는 경우).
- **조합 기록기 `kakao-ime-watch.py`** — 조합 중인지는 나중에 물어볼 길이 없어 적어 둔다. macOS 기록(`log stream`)에서 입력기 공통 틀(InputMethodKit)이 남기는 네 줄(`Setting marked text`·`Inserting text`·`Activate Server`·`Deactivate Server`)만 받아, 마지막 줄이 `Setting marked text`면 조합 중으로 상태 파일(`~/.cache/kakaocli-skill/ime.json`, 환경변수 `KAKAO_IME_STATE`)에 적는다. 기록 줄에는 친 글자가 없다. 2026-12-09 실측: 키를 누른 뒤 0.03초 안에 줄이 오고 스트림 지연 1ms. 이 입력기(Araso)는 단어 전체를 조합 글자로 두다가 띄어쓰기·보내기에서 확정한다 — 치는 동안 대부분 「조합 중」이고, 단어 사이에서 열린다. 글자를 모두 지워 빈 조합으로 놓아두면 다음 줄이 올 때까지 「조합 중」으로 남는다(보내기를 미루는 쪽으로 틀린다).
  - 로그인할 때 뜨게 LaunchAgent로 건다. 화면 권한이 필요 없어 파이썬으로 바로 띄워도 된다(누름 기록기와 다르다). 예: `ProgramArguments` = `/usr/bin/python3 ~/.cache/kakaocli-skill/kakao-ime-watch.py`, `RunAtLoad` true, `KeepAlive` {`SuccessfulExit` false}(스트림이 끊기면 종료 코드 1로 끝나 다시 뛬다). 같은 상태 파일로 이미 하나 돌고 있으면 바로 끝난다.
  - **함정 — 스킬이 외장 디스크에 있으면 launchd가 띄운 파이썬이 그 파일을 못 연다**(2026-12-09 `can't open file … Operation not permitted`). 기록기를 `~/.cache/kakaocli-skill/`에 복사해 그 사본을 띄운다(누름 기록기 실행 파일도 거기 둔다). 기록기를 고치면 다시 복사하고 `launchctl kickstart -k gui/<uid>/<라벨>`로 다시 띄운다.
- **예외: 같은 카톡이 앞이고 다른 방에 일반 글을 보낼 때**는 위의 2초 휴지 대신, 원고를 대조한 뒤 앞 입력칸의 조합 범위(`AXTextInputMarkedRange` 길이 양수) 또는 마지막 입력기 신호가 300ms 안의 `Setting marked text`인지 본다. 앞 방 글은 읽지 않는다. 조합이 없으면 바로 누르고, 있으면 20ms씩 쉬며 다시 본다. 조합이 끝나거나 1초(`--ime-wait`가 더 짧으면 그 값)가 되면 누른다. 상한에 닿으면 `imeTimedOut: true`로 남고, 그때까지 조합 중이면 글자가 바뀔 수 있다. 기다리는 중 원고가 바뀌거나 사용자가 대상 방으로 오면 누르거나 지우지 않는다. 다른 앱·답장·멘션은 기존 대기를 유지한다.
- 남은 틈: 검사와 누름 사이 몇 ms 안에 사용자가 키를 누르면 그 한 글자의 조합은 끊길 수 있다. 입력기가 InputMethodKit을 쓰지 않으면 기록기가 조합 상태를 알 수 없다(그때는 대부분 「조합 아님」으로 남는다).

### (없앤 기능) 카카오 이모티콘 보내기

- 2026-12-07 `--emoticon`을 없앴다. 이모티콘 창의 탭·칸은 접근성으로 누를 수 없어 Aside Computer Use에 맡겼는데, 그 길은 창을 앞으로 올릴 수 있어 「뒤에서만」 규칙과 맞지 않는다. 아래 기록은 다시 만들 때 참고할 실측이다. `kakao-emoticon-ui.js`·`aside_cu.py`는 저장소에서 뺐다(이력에 남아 있다).

- `path`는 DB 이모티콘 글(`type` 6·12·20·25)의 `attachment.path` 그대로다: `<상품번호>.emot_<순번>.<확장자>`(예 `2222021.emot_003.png`). 작은 그림은 `https://item.kakaocdn.net/dw/<상품번호>.thum_<순번>.png`(PNG 210×210)로 받을 수 있다.
- 순서: 채팅 창의 「이모티콘 ⌘E」 AXPress로 이모티콘 창을 연다 → 그 상품의 탭을 고른다 → 순번 칸을 누른다 → 채팅 창 「전송」 AXPress → DB 새 글의 path가 요청과 같은지 본다(`EMOTICON_OK`) → 이모티콘 창을 닫는다.
- **탭·칸을 누르는 것만 Aside Computer Use로 한다.** 이모티콘 창의 탭·칸에는 접근성 누르기 동작이 없고, 격자의 `AXSelectedChildren`을 바꾸면 선택 표시만 될 뿐 입력칸에 붙지 않는다. 카톡 PID로 보낸 마우스 클릭·Return도 뒤에 있는 창에서는 먹지 않았다(2026-11-18 캡처로 확인). `aside_cu.py`가 `aside mcp --computer-use --app <번들 ID>`를 띄워 repl 도구로 `app.click(<요소 번호>)`를 부른다 — 모델을 거치지 않고, 맨 앞 앱·창 순서는 그대로였다. 필요한 것: Aside 앱과 CLI, Computer Use 켜짐(`aside settings computer-use enable`). 없으면 `FAIL ASIDE_…`.
- Aside는 화면이 바뀌면 앞서 받은 요소 번호를 거절하고(「That element changed since your last state」), 화면 밖 요소는 누르지 않는다(「no visible click bounds」). 그래서 누를 때마다 상태를 새로 읽고, 탭 줄은 「다음」·「이전」 단추로 넘기고, 격자는 스크롤 막대 값으로 내린다.
- **탭에는 이름이 없다.** 카톡이 지금 고른 탭의 상품번호를 DB `NTSetting`의 `emoticon.selecteditemid`에 바로 적으므로, 탭을 하나씩 누르며 그 값이 원하는 상품번호가 될 때까지 찾는다. 찾은 만큼 `~/.cache/kakaocli-skill/emoticon-tabs.json`에 적어 다음부터 바로 간다(탭 27개를 처음 다 훑을 때 약 22초, 표가 있으면 보내기까지 5.8초). 이모티콘 목록이 바뀌면 `emoticon_keyboard_revision`이 바뀌어 다시 찾는다. 이 맥 이모티콘 창에 없는 상품(폰에서만 쓴 것, 기간이 끝난 것)은 `EMOTICON_ITEM_NOT_OWNED`.
- **격자 칸 순서 = 이모티콘 순번**(셋째 칸 = `emot_003`, DB로 확인). 격자는 보이는 칸 근처만 접근성 트리에 올리므로(처음 20칸) 스크롤하면 「트리의 몇 번째 칸」과 순번이 어긋난다. `kakao-emoticon-ui.js <창 제목> cells [스크롤 값]`이 칸마다 실제 번호(`AXIndex`)와 화면 안에 있는지를 읽고, 원하는 번호가 보일 때만 그 자리의 칸을 누른다(순번 22번은 12.3초).
- 입력칸에 글이 있거나(`BOX_NOT_EMPTY`) 이미 붙은 사진·이모티콘이 있으면(`ALREADY_ATTACHED` — 입력칸이 비었는데 「전송」이 켜져 있다) 시작하지 않는다. `--dry-run`은 탭과 칸을 찾는 데까지만 하고 누르지 않는다.
- Aside는 MCP 서버마다 대화 목록에 「Aside CLI Computer Use」 세션을 하나 남긴다 — `aside_cu.py`가 끝날 때 이번에 새로 생긴 세션을 보관(archive)한다.
- `이모티콘`·`미니 이모티콘`·`다음`·`이전`과 Aside가 찍는 역할 이름(`스크롤 영역`·`이미지`·`스크롤 막대`·`버튼`)은 한국어 화면에서 확인한 값이다.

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
