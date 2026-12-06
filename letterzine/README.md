# 레터진 letterzine

메일로 받는 웹진(뉴스레터)을 웹진마다 책 한 권으로, 회차별로 모아 읽는 안드로이드 앱입니다. Gmail 계정을 연결하면 구독 중인 웹진을 찾아 책장에 꽂아 줍니다.

- 책장: 웹진마다 글자 표지 한 권. 표지 보기와 목록 보기, 전체·안 읽음·저장함 탭
- 호 목록: 제목의 `#12`, `12호`, `Vol.12`, `EP12`, `12화` 같은 번호로 회차를 나누고, 번호가 없으면 받은 날짜를 호 이름으로 씀. 광고 메일은 빼지 않고 '광고' 표시
- 본문: 메일 원본 그대로. 읽던 위치를 기억해 책장 맨 위 '이어 읽기'로 돌아감
- 문장을 길게 눌러 고르면 '저장'으로 저장함에 모음
- 구독 취소, 친구에게 보내기(구독 링크 공유)
- 설정의 '예시 책장으로 보기'를 켜면 예시 웹진으로 둘러볼 수 있음

## 설치

안드로이드 10 이상. APK는 [Releases](https://github.com/impinethanku/my-little-tools/releases)에서 받습니다. Play 스토어 밖에서 받은 앱이라 설치 전에 두 가지를 허용해야 합니다.

1. **출처를 알 수 없는 앱 설치 허용**: APK를 연 앱(크롬이나 내 파일)에서 설치를 누르면 설정 화면으로 안내됩니다. **이 출처 허용**을 켜고 돌아와 설치합니다.
2. **갤럭시 '자동 차단' 끄기**: 갤럭시는 '자동 차단'이 켜져 있으면 Play 스토어 밖 앱 설치를 막습니다. **설정 → 보안 및 개인정보 보호 → 자동 차단**을 잠시 끄고 설치합니다. 설치한 뒤 다시 켜도 앱은 그대로 쓸 수 있습니다.

Play 프로텍트가 경고하면 **세부정보 더보기 → 무시하고 설치**를 누릅니다.

## Gmail 연결

레터진은 IMAP으로 메일을 읽습니다. Gmail 비밀번호가 아니라 **앱 비밀번호**(16자리)가 필요합니다.

1. Google 계정에 2단계 인증을 켭니다.
2. https://myaccount.google.com/apppasswords 에서 앱 이름(예: 레터진)을 넣고 만듭니다.
3. 앱의 설정 → Gmail 계정에서 메일 주소와 앱 비밀번호를 넣습니다.
4. 설정 → 책장에 꽂을 웹진에서 웹진을 고릅니다. 최근 6개월 동안 구독 취소 링크가 달린 메일을 보낸 곳이 목록에 뜹니다.

앱 비밀번호는 폰 안에 암호화해 저장하고, 메일 목록·저장한 문장·읽은 위치도 폰 안에만 둡니다. 따로 쓰는 서버는 없습니다. 앱 비밀번호는 같은 Google 계정 화면에서 언제든 지울 수 있습니다.

---

## English

An Android app (10+) that shelves the newsletters in your Gmail as one book per newsletter, sorted by issue. Get the APK from Releases. Because it comes from outside the Play Store, allow "Install unknown apps" for your browser or file app, and on Samsung Galaxy phones turn off **Auto Blocker** (Settings → Security and privacy) while installing. Connecting Gmail needs an **app password** (Google account with 2-Step Verification, then myaccount.google.com/apppasswords). Everything stays on the phone; there is no server. Turn on "예시 책장으로 보기" in settings to browse sample newsletters. The interface is in Korean.
