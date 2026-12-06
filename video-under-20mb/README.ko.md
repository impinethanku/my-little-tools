# Video Under 20MB

[English](README.md)

게임 영상이나 짧은 클립을 Discord 같은 채팅창에 공유하려다가 용량 제한에 걸린 적이 있지 않나요?

저는 게임 영상을 녹화할 때 Medal을 사용하고 간단한 컷 편집도 Medal에서 합니다. 편집을 마친 뒤 다시 다른 프로그램을 열어서 압축하는 과정이 귀찮아 만들었습니다.

실행하면 Medal 편집 영상 폴더에서 최근 한 시간 내 수정된 영상만 찾아 FFmpeg로 20MB 미만으로 압축합니다. 일반 폴더에 영상을 넣어 압축하는 방식도 있습니다.

| 파일 | 줄이는 영상 |
|---|---|
| `compress_recent.bat` | Medal 편집 영상 폴더(기본 `C:\Medal\Edits`)에서 최근 1시간 안에 수정된 영상 |
| `compress.bat` | 배치 파일 옆 `originals` 폴더에 넣은 영상 |

두 파일 모두 더블클릭하거나, 영상 파일 또는 폴더를 끌어다 놓아 실행합니다. 처리는 같은 엔진(`compress.ps1`)이 하고, 설정 파일 하나(`compress.settings.json`)를 함께 씁니다. 결과는 기본적으로 배치 파일과 같은 폴더에 `원래이름.under20mb.mp4` 꼴로 저장됩니다. 목표 용량을 바꾸면 이름도 따라 바뀝니다.

## 먼저 FFmpeg 설치

이 도구는 FFmpeg의 `ffmpeg`와 `ffprobe`를 부릅니다. PATH 또는 `C:\ffmpeg\bin`에서 찾습니다. 둘 중 하나로 설치하세요.

**winget**
```
winget install --id Gyan.FFmpeg -e
```
설치한 뒤 열려 있던 탐색기·터미널을 닫았다가 다시 열어야 PATH가 반영됩니다.

**직접 받기**
1. https://www.gyan.dev/ffmpeg/builds/ 에서 `ffmpeg-release-essentials.zip`을 받습니다.
2. 압축을 풀어 `C:\ffmpeg`로 옮깁니다(`C:\ffmpeg\bin\ffmpeg.exe`가 되게).
3. 다른 위치에 두었다면 환경 변수 `Path`에 `bin` 폴더 경로를 넣습니다.
4. 새 터미널에서 `ffmpeg -version`이 나오면 됩니다.

## 설정

설정 파일이 없으면 기본값으로 동작합니다. 값을 바꾸려면 `compress.bat -InitSettings`로 예제를 복사해 `compress.settings.json`을 만든 뒤 메모장으로 엽니다(이미 있으면 덮어쓰지 않고 멈춥니다). 상대 경로는 배치 파일이 있는 폴더 기준입니다.

| 값 | 뜻 |
|---|---|
| `TargetMB` | 목표 용량(기본 20, 20,000,000바이트 미만) |
| `Manual.InputDir`, `Recent.InputDir` | 영상을 가져올 폴더 |
| `Manual.OutputDir`, `Recent.OutputDir` | 결과를 저장할 폴더 |
| `Recent.WithinHours` | 몇 시간 안에 수정된 영상까지 가져올지(기본 1) |
| `Manual.OriginalAction`, `Recent.OriginalAction` | 다 줄인 원본을 어떻게 할지. `Keep`(그대로 둠, 기본)이나 `Recycle`(휴지통으로) |

`-SettingsPath`로 다른 설정 파일을 지정할 수도 있습니다. 설정 파일은 개인 환경 값이 들어갈 수 있어 `.gitignore`에 들어 있습니다.

## 하는 일

1. `ffprobe`로 영상 길이를 읽고, 목표 용량의 95%(기본 19,000,000바이트)를 비트레이트 예산으로 삼아 영상 비트레이트를 계산합니다(소리 몫을 뺌).
2. H.264(`libx264`, `-preset medium`, `yuv420p`)로 2패스 인코딩합니다. 가로세로는 짝수로 맞추고, 소리는 첫 번째 트랙만 AAC 스테레오로, `-movflags +faststart`를 붙입니다.
3. 결과가 목표를 넘으면 비트레이트를 15% 낮춰 다시, 최대 4번 시도합니다.
4. 이미 목표 용량 미만인 MP4는 다시 인코딩하지 않고 복사만 합니다.
5. 결과에 영상 스트림이 있고 FFmpeg로 끝까지 디코드되는 것까지 확인한 뒤에야 원본을 설정대로 처리합니다. 기본은 원본 보존입니다.

읽는 확장자: mp4, mov, mkv, avi, webm, m4v, mts, m2ts. 하위 폴더는 찾지 않습니다.

- 같은 영상을 Medal에서 다시 편집하면 새 결과를 만듭니다. 이전 결과는 덮어쓰지 않고 `.2`, `.3`처럼 번호를 붙입니다. 처리한 기록(원본 경로, 크기, 수정 시각, 해시)은 출력 폴더의 `.video-under-size`에 저장되며 로컬 경로가 들어 있습니다.
- 목표가 작거나 영상이 길면 비트레이트가 모자라 음질·화질을 낮추고 경고를 냅니다. 4번을 시도해도 안 되면 더 큰 목표나 짧은 클립을 안내하고 끝냅니다.
- 다른 프로그램이 쓰고 있거나 인코딩 도중 바뀐 파일은 처리하지 않으며, 다시 실행하면 됩니다. 한 번에 한 실행만 파일을 처리합니다.

## 확인한 환경

Windows 11, Windows PowerShell 5.1, Gyan FFmpeg 2026-02-09 빌드에서 합성 영상으로 확인했습니다(mp4, mov).
