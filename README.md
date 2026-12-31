# kakaocli-skill

> **본인 책임으로 쓴다.** 이 스킬은 카카오가 공식 지원하지 않는 방법(로컬 DB 복호화, 손쉬운 사용으로 화면 조작)을 쓴다. 결과는 사용자 본인 책임이다.
>
> **카톡 메시지 서버와는 직접 통신하지 않는다.** 읽기는 이 맥에 이미 있는 DB 파일만 연다. 보내기는 진짜 카카오톡 앱의 입력칸에 글을 넣고 전송 단추를 누르는 것이라, 서버가 보기에는 사람이 맥 카톡에서 직접 친 것과 같다. 카톡 서버 통신(LOCO 프로토콜)을 흉내 내지 않는다 — 알려진 계정 정지 경험담은 그 통신을 직접 흉내 낸 경우다. 그래서 서버가 이 스킬을 쓴다는 것 자체를 알아챌 길은 사실상 없다고 본다.
>
> **남는 위험은 사람이 직접 보내도 걸리는 기준이다.** 짧은 시간에 같은 글을 여러 방·여러 사람에게 많이 보내면 스팸으로 제한될 수 있다. 이 스킬에는 자동 반복 전송이 없고, 기본이 미리보기다(실제 전송은 `--send`). 사진 받기(`extract-photos.py`)는 앱이 받아 둔 서명 주소로 카톡 그림 서버(kakaocdn)에서 그림을 GET으로 받는다 — 메시지 서버가 아니라 그림 파일 주소다.
> 대화에는 상대방의 개인정보(이름·메시지·사진)가 들어 있다. 필요한 만큼만 읽고, 밖으로 옮기거나 공개할 때 주의한다.

맥 카카오톡의 로컬 DB를 읽고, 키보드·마우스 없이 손쉬운 사용(접근성)으로 채팅 창을 열고 글·사진·파일·답장·멘션을 보내는 에이전트 스킬이다. 앱 활성화·다른 앱 창 올리기·클립보드는 쓰지 않고, 카톡 창은 보던 창 아래에서 열려 조작된다(SKILL.md §8-6). 본문은 [`SKILL.md`](SKILL.md).

