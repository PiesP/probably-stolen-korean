# Probably Stolen 비공식 한국어 모드 0.8.6

Windows Steam 버전 **1.0.2.2 (102-REV2), 빌드 27617545**용입니다.
메뉴, 아이템, 특전, 고객명과 대화 등 14개 표의 7,438개 항목을 번역했습니다.
번역 표 밖의 일부 영문은 남아 있을 수 있습니다.

## AI 사용 안내

개발, 번역, 검수, 테스트와 문서 작성에 AI를 사용했습니다.

## 설치 전 확인

게임 원본 수정이나 별도 프레임워크가 필요 없습니다. 다른 본편 번역 모드와 함께 사용하지 마세요.
아래는 GitHub 수동 설치 방법입니다. [창작마당](https://steamcommunity.com/sharedfiles/filedetails/?id=3863490224) 구독본과 함께 사용하지 마세요.

메인 메뉴 왼쪽 아래에 **102-REV2**가 표시되는지 확인하세요. 다른 버전에서는 모드가 작동하지 않을 수 있습니다. 이미 설치한 분은 파일을 확인한 뒤 아래 **업데이트와 복구**부터 읽어 주세요.

1. 아래 Assets에서 **ProbablyStolenKorean-v0.8.6.zip**과 **SHA256SUMS.txt**를 같은 폴더에 받으세요. 자동으로 생성되는 Source code 압축 파일에는 설치용 DLL이 없습니다.
2. 두 파일이 있는 폴더에서 PowerShell을 열고 다음 명령을 실행하세요.

```powershell
(Get-FileHash -Algorithm SHA256 .\ProbablyStolenKorean-v0.8.6.zip).Hash
```

결과가 SHA256SUMS.txt의 첫 64자리와 대소문자를 제외하고 일치해야 합니다. 다르면 설치를 중단하고 다운로드한 곳과 파일을 확인하세요.

## 처음 설치할 때

1. 게임을 종료하고 Steam 라이브러리에서 Probably Stolen의 관리 메뉴를 열어 로컬 파일을 찾아보세요. `Probably Stolen.exe`가 있는 곳이 게임 폴더입니다.
2. ZIP을 별도 폴더에 풀고 `README.ko.txt`를 읽어 주세요. **ProbablyStolenKorean** 폴더만 게임 폴더의 `Mods` 안에 복사하세요. `Mods`가 없으면 만드세요.
3. `Mods\ProbablyStolenKorean` 바로 아래에 `manifest.xml`과 `ProbablyStolenKorean.dll`이 있는지 확인하세요.
4. 게임을 실행하고 **Mods → Probably Stolen Korean (PiesP)**에서 출처와 신뢰 안내를 검토하세요. 신뢰할 때만 **Activate**를 선택하세요. 승인이 차단되면 설치를 중단하세요.
5. 게임을 완전히 종료했다가 다시 실행하세요. 메인 메뉴 오른쪽 위 언어 목록을 맨 아래까지 내려 **한국어**를 선택하세요. 개발자 모드를 켤 필요는 없습니다.

## 모드 안전 안내

이 모드는 매니페스트에 추가 권한을 요청하지 않습니다. 게임에서 표시하는 출처와 검사 결과를 직접 확인하세요. 안전 목록 갱신 경고가 뜨면 최근 차단 정보가 반영되지 않았을 수 있습니다. 출처나 신뢰 여부가 불확실하면 설치를 보류하세요.

## 업데이트와 복구

**먼저 메인 메뉴에서 언어를 English로 바꾸세요.**

- 업데이트하려면 게임을 종료하고 기존 `Mods\ProbablyStolenKorean` 폴더를 Mods 밖으로 옮겨 백업하세요. 위의 처음 설치 절차에 따라 새 폴더만 복사하세요. 게임을 실행하고 Mods에서 버전과 활성화 상태를 확인하세요. 활성화가 유지될 수 있습니다. 다시 승인을 요청하면 변경 내용과 권한을 검토하세요. 게임을 재시작하고 한국어를 선택하세요.
- 문제가 생기면 English로 전환하고 게임을 종료한 뒤 새 폴더를 Mods 밖으로 옮기세요. 이전 버전이 현재 게임과 호환될 때만 백업한 폴더를 원래 위치로 돌려놓으세요. 두 버전을 함께 두거나 파일을 섞지 마세요.

## 삭제

메인 메뉴에서 English로 전환하세요. Mods에서 **Probably Stolen Korean (PiesP) → Deactivate**를 선택한 뒤 게임을 종료하세요. `Mods\ProbablyStolenKorean` 폴더만 제거하세요.

## 0.8.6에서 달라진 점

- 전량 구매 할인율과 현물 배당을 명확하게 설명하고 정보상에게 정보를 구매하는 버튼을 알아보기 쉽게 바꿨습니다.
- 장터 의뢰와 암호표의 단서를 맞추고, 밀수품 위험 등급과 탐사·탄약 재생 관련 용어를 통일했습니다.
- 기계 사용 안내와 인물 대사를 다듬고, 거절하면 다시 제안받지 못하는 선택지를 명확히 표시했습니다.

## 오류 신고

- [번역 및 표시 오류](https://github.com/PiesP/probably-stolen-korean/issues/new?template=translation.yml) — 문제가 있는 문구와 장면을 알려 주세요. 글자가 잘리면 해상도와 말풍선 배율도 적어 주세요.
- [모드 작동 오류](https://github.com/PiesP/probably-stolen-korean/issues/new?template=mod.yml) — 설치 방법과 문제가 발생하기까지의 과정을 알려 주세요.

신고 내용은 공개됩니다. 개인정보를 가리고 전체 로그나 저장 파일은 올리지 마세요.
