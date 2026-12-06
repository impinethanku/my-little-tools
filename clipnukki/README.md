# ClipNukki

복사한 이미지의 배경을 지워서 다시 클립보드에 넣어 주는 윈도우 트레이 도구입니다.
이미지를 복사하고 트레이 아이콘을 더블클릭한 뒤, 원하는 곳에 붙여 넣으면 됩니다.

[English](#english)

## 내려받기

[Releases](https://github.com/impinethanku/my-little-tools/releases/latest)에서 `ClipNukki.exe`를 받아 실행하세요. 설치 과정은 없습니다.

처음 실행하면 "Windows의 PC 보호" 창이 뜰 수 있습니다. 코드 서명을 하지 않은 프로그램이라서 그렇습니다.
1. 창에서 **추가 정보**를 누릅니다.
2. **실행**을 누릅니다.

## 쓰는 법

1. 브라우저, 캡처 도구, 탐색기 등에서 이미지를 복사합니다.
2. 작업 표시줄 오른쪽의 ClipNukki 아이콘을 더블클릭합니다.
3. "누끼 완료" 알림이 뜨면 포토샵, 피그마, 카카오톡 등에 붙여 넣습니다.

아이콘이 안 보이면 작업 표시줄 오른쪽의 **^** 를 누르세요. 윈도우 11은 새 아이콘을 그 안에 숨겨 둡니다. 거기서 아이콘을 작업 표시줄로 끌어다 놓으면 계속 보입니다.

처음 한 번은 모델 파일(214MB)을 내려받느라 시간이 걸립니다.
아이콘을 오른쪽 클릭하면 품질을 바꾸거나, 모델 폴더를 열거나, 종료할 수 있습니다.

| 품질 | 모델 크기 | 한 장 시간 | 최대 메모리 |
|---|---|---|---|
| 기본 | 214MB | 약 4초 | 약 6GB |
| 고품질 | 928MB | 약 6초 | 약 7GB |

시간과 메모리는 한 PC에서 잰 값이라 PC마다 다릅니다. 메모리가 8GB 이하인 PC에서는 다른 프로그램을 닫고 쓰는 편이 좋습니다.

이미지는 PC 밖으로 나가지 않습니다. 인터넷은 모델 파일을 처음 받을 때만 씁니다.

## 파일 위치

모델, 설정, 기록은 `%LOCALAPPDATA%\ClipNukki`에 저장됩니다. 지우려면 이 폴더를 지우면 됩니다.

## 라이선스

MIT(저장소 맨 위 LICENSE). 배경 제거 모델은 [BiRefNet](https://github.com/ZhengPeng7/BiRefNet)(MIT)이고, 모델 파일은 [rembg](https://github.com/danielgatis/rembg)(MIT)가 배포하는 ONNX 변환본을 받습니다.

---

## English

A Windows tray tool that removes the background from the image on your clipboard and puts the result back.
Copy an image, double-click the tray icon, then paste.

### Download

Get `ClipNukki.exe` from [Releases](https://github.com/impinethanku/my-little-tools/releases/latest) and run it. No installation needed.

Windows may show a "Windows protected your PC" screen because the app isn't code-signed. Click **More info**, then **Run anyway**.

### How to use

1. Copy an image from a browser, a screenshot tool, File Explorer, or anywhere else.
2. Double-click the ClipNukki icon in the taskbar tray.
3. When you see the "done" notice, paste into Photoshop, Figma, a chat app, and so on.

If you can't see the icon, click the **^** at the right end of the taskbar. Windows 11 hides new icons there; drag ClipNukki onto the taskbar to keep it visible.

The first run downloads a 214MB model file. Right-click the icon to change quality, open the model folder, or quit.

| Quality | Model size | Time per image | Peak memory |
|---|---|---|---|
| Default | 214MB | about 4 s | about 6 GB |
| High | 928MB | about 6 s | about 7 GB |

Measured on one PC, so your numbers will differ. On PCs with 8 GB of RAM or less, close other apps first.

Images never leave your PC. The internet is only used to download the model the first time.

The interface is in Korean.

### Files

Models, settings and logs are stored in `%LOCALAPPDATA%\ClipNukki`. Delete that folder to remove them.

### License

MIT. The background removal model is [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) (MIT), downloaded as the ONNX export published by [rembg](https://github.com/danielgatis/rembg) (MIT).