이 스킬을 어떻게 만들었고, 내 AI 에이전트 도리가 자기 카톡 계정으로 지내며 무엇에 막히고 어떻게 고쳤는지는 블로그 글 [「도리가 카톡을 쓰면서 배운 것」](https://yongjjang.tygb99.com/blog/kakaocli-agent/)에 적었다.

- 명령 하나로 처음 설정: DB와 내 계정을 찾아 열쇠를 만들고 설정 파일에 적기(`kakao_db.py setup`). kakaocli, Xcode 앱, Homebrew를 깔지 않아도 된다
- 방 목록·검색·읽기(`rooms`·`search`·`read`)와 SQL 조회. 이름 없는 단톡도 멤버 이름으로 보여 준다
- 발신자 이름 조인, KST 변환, 사진 원본 받기
- 열쇠를 화면에 찍거나 명령줄에 싣지 않기
- 큰 ID 정밀도, 보내는 중인 임시 줄, 수정 기록 같은 조회 함정
- 채팅 창으로 글·사진·파일을 보내고 DB로 전송 확인(기본은 미리보기, 실제 전송은 `--send`, `--dry-run` 지원). 사진·파일은 「파일전송」 단추로 뒤에서(클립보드 안 씀), 사진 여러 장도 같은 길로 「사진 N장」 묶음 하나로 간다. 예전 `--paste` 호출도 같은 길을 쓴다. 다른 앱을 활성화하거나 창을 올려 복구하지 않는다.
- 방 찾기(`--find`), 창 제목을 DB에서 읽어 닫힌 창을 알아서 열고 보낸 뒤 닫기, 꺼진 카톡을 뒤에서 켜기, 같은 글 두 번 막기(`SEND_DUPLICATE`), 한 번에 하나씩 보내기(잠금)
- 제목이 같은 방 가리기(목록 줄의 미리보기 글 → 연 창 안에 그 방에만 있는 글이 있는지 확인 → 가릴 글이 없으면 보내지 않음)
- 사용자가 카톡을 앞에 두고 쓰는 중이면 다른 방의 열린 창에 글만 넣고(`FRONT_SAFE`), 닫힌 방 창은 키 입력이 멎었을 때 열어 넣은 뒤 쓰던 칸으로 초점을 돌리기(`FRONT_OPEN`, 프로필 `front_open`). 사진·파일·답장·멘션은 기다리거나(`APP_IS_FRONT`, 기본) 프로필 `front_borrow`가 켜진 계정에서는 초점을 잠깐 빌려 하고 돌려놓기(`FRONT_BORROW` — 그사이 사용자가 누르면 멈춤)
- 카톡 앱을 둘 쓸 때 계정 설정(프로필)으로 고르기(`--profile`)
- 그 방의 공지 읽기(`--notice`, 시킬 때만)
- 닫힌 채팅 창 열기(본창 목록에서 그 방 줄을 선택하고 Return — 목록을 다 읽지 않고 DB 순서로 짐작한 줄 근처만 읽어, 655줄 목록에서 보내기까지 약 80초 → 약 6초. 카톡 설정 「오픈채팅 목록 분리」가 켜져 있으면 목록을 그 방 쪽(채팅/오픈채팅)으로 바꿔 찾고 되돌리기, 꺼져 있으면 한 목록에서 바로, 같은 이름 줄은 배지·미리보기로 고르기)
- 특정 글에 답장(오픈채팅은 「댓글」)하고 DB로 답장 연결 확인. 답장을 못 붙이면 입력칸을 비운 뒤 보통 글로 보내는 `--reply-fallback`
- 보낸 뒤 DB 글을 파일과 글자 대조(`CONTENT SAME`), 창 이름이 다른 방이면 `WRONG_ROOM`으로 알림, 실패해도 입력칸에 글을 남기지 않음
- 붙여 넣은 「@이름」이 아닌 진짜 멘션 칩 만들기. 사람은 사용자 ID로 고르고(`--mention-user`) 같은 닉네임이 또 있으면 화면을 건드리기 전에 멈춤
- 복제한 카톡 앱 등 다른 대상 앱(`--bundle-id`·`--pid`)
- 오픈채팅 댓글(스레드, `scope=3`, `threadId`) 판정

## 설치

**맥에 있는 것**: `/usr/bin/python3`와 git. 애플 「명령줄 도구」에 들어 있어, 처음이면 아래 1번으로 켠다.

**따로 까는 것**: [맥 카카오톡](https://apps.apple.com/kr/app/id869223134)(로그인한 상태), 파이썬 묶음 [`sqlcipher3`](https://pypi.org/project/sqlcipher3/) 0.7.0

```bash
# 1. 애플 명령줄 도구(이미 있으면 그렇다고 나온다). 창이 뜨면 「설치」를 누르고 끝나기를 기다린다
xcode-select --install
```

```bash
# 2. DB를 여는 파이썬 묶음
/usr/bin/python3 -m pip install --user sqlcipher3==0.7.0
# 3. 스킬 받기
git clone https://github.com/Tygb99/kakaocli-skill.git ~/skills/kakaocli-skill
mkdir -p ~/.claude/skills
ln -s ~/skills/kakaocli-skill ~/.claude/skills/kakaocli-skill     # Claude Code. 다른 에이전트는 그 에이전트의 스킬 폴더(예: ~/.agents/skills/)
```

4. 시스템 설정 > 개인정보 보호 및 보안 > **전체 디스크 접근 권한**에서 터미널(에이전트를 돌리는 앱)을 켜고, 그 앱을 껐다 켠다. 보내기까지 쓰려면 **손쉬운 사용**도 켠다.

```bash
# 5. 처음 설정(한 번)
cd ~/skills/kakaocli-skill
/usr/bin/python3 scripts/kakao_db.py setup
# 확인
/usr/bin/python3 scripts/kakao_db.py rooms
```

- `setup`이 막히면 `/usr/bin/python3 scripts/kakao_db.py status`가 빠진 것을 알려 준다. 나온 말마다 할 일은 SKILL.md §2에 있다.
- **명령은 `/usr/bin/python3`로 돌린다.** `sqlcipher3`는 깐 파이썬에서만 불린다. 그냥 `python3`라고 치면 Homebrew 파이썬이 잡힐 수 있다.
- **Homebrew `sqlcipher`가 이미 있으면** 2번은 건너뛰어도 된다. 그대로 찾아 쓴다.
- 애플 칩 맥, macOS 27에서 시험했다. **인텔 맥, macOS 12.7에서는 설치·읽기·글 보내기·답장을 확인했고**(2026-12-31), 사진·파일·멘션은 아직 시험하지 않았다.
- **예전에 kakaocli로 설치했다면**: 만들어 둔 env 파일과 `KAKAO_ENV_FILE`은 그대로 쓴다. 바뀐 것은 `derive-key.py`·`recover-uid.py`·`pick-account-hash.sh`가 `kakao_db.py setup` 하나로 합쳐진 것이다. kakaocli는 두어도 되고 지워도 된다. 지울 때 Homebrew `sqlcipher`도 함께 지워지면 위 2번을 한다.
- **화면 키보드를 안 쓰면 누름 기록 프로그램(`kakao-click-watch`)은 필요 없다.** 기본 설정 그대로 쓴다.
- 맥의 손쉬운 사용 「화면 키보드」로 글자를 치는 사람만 [references/onscreen-keyboard.md](references/onscreen-keyboard.md)를 보고 계정 설정 `"osk": true`(계정 설정을 안 쓰면 환경변수 `KAKAO_OSK=1`)와 누름 기록기를 켠다.
- 설치 확인: `/usr/bin/python3 -m unittest discover -s tests`(카톡을 건드리지 않는다).
- 에이전트를 새로 시작해야 스킬 목록에 나타난다. 「카톡 검색해줘」처럼 말했을 때 `kakaocli-skill`을 읽으면 설치된 것이다.
- SKILL.md의 `scripts/...` 명령은 이 폴더(`~/skills/kakaocli-skill`)에서 실행한다.
- 예전 이름 `kakaocli-auth`로 설치했다면: 폴더를 `kakaocli-skill`로 옮기고, 스킬 폴더의 `kakaocli-auth` 링크를 지운 뒤 위 `ln -s`로 다시 건다. 스크립트에 옛 경로(`.../kakaocli-auth/scripts`)를 적어 둔 곳도 바꾼다.
- 지우기: 심볼릭 링크와 클론 폴더를 지우고, 설정 파일 `~/.config/kakaocli-skill/secrets.env`(열쇠가 들어 있다)도 지운다. 묶음은 `/usr/bin/python3 -m pip uninstall sqlcipher3`로 지운다.

## scripts/

| 파일 | 하는 일 |
|---|---|
| `kakao_db.py` | 처음 설정(`setup`·`status`), 방 목록·검색·읽기(`rooms`·`search`·`read`), SQL 조회. 모듈로도 쓴다 |
| `kakao_account.py` | `kakao_db.py`가 쓰는 계정 찾기 — 기기 UUID, DB 파일, user ID, 열쇠(따로 실행하는 파일이 아니다) |
| `kakao-send.py` + `kakao-send-ui.js` | 채팅 창으로 글·사진·파일을 보내고 DB로 확인(보내기의 하나뿐인 입구) |
| `kakao_engine.py` | 계정 설정(프로필), 대상 앱 찾기·뒤에서 켜기, 잠금, 같은 글 막기, 키 입력이 멎기를 기다리기, 방 정보(제목이 같은 방 가리기) |
| `kakao-ax.js` | 화면 스크립트(`kakao-*-ui.js`)가 함께 쓰는 접근성 도우미 — System Events를 거치지 않고 카톡에 직접 묻는다(따로 실행하는 파일이 아니다) |
| `kakao-stage-ui.js` | 보내기 전후 창 상태 읽기·정리(카톡 창이 보던 창 위로 올라오지 않게) |
| `kakao-attach-ui.js` | 사진·파일을 「파일전송」 단추로 뒤에서 보내기(`--photo`·`--attach` 기본 길). 이름을 여러 개 주면 함께 골라 「사진 N장」 묶음 하나로 |
| `kakao-open-ui.js` | 본창 채팅 목록에서 닫힌 채팅 창 열기(보낼 때 알아서, 또는 `--open-only`) |
| `kakao-notice-ui.js` | 그 방의 공지 읽기(`kakao-send.py --notice`) |
| `kakao-reply-ui.js` | 글 하나에 답장·댓글(`kakao-send.py --reply-to`) |
| `kakao-mention-ui.js` | 진짜 멘션 칩(`kakao-send.py --mention`·`--mention-user`) |
| `kakao-ime-watch.py` | 입력기 조합 기록기 — 사람이 치던 한글이 끊기지 않게 「전송」을 기다린다(보통 키보드에도 필요, SKILL.md §8-9) |
| `kakao_click.py` · `kakao-click-watch.swift` · `kakao-click-watch.mm` | **화면 키보드를 쓰는 사람만** — 마지막 누름이 화면 키보드 위였는지 판단하고 적는다(두 기록기 중 하나만) |
| `extract-photos.py` | 사진 메시지의 원본 URL로 받아 방·발신자·시각 붙이기 |

## references/

에이전트가 필요할 때만 여는 문서다.

| 파일 | 여는 때 |
|---|---|
| `onscreen-keyboard.md` | 화면 키보드로 글자를 치는 맥에 설치할 때 |
| `send-details.md` | 보내기가 멈춘 까닭을 찾거나 화면 스크립트를 고칠 때 |
| `window-behavior.md` | 카톡 창이 화면을 가렸거나 초점을 다룰 때 |
| `unsupported.md` | 없는 기능(오픈채팅 나가기·들어가기, 이모티콘)을 만들 때 |

## 출처

DB를 여는 방법은 [kakaocli](https://github.com/silver-flight-group/kakaocli)(MIT, Copyright (c) 2026 Silver Flight Group, LLC)에서 배웠다. 스킬 이름도 거기서 왔다.

- `kakao_account.py`의 열쇠와 DB 이름 만들기는 kakaocli의 `Sources/KakaoCore/Database/KeyDerivation.swift`를 파이썬으로 옮긴 것이다. 원 구현은 [blluv의 gist](https://gist.github.com/blluv/8418e3ef4f4aa86004657ea524f2de14)를 기반으로 한다.
- 같은 파일의 기기 UUID·DB 파일·user ID 찾기는 kakaocli `DeviceInfo.swift`의 방식을 여러 코어로 다시 짠 것이다.
- `kakao_db.py`의 DB 여는 순서는 kakaocli `DatabaseReader.swift`를 따른다.
- kakaocli 라이선스 전문은 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

이 기기에서만 쓰는 값(자주 보는 방 등)은 `LOCAL.md`에 둔다. `.gitignore`로 저장소에서 빠진다. 열쇠와 user ID는 설정 파일(권한 600)에만 두고 저장소에 넣지 않는다.

## 라이선스

[MIT](LICENSE). 단 `scripts/kakao_account.py`·`scripts/kakao_db.py`에서 kakaocli를 옮긴 부분은 kakaocli의 MIT 고지를 따른다([`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)).
