# Video Under 20MB

[한국어](README.ko.md)

Ever tried to share a game clip in a chat like Discord and hit the file size limit?

I record game footage with Medal and do simple cuts there too. Opening yet another program to compress the clip after editing was a chore, so I made this.

When you run it, it finds only the videos modified in the last hour in the Medal edits folder and compresses them to under 20MB with FFmpeg. You can also drop videos into an ordinary folder and compress those.

| File | What it compresses |
|---|---|
| `compress_recent.bat` | Videos modified within the last hour in your Medal edits folder (default `C:\Medal\Edits`) |
| `compress.bat` | Videos you put in the `originals` folder next to the batch file |

Double-click either one, or drag video files or a folder onto it. Both run the same engine (`compress.ps1`) and share one settings file, `compress.settings.json`. Results go next to the batch file by default. In Recent mode the name looks like `clip.under20mb.mp4`; in Manual mode the original extension stays in it, like `clip.mp4.under20mb.mp4`. If you change the target size, the name changes with it.

Dropped files and folders (only the files directly inside a folder) are processed instead of the input folder. In Recent mode the one-hour filter still applies to them.

## Install FFmpeg first

The tool calls FFmpeg's `ffmpeg` and `ffprobe`, looking on your PATH and in `C:\ffmpeg\bin`. Install it either way:

**winget**
```
winget install --id Gyan.FFmpeg -e
```
Close and reopen any open Explorer or terminal windows so the new PATH is picked up.

**Manual download**
1. Download `ffmpeg-release-essentials.zip` from https://www.gyan.dev/ffmpeg/builds/.
2. Unzip it to `C:\ffmpeg` so that `C:\ffmpeg\bin\ffmpeg.exe` exists.
3. If you put it elsewhere, add its `bin` folder to your `Path` environment variable.
4. In a new terminal, `ffmpeg -version` should print a version.

## Settings

Without a settings file the defaults apply. To change values, run `compress.bat -InitSettings` to copy the example to `compress.settings.json` (it stops if the file already exists), then edit it in Notepad. Relative paths are resolved from the batch file's folder.

| Key | Meaning |
|---|---|
| `TargetMB` | Target size (default 20, meaning under 20,000,000 bytes) |
| `Manual.InputDir`, `Recent.InputDir` | Where to read videos from |
| `Manual.OutputDir`, `Recent.OutputDir` | Where to write results |
| `Recent.WithinHours` | How many hours back to look (default 1) |
| `Manual.OriginalAction`, `Recent.OriginalAction` | What to do with an original once it is compressed: `Keep` (leave it, the default) or `Recycle` (send it to the Recycle Bin; originals outside a local drive are kept) |

`-SettingsPath` points at a different settings file. `-HomeDir` changes the folder that relative paths and the default `compress.settings.json` are resolved from; it defaults to the folder `compress.ps1` is in. This lets you keep the engine in one place and run it from your own batch files in another folder, each with its own settings, by passing `-HomeDir` (the example settings file is still read from next to `compress.ps1`). The settings file can hold personal paths, so it is listed in `.gitignore`.

## What it does

1. Reads the duration with `ffprobe` and uses 95% of the target (19,000,000 bytes by default) as the bitrate budget, minus the audio share.
2. Encodes H.264 (`libx264`, `-preset medium`, `yuv420p`) in two passes, with even width and height, the first audio track only as stereo AAC, and `-movflags +faststart`.
3. If the result is still over the target, lowers the bitrate by 15% and tries again, up to four attempts.
4. An MP4 that is already under the target is copied without re-encoding.
5. Only after the result has a video stream and decodes through to the end in FFmpeg does it touch the original, as your settings say. The default is to keep it.

Input extensions: mp4, mov, mkv, avi, webm, m4v, mts, m2ts. Subfolders are not searched.

- Running the same unchanged video again does nothing: it is reported as already processed. If you re-edit it in Medal, or a different video ends up with the same output name (for example a `.mov` and an `.mp4` with the same name in Recent mode), it produces a new result. Earlier results are never overwritten; a number such as `.2` or `.3` is added. A record of what was processed (source path, size, modified time, hash) is kept in `.video-under-size` in the output folder and contains local paths.
- With a small target or a long video, the bitrate may be too low: it lowers audio and video quality and warns you. If four attempts are not enough, it tells you to use a larger target or a shorter clip and stops.
- A file another program is using, or one that changes during encoding, is not processed; just run it again. Only one run processes files at a time.
- If compression fails, or the result does not play back, the original is left alone and nothing is published, whatever `OriginalAction` says.

## What I've checked

Windows 11, Windows PowerShell 5.1 and the Gyan FFmpeg 2026-02-09 build, with synthetic videos (mp4 and mov) and temporary folders. That covered the default run, re-editing the same file, same-name outputs, failing on an impossibly small target, a broken result, and `Recycle` in Recent mode. I have not run it against a real Medal folder, and other Windows or FFmpeg versions are untested.
