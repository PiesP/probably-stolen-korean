# Probably Stolen 비공식 한국어 모드

Windows용 Steam 게임 Probably Stolen의 메뉴, 아이템, 특전, 인물 대화 등 7,438개 항목을 한국어로 번역했습니다. 별도의 모드 로더나 프레임워크는 필요하지 않습니다.

## 다운로드 및 설치

게임 버전 **1.0.2.2 (102-REV2)**에서 확인했습니다. **창작마당 구독과 수동 설치 중 한 가지만 선택하세요.** 다른 본편 번역 모드와 함께 사용하지 마세요.

### Steam 창작마당 구독

1. 수동 설치본을 쓰고 있다면 먼저 **English**로 전환하고 **Mods**에서 기존 모드를 비활성화한 뒤 게임을 종료하세요. 게임 폴더의 `Mods\ProbablyStolenKorean`을 `Mods` 밖으로 옮겨 백업하세요. 그대로 두면 수동 설치본이 우선 적용됩니다.
2. 게임을 종료한 상태에서 [Steam 창작마당에서 한국어 모드 구독하기](https://steamcommunity.com/sharedfiles/filedetails/?id=3863490224)를 열어 **구독**을 누르세요.
3. Steam 다운로드가 끝나면 게임을 실행하고 **Mods**에서 Steam 아이콘이 있는 **Probably Stolen Korean (PiesP)**을 선택하세요.

### GitHub 수동 설치

1. [v0.8.6 정식 버전과 설치·업데이트 안내](https://github.com/PiesP/probably-stolen-korean/releases/tag/v0.8.6)의 **Assets**에서 `ProbablyStolenKorean-v0.8.6.zip`과 `SHA256SUMS.txt`를 받아 파일을 확인하세요. **Source code**에는 설치용 모드가 없습니다.
2. 게임을 종료하고 압축을 푼 뒤 `ProbablyStolenKorean` 폴더만 게임 폴더의 `Mods` 안에 복사하세요. 게임을 실행하고 **Mods → Probably Stolen Korean (PiesP)**을 선택하세요.

### 활성화와 언어 선택

1. 실행 코드가 포함되어 있습니다. 출처와 권한 안내를 검토하고 신뢰할 때만 **Activate**를 선택하세요. 차단되면 중단하세요. 개발자 모드는 필요하지 않습니다.
2. 게임을 완전히 종료했다가 다시 실행하고 메인 메뉴 오른쪽 위 언어 목록 맨 아래에서 **한국어**를 선택하세요.

### 업데이트와 삭제

- 창작마당 구독본은 Steam 업데이트가 끝난 후 게임을 다시 실행하세요. 신뢰 승인을 다시 요청하면 변경 내용과 권한을 확인하세요.
- 구독 해제, 수동 업데이트 또는 삭제 전에는 먼저 **English**로 바꾸고 모드를 비활성화한 뒤 게임을 종료하세요. 구독본은 창작마당에서 구독을 해제하세요. 수동 설치본은 기존 폴더를 `Mods` 밖에 백업하고 업데이트할 때만 새 폴더를 복사하세요.

## 게임 화면

![밑바닥 소식지의 전력 부족 기사와 손님의 매입 조건](screenshots/01-news.jpg)

![전자 부품의 설명과 가격이 표시된 거래 화면](screenshots/02-trade.jpg)

## 오류 신고와 기능 요청

[기존 신고](https://github.com/PiesP/probably-stolen-korean/issues?q=is%3Aissue)를 먼저 검색해 주세요. 같은 문제가 있으면 해당 글에 댓글로 내용을 보태 주세요.

- [번역 및 표시 오류 신고](https://github.com/PiesP/probably-stolen-korean/issues/new?template=translation.yml) — 오역, 오탈자, 미번역, 어색한 말투, 글자 잘림이나 깨짐
- [모드 작동 오류 신고](https://github.com/PiesP/probably-stolen-korean/issues/new?template=mod.yml) — 설치, 활성화, 한국어 전환, 실행 중 충돌
- [기능 요청](https://github.com/PiesP/probably-stolen-korean/issues/new?template=feature_request.yml) — 모드를 사용하며 불편했던 점과 원하는 동작

개발자 한 명이 AI를 활용해 모드를 관리합니다. 외부 Pull Request나 패치 파일은 받지 않습니다.
오류와 개선 의견은 이슈로 알려 주세요. 개발자가 제보를 검토하고 직접 수정합니다.
보안 문제는 [비공개로 신고](https://github.com/PiesP/probably-stolen-korean/security/advisories/new)해 주세요.

게임과 모드 버전, 문제가 발생한 상황을 알려 주세요. 신고 내용은 공개되므로 스크린샷이나 오류 메시지에서 개인정보를 가려 주세요.

## AI 사용 안내

개발, 번역, 검수, 테스트와 문서 작성에 AI를 사용했습니다.

## 소스 코드와 라이선스

직접 개발한 모드 코드와 관리 도구에는 [MIT 라이선스](LICENSE)를 적용합니다.
번역 데이터, 게임 원본과 스크린샷은 적용 대상에서 제외합니다. [권리 안내](NOTICE.md)를 참고하세요.

번역 작업 파일은 공개하지 않습니다. 소스만으로는 정식 번역판을 만들 수 없으므로
게임에서 사용할 때는 위의 설치 방법을 따르세요. 코드 검증과 빌드 방법은
[개발 안내](CONTRIBUTING.md)에 정리했습니다.
