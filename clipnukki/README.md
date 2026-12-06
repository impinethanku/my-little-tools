# ClipNukki

[한국어](README.ko.md)

When I'm working on a design, removing the background from one image can mean opening another program, saving a PNG and loading it back in. ClipNukki skips that.

Copy an image, double-click the ClipNukki icon in the Windows tray, and paste the result straight into your work. Nothing is saved to disk. After the model has been downloaded once, everything runs locally.

"Nukki" comes from the Korean design term 누끼 따기 (nukki ttagi), which means cutting a subject out of its background.

![Same photo, background removed with the Lite model (left) and the General model (right)](images/lite-vs-general.jpg)

Left: Lite model. Right: General model. Same photo.

## Download

Get `ClipNukki.exe` from [Releases](https://github.com/impinethanku/my-little-tools/releases/latest) and run it. There is no installer.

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

## Models and performance

The first run downloads the model you picked. Lite is the default.

| Model | Download | Time per image | Peak memory |
|---|---|---|---|
| Lite (default) | 214 MiB | about 4 s | about 6 GB |
| General (higher quality) | 928 MiB | about 6 s | about 7 GB |

Measured on one PC on the CPU, so your numbers will differ. On PCs with 8 GB of RAM or less, close other apps first.

Images never leave your PC. The internet is used only to download the model the first time.

## What I've checked

- On Windows, with the real clipboard: PNG, DIBV5 and DIB input and output, a WebP file copied in File Explorer, simulated browser copies, and keeping a new copy made during processing.
- Pasting the result: Photoshop 27.10 keeps the transparent background (it pastes as a new layer). Illustrator 30.8.2 pastes it on white. Premiere Pro 26.5.2 does not accept a pasted clipboard image.

## Where files go

Models, settings and logs are stored in `%LOCALAPPDATA%\ClipNukki`. Delete that folder to remove them.

## Build from source

Install Python and the packages in `requirements-build.txt`, then run `.\build.ps1` in PowerShell. It produces `dist\ClipNukki.exe` (a single-file PyInstaller build).

## License

MIT (see LICENSE at the top of the repository). The background removal model is [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) (MIT), downloaded as the ONNX export published by [rembg](https://github.com/danielgatis/rembg) (MIT).
