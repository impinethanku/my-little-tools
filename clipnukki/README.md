# ClipNukki

[한국어](README.ko.md)

When I'm working on a design, removing the background from one image can mean opening another program, saving a PNG and loading it back in. ClipNukki skips that.

Copy an image, double-click the ClipNukki icon in the Windows tray, and paste the result straight into your work. Nothing is saved to disk. After the model has been downloaded once, everything runs locally.

"Nukki" comes from the Korean design term 누끼 따기 (nukki ttagi), which means cutting a subject out of its background.

![Same photo, background removed with the Lite model (left) and the General model (right)](images/lite-vs-general.jpg)

Left: Standard (Lite model). Right: High quality (General model). Same photo.

## Download

Get `ClipNukki.exe` from [Releases](https://github.com/impinethanku/my-little-tools/releases/latest) and run it. There is no installer. On the first run the settings window opens by itself, showing whether the model is ready and how to use ClipNukki.

Windows may show "Windows protected your PC" because the app isn't code-signed. Click **More info**, then **Run anyway**.

## Use

1. Copy an image from a browser, a screenshot tool, File Explorer or anywhere else.
2. Double-click the ClipNukki icon in the tray.
3. When the "done" notice appears, paste.

If you can't see the icon, click the **^** at the right end of the taskbar. Windows 11 hides new tray icons there; drag ClipNukki onto the taskbar to keep it visible.

Right-click the icon to switch model or language, open the model folder, or quit. The interface follows your Windows display language by default, and you can pick English or Korean yourself.

## Supported formats

| | Formats |
|---|---|
| Input | Clipboard images (PNG, DIBV5, DIB), and image files copied in File Explorer that Pillow can read, including WebP files. Only the first frame of a multi-frame file is processed |
| Output | PNG and DIBV5, which keep transparency, and a DIB composited on white |

WebP is input only; ClipNukki does not write WebP. Whether the transparent background survives depends on which clipboard format the receiving app takes: some get transparency, others get the white-background version.

## Good to know

- If you copy something else while an image is being processed, your new copy is left alone and is not overwritten by the result.
- An image that is already mostly transparent (more than 5% of pixels with almost no opacity) skips background removal. When removal does run, the original semi-transparent areas and colors are kept.
- The model is unloaded from memory after 5 idle minutes.
- A model file is checked once, after it downloads or the first time an existing file is used. A damaged or incomplete file shows as damaged in Settings and is downloaded again. A file that passed is not checked again unless it changes.
- If the result can't be put on the clipboard, the image you copied is put back (its image formats and a File Explorer file list, not other content such as text copied with it). The notice says whether it was put back fully or only partly. If part of the original couldn't be kept before the clipboard was cleared, that also counts as partly. If nothing could be put back, the notice asks you to copy the image again. If only some result formats could be written, a notice says some apps may paste it without transparency.
- If a setting can't be saved, Settings says so and keeps the previous value. Changing the model folder copies the models first and deletes the old ones only after the new folder is saved, so a failure leaves the old folder as it was. If the new path is the same folder under another name (a symbolic link, a junction or an 8.3 short name), nothing is moved or deleted.

## Models and performance

The first run downloads the model you picked. Standard is the default.

| Model | Download | Time per image | Peak memory |
|---|---|---|---|
| Standard (Lite model, default) | 214 MiB | about 4 s | about 6 GB |
| High quality (General model) | 928 MiB | about 6 s | about 7 GB |

Time and memory were measured on 2026-11-27 on one PC (AMD Ryzen 9 9900X3D, 64 GB of RAM) on the CPU with four photos. Peak memory was checked again on 2026-12-06 with a 1920x1080 image: 5.9 GB and 6.7 GB. Your numbers will differ. In a clean Windows 11 Sandbox with 8 GB of RAM, the first run (download plus one image) took 17.5 s and peaked at 5.3 GB. On PCs with 8 GB of RAM or less, close other apps first.

Images never leave your PC. The internet is used only to download the model the first time.

## What I've checked

- On Windows, with the real clipboard: PNG, DIBV5 and DIB input and output, a WebP file copied in File Explorer, simulated browser copies, and keeping a new copy made during processing.
- Pasting the result: Photoshop 27.10 keeps the transparent background (it pastes as a new layer).
- Recovery after an interrupted download, a full disk, a failed settings save, a failed or partial folder move and failed clipboard writes was tested in a separate test setup by simulating each failure, not on a really full disk or with another app locking the clipboard.

## Settings

Right-click the tray icon and choose **Settings...**. The top of the window says whether the model is ready. If it isn't, **Download now** shows the progress, and if the download fails, **Try again** appears with the reason (connection or disk space). Below that are the three steps for using ClipNukki and a table that compares the two models by speed, result, download size and memory. If this PC has less memory than the selected model needs plus 2 GB, a red warning appears under the table.

You can also start ClipNukki with Windows and pick the language. The model folder is under **Show advanced settings**. On a small screen the window fits the screen: the upper part scrolls (up and down, and sideways on a narrow screen) and **Close** stays at the bottom. Changes are saved right away, and the window says when each one takes effect. When you change the model folder, models you already downloaded are moved to it, so nothing is downloaded again.

![ClipNukki settings](images/settings-en.png)

## Where files go

Models, settings, the model check record (`models_verified.json`) and logs are stored in `%LOCALAPPDATA%\ClipNukki` by default (the model folder can be changed in Settings). Delete that folder to remove them. "Start with Windows" adds a `ClipNukki` entry to the current user's startup list (`HKCU\...\Run`); turn it off in Settings to remove it.

## Build from source

Install Python and the packages in `requirements-build.txt`, then run `.\build.ps1` in PowerShell. It produces `dist\ClipNukki.exe` (a single-file PyInstaller build).

## License

MIT (see LICENSE at the top of the repository). The background removal model is [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) (MIT), downloaded as the ONNX export published by [rembg](https://github.com/danielgatis/rembg) (MIT).
