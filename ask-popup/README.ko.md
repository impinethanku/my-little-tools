# Ask Popup (Claude Code 질문 팝업)

[English](README.md)

저는 Orca를 통해 여러 Claude Code 세션을 동시에 사용하고 있습니다. AI에게 작업을 맡기고 한참 기다렸다가 Orca 탭으로 돌아왔는데, 처음에 확인 질문을 해 놓고 작업을 시작조차 하지 않은 경우가 있지 않나요?

Claude Code에서 질문이 오면 화면 한쪽에 팝업을 띄워주는 도구입니다. 다른 프로그램에서 글을 입력하고 있어도 포커스를 가로채지 않습니다. 팝업에서 바로 답변할 수 있고 Ctrl+Enter로 전송하거나 Esc로 창을 닫을 수 있습니다. 어느 프로젝트에서 질문했는지 표시하며, 선택지 질문과 이미지 첨부도 지원합니다.

Claude Code 훅 기반이라 Orca 전용은 아닙니다. 다른 도구를 쓴다면 팝업을 생략할 앱이나 '앱에서 답할게요' 버튼이 앞으로 가져올 앱을 환경에 맞게 설정하면 됩니다.

![선택지 질문 팝업(한국어 화면)](images/choices-ko.jpg)

![질문으로 끝난 답을 표와 함께 보여 주는 팝업(한국어 화면)](images/text-ko.jpg)

## 하는 일

- **선택지 질문**(AskUserQuestion): 선택지와 설명, 직접 입력하는 칸을 보여 주고 고른 답을 Claude에게 넘깁니다.
- **질문으로 끝난 답**: Claude의 답이 질문으로 끝나면 표·목록까지 보여 주고 답하는 칸을 띄웁니다. 끝부분 3,000자까지만 보입니다. 질문인지 알아보는 규칙은 한국어와 영어의 구두점·요청 표현에 기대는 방식이라 놓치거나 잘못 띄울 수 있습니다.
- **앱에서 답할게요**: 팝업을 닫고, 설정한 앱을 앞으로 가져옵니다. 답을 대신 전달하는 기능은 아닙니다. 평소처럼 Claude Code에서 답하면 됩니다.
- Claude Code에서 먼저 답하면 떠 있던 팝업이 닫힙니다.
- 입력이 없으면 선택지 팝업을 띄우지 않거나(기본 120초) 닫습니다(기본 180초).
- 같은 세션의 중복 팝업은 막고, 여러 세션의 질문은 각각 창을 띄웁니다.
- WebView2를 못 쓰면 Windows Forms 창으로 대신 뜹니다.

## 설치

Windows, Python 3.10 이상, Windows PowerShell 5.1, 그리고 훅의 `args`와 `asyncRewake`를 지원하는 Claude Code가 필요합니다. 이 폴더를 오래 둘 곳에 놓고 PowerShell에서 실행합니다.

```powershell
python .\manage_hooks.py check      # WebView2 확인
python .\manage_hooks.py install    # 훅 등록(기존 설정은 백업하고, 다른 훅은 건드리지 않음)
python .\ask_popup.py settings      # 언어, 시간, 앱 등 설정 창
```

설치 후 Claude Code를 다시 엽니다. 지우려면 `python .\manage_hooks.py uninstall`을 실행합니다. WebView2 파일 넣는 법, 설정 항목 전체, Orca·Windows Terminal·VS Code 설정 예시는 [USAGE.md](USAGE.md)(영어)에 있습니다.

기본 화면 언어는 영어이고, 설정에서 `LANGUAGE`를 `ko`로 바꾸면 한국어로 뜹니다. 설정은 소스를 고치지 않고 `ask-popup.local.json`에 저장됩니다.

## 확인한 환경

- 화면 밖에서 돌린 자동 시험: 훅 입출력, 설정 저장·거절, 훅 설치와 제거(다른 훅 보존), 중복·동시 팝업, 먼저 답했을 때 팝업 종료, WebView2 로딩과 Windows Forms 폴백, 한영 질문 판별 시험 문장 22개. 테스트는 `python -m unittest discover -s ask-popup -v`로 돌립니다.
- 실제 데스크톱(Windows 11, 배율 175%와 200% 모니터 3대): 다른 앱에 입력하는 중 팝업이 떠도 포커스를 가져가지 않음, 클릭 뒤 키보드 입력, Ctrl+Enter, Esc, 한글 조합 입력, 복수 선택, 긴 표가 든 창을 다른 모니터로 옮겨도 스크롤과 입력이 됨.
- Orca에서 Claude Code 세션 두 개를 동시에 돌려, 팝업에서 고른 답과 원래 세션에 먼저 입력한 답이 각각 해당 세션에 전달되는 것을 확인했습니다.
- 실제 클립보드의 이미지를 Ctrl+V로 붙여 보내는 경로는 아직 시험하지 못했습니다(붙여넣기 처리와 파일 저장은 각각 확인).
- 시험한 Claude Code 버전은 2.1.334입니다.

끄기: 이 폴더에 `ask_popup.off`라는 빈 파일을 만들면 새 팝업을 띄우지 않습니다. 기록은 `%TEMP%\claude_ask_popup.log`에 남습니다.
