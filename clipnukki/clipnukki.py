"""ClipNukki: 트레이 아이콘을 더블클릭하면 클립보드 이미지의 배경을 지우고 다시 클립보드에 넣는다.

- 모델: BiRefNet (MIT). 처음 쓸 때 %LOCALAPPDATA%\\ClipNukki\\models 에 내려받는다.
  기본은 Lite이며 메뉴에서 General을 고를 수 있다.
- 전처리·후처리는 rembg의 BiRefNet 세션과 같다(1024x1024, ImageNet 정규화, sigmoid).
- 클립보드에는 PNG(투명), DIBV5(투명), DIB(흰 배경)를 같이 넣는다. 앱마다 읽는 형식이 달라서다.
"""
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
from contextlib import contextmanager
from ctypes import windll

import pywintypes
import win32api
import win32clipboard as wcb
import win32con
import win32event
import win32gui
import winerror
from PIL import BmpImagePlugin, Image, ImageChops, ImageDraw, ImageOps

APP = "ClipNukki"
DATA = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP)
MODELS_DIR = os.path.join(DATA, "models")
PERSONAL_DIR = globals().get("PERSONAL_DIR")
LOG = os.path.join(PERSONAL_DIR or DATA, "clipnukki.log")
CONFIG = os.path.join(PERSONAL_DIR or DATA, "config.json")
BUNDLE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(BUNDLE, "clipnukki.ico")

MODELS = {
    "lite": {
        "file": "birefnet-general-lite.onnx",
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx",
        "md5": "4fab47adc4ff364be1713e97b7e66334",
        "bytes": 224_005_088,
    },
    "general": {
        "file": "birefnet-general.onnx",
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx",
        "md5": "7a35a0141cbbc80de11d9c9a28f52697",
        "bytes": 972_666_916,
    },
}

WM_TRAY = win32con.WM_USER + 20
ID_RUN, ID_QUIT, ID_LITE, ID_GENERAL, ID_FOLDER = 1001, 1002, 1003, 1004, 1005
LANGUAGE_IDS = {1006: "auto", 1007: "en", 1008: "ko"}
IDLE_UNLOAD = 5 * 60
PNG_FORMAT = wcb.RegisterClipboardFormat("PNG")

EN = {
    "title": "ClipNukki",
    "tip": "ClipNukki: double-click to remove the background",
    "welcome": "Copy an image, then double-click this icon.\n{model} downloads {size} on first use.",
    "run": "Remove background",
    "lite": "Lite (faster)",
    "general": "General (higher quality)",
    "download_label": "{model}, download {size}",
    "quality": "Model: {model}",
    "next_download": "\nDownloads {size} on next use.",
    "folder": "Open model folder",
    "quit": "Exit",
    "language": "Language",
    "auto": "System language",
    "download_percent": "Downloading {model}: {percent}% ({size})",
    "download": "Downloading {model} ({size})",
    "download_failed": "Could not download the model. Check your Internet connection and try again.",
    "bad_model": "The downloaded model is damaged. Try again.",
    "loading": "Loading model",
    "working": "Removing background",
    "clipboard_error": "Could not open the clipboard. Try again.",
    "clipboard_changed": "The clipboard changed during processing. Your newer copy was kept.",
    "no_image": "No image on the clipboard. Copy an image and try again.",
    "skipped": "The image already had a transparent background. Its pixels were kept.",
    "done": "Background removed in {seconds:.1f}s. You can paste the result.",
    "memory": "Out of memory. Close other apps or switch to Lite.",
    "error": "Failed: {error}",
}
KO = {
    "title": "클립보드 누끼",
    "tip": "클립보드 누끼: 더블클릭",
    "welcome": "이미지를 복사하고 이 아이콘을 더블클릭하세요.\n{model} 모델은 첫 사용 시 {size}를 내려받습니다.",
    "run": "누끼 따기",
    "lite": "기본 (빠름)",
    "general": "고품질 (느림)",
    "download_label": "{model}, {size} 받기",
    "quality": "품질: {model}",
    "next_download": "\n다음 누끼 때 모델 {size}를 내려받습니다.",
    "folder": "모델 폴더 열기",
    "quit": "종료",
    "language": "언어",
    "auto": "시스템 언어",
    "download_percent": "{model} 모델 내려받는 중 {percent}% ({size})",
    "download": "{model} 모델 내려받는 중 ({size})",
    "download_failed": "모델을 내려받지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.",
    "bad_model": "내려받은 모델이 손상됐습니다. 다시 시도해 주세요.",
    "loading": "모델 불러오는 중",
    "working": "누끼 따는 중",
    "clipboard_error": "클립보드를 열 수 없습니다. 다시 시도해 주세요.",
    "clipboard_changed": "처리 중에 클립보드가 바뀌어 새로 복사한 내용을 유지했습니다.",
    "no_image": "클립보드에 이미지가 없습니다. 이미지를 복사한 뒤 다시 눌러 주세요.",
    "skipped": "이미 배경이 투명해 이미지의 픽셀을 그대로 유지했습니다.",
    "done": "누끼 완료. 붙여 넣으면 됩니다 ({seconds:.1f}초).",
    "memory": "메모리가 부족합니다. 다른 프로그램을 닫거나 기본 품질로 바꿔 보세요.",
    "error": "실패: {error}",
}

os.makedirs(MODELS_DIR, exist_ok=True)
_session = None
_session_key = None
_session_lock = threading.Lock()
_busy = threading.Lock()
_unload_timer = None


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    model = cfg.get("model")
    if not isinstance(model, str) or model not in MODELS:
        cfg["model"] = "general" if PERSONAL_DIR else "lite"
    if cfg.get("language") not in ("auto", "en", "ko"):
        cfg["language"] = "ko" if PERSONAL_DIR else "auto"
    return cfg


def save_config(cfg):
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    os.replace(tmp, CONFIG)


config = load_config()


def tr(key, **values):
    language = config["language"]
    if language == "auto":
        language = "ko" if (windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x12 else "en"
    return (KO if language == "ko" else EN)[key].format(**values)


def model_size(key):
    return f"{MODELS[key]['bytes'] / (1024 ** 2):.0f} MiB"


def model_path(key):
    model = MODELS[key]
    if PERSONAL_DIR:
        xdg = os.environ.get("XDG_DATA_HOME")
        legacy_home = os.environ.get("U2NET_HOME") or os.path.join(xdg or "~", ".u2net")
        default_home = os.path.join(xdg, "rembg") if xdg else os.path.join("~", ".rembg")
        rembg_home = os.environ.get("U2NET_HOME") or os.environ.get("REMBG_HOME", default_home)
        model_name = os.path.splitext(model["file"])[0]
        for directory in (os.path.join(rembg_home, "models", model_name), legacy_home):
            cached = os.path.join(os.path.expanduser(directory), model["file"])
            if os.path.isfile(cached) and os.path.getsize(cached) == model["bytes"]:
                return cached
    return os.path.join(MODELS_DIR, model["file"])


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def open_url(req):
    # 갓 설치한 윈도우는 루트 인증서를 처음 쓸 때 받아 오는데, 파이썬은 그 과정을 거치지 않아
    # 인증서 확인에 실패한다(Sandbox 시험 2026-11-27). 그럴 때만 certifi 인증서 묶음으로 다시 연다.
    import ssl
    try:
        return urllib.request.urlopen(req, timeout=60)
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    return urllib.request.urlopen(req, timeout=60, context=ctx)


def download_model(key, progress):
    m = MODELS[key]
    dest = model_path(key)
    if os.path.exists(dest):
        return dest
    tmp = None
    req = urllib.request.Request(m["url"], headers={"User-Agent": "ClipNukki"})
    size = model_size(key)
    progress(tr("download", model=tr(key), size=size))
    try:
        try:
            with open_url(req) as r, tempfile.NamedTemporaryFile(
                dir=MODELS_DIR, prefix=m["file"] + ".", suffix=".part", delete=False
            ) as f:
                tmp = f.name
                done, last = 0, 0
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    f.write(chunk)
                    done += len(chunk)
                    now = time.monotonic()
                    if now - last > 1:
                        last = now
                        progress(tr("download_percent", model=tr(key), size=size,
                                    percent=min(done * 100 // m["bytes"], 100)))
        except OSError as e:
            log(f"download failed: {e!r}")
            raise RuntimeError(tr("download_failed")) from e
        if md5_of(tmp) != m["md5"]:
            raise RuntimeError(tr("bad_model"))
        if not os.path.isfile(dest):
            os.replace(tmp, dest)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    log(f"downloaded {m['file']}")
    return dest


def get_session(progress):
    global _session, _session_key
    key = config["model"]
    with _session_lock:
        if _session is None or _session_key != key:
            _session = None
            path = download_model(key, progress)
            progress(tr("loading"))
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.enable_cpu_mem_arena = False
            opts.enable_mem_pattern = False
            t = time.time()
            _session = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
            _session_key = key
            log(f"model {key} ready in {time.time() - t:.1f}s")
        return _session


def unload_session():
    global _session, _session_key
    with _session_lock:
        if _session is None or _busy.locked():
            return
        _session = None
        _session_key = None
    import gc
    gc.collect()
    log("model unloaded (idle)")


def schedule_unload():
    global _unload_timer
    if _unload_timer is not None:
        _unload_timer.cancel()
    _unload_timer = threading.Timer(IDLE_UNLOAD, unload_session)
    _unload_timer.daemon = True
    _unload_timer.start()


def predict_mask(sess, img):
    import numpy as np
    if img.mode == "RGBA":
        arr = np.asarray(img)
        opaque = arr[..., 3] > 128
        mean = arr[opaque][:, :3].mean(0) if opaque.any() else (128, 128, 128)
        flat = Image.new("RGB", img.size, tuple(int(255 - c) for c in mean))
        flat.paste(img, mask=img.split()[3])
    else:
        flat = img.convert("RGB")
    im = flat.resize((1024, 1024), Image.Resampling.LANCZOS)
    a = np.asarray(im, dtype=np.float64)
    a = a / max(a.max(), 1e-6)
    a = (a - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    x = a.transpose(2, 0, 1)[None].astype(np.float32)
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0][:, 0]
    pred = 1 / (1 + np.exp(-out))
    pred = (pred - pred.min()) / max(pred.max() - pred.min(), 1e-6)
    mask = Image.fromarray((np.squeeze(pred) * 255).astype("uint8"), mode="L")
    return mask.resize(img.size, Image.Resampling.LANCZOS)


def remove_bg(img, progress):
    img = ImageOps.exif_transpose(img)
    if "A" in img.getbands() or "transparency" in img.info:
        img = img.convert("RGBA")
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if img.mode == "RGBA" and already_transparent(img):
        return img, True
    sess = get_session(progress)
    progress(tr("working"))
    mask = predict_mask(sess, img)
    if img.mode == "RGBA":
        mask = ImageChops.multiply(img.getchannel("A"), mask)
    img.putalpha(mask)
    return img, False


def already_transparent(img):
    """Only near-zero alpha (0–9) counts as background for the 5% rule."""
    hist = img.getchannel("A").histogram()
    return sum(hist[:10]) * 20 > img.width * img.height


@contextmanager
def open_clipboard(hwnd=0):
    for attempt in range(10):
        try:
            wcb.OpenClipboard(hwnd)
        except pywintypes.error:
            if attempt == 9:
                raise RuntimeError(tr("clipboard_error")) from None
            time.sleep(0.1)
        else:
            break
    try:
        yield
    finally:
        wcb.CloseClipboard()


def clipboard_stamp():
    return wcb.GetClipboardSequenceNumber(), wcb.GetClipboardOwner()


def read_clipboard_image():
    with open_clipboard():
        for fmt, decoder in ((PNG_FORMAT, Image.open),
                             (win32con.CF_DIBV5, BmpImagePlugin.DibImageFile),
                             (win32con.CF_DIB, BmpImagePlugin.DibImageFile)):
            if not wcb.IsClipboardFormatAvailable(fmt):
                continue
            try:
                data = wcb.GetClipboardData(fmt)
                img = decoder(io.BytesIO(data))
                # Rendering may update the sequence number, so read it after GetClipboardData.
                return img, clipboard_stamp()
            except (OSError, ValueError, pywintypes.error):
                continue
        paths = wcb.GetClipboardData(win32con.CF_HDROP) if wcb.IsClipboardFormatAvailable(win32con.CF_HDROP) else ()
        stamp = clipboard_stamp()
    for path in paths:
        try:
            return Image.open(path), stamp
        except (OSError, ValueError):
            continue
    return None, stamp


def dibv5_bytes(img):
    w, h = img.size
    px = img.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    header = struct.pack(
        "<IiiHHIIiiII" "IIII" "I" "36s" "III" "IIII",
        124, w, h, 1, 32, 3, len(px), 2835, 2835, 0, 0,
        0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000,
        0x73524742,
        b"\0" * 36,
        0, 0, 0,
        4, 0, 0, 0,
    )
    return header + px


def dib_bytes_on_white(img):
    bg = Image.new("RGB", img.size, (255, 255, 255))
    bg.paste(img, mask=img.split()[3])
    w, h = bg.size
    stride = (w * 3 + 3) & ~3
    raw = bg.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGR", stride, 1)
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(raw), 2835, 2835, 0, 0)
    return header + raw


def write_clipboard_image(img, stamp, hwnd):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    png = buf.getvalue()
    v5 = dibv5_bytes(img)
    dib = dib_bytes_on_white(img)
    with open_clipboard(hwnd):
        # The check and EmptyClipboard share one lock, including after any retry.
        if not stamp[0] or clipboard_stamp() != stamp:
            return False
        wcb.EmptyClipboard()
        wcb.SetClipboardData(PNG_FORMAT, png)
        wcb.SetClipboardData(win32con.CF_DIBV5, v5)
        wcb.SetClipboardData(win32con.CF_DIB, dib)
    return True


def process_clipboard(hwnd, progress=lambda s: None):
    img, stamp = read_clipboard_image()
    if img is None:
        return False, tr("no_image")
    t = time.monotonic()
    with img:
        out, skipped = remove_bg(img, progress)
    if not write_clipboard_image(out, stamp, hwnd):
        return False, tr("clipboard_changed")
    if skipped:
        return True, tr("skipped")
    return True, tr("done", seconds=time.monotonic() - t)


def make_icon(path):
    s = 64
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in range(0, s, 16):
        for x in range(0, s, 16):
            fill = (200, 200, 200, 255) if (x + y) // 16 % 2 == 0 else (255, 255, 255, 255)
            d.rectangle([x, y, x + 15, y + 15], fill=fill)
    d.ellipse([12, 12, 52, 52], fill=(255, 210, 63, 255), outline=(30, 30, 30, 255), width=4)
    im.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])


class Tray:
    def __init__(self):
        icon = ICON
        if not os.path.exists(icon):
            icon = os.path.join(DATA, "clipnukki.ico")
            if not os.path.exists(icon):
                make_icon(icon)
        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "ClipNukkiTray"
        wc.lpfnWndProc = {
            WM_TRAY: self.on_tray,
            win32con.WM_COMMAND: self.on_command,
            win32con.WM_DESTROY: self.on_destroy,
        }
        win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow(wc.lpszClassName, APP, 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
        self.hicon = win32gui.LoadImage(wc.hInstance, icon, win32con.IMAGE_ICON, 0, 0,
                                        win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE)
        self.set_tip(tr("tip"), add=True)
        key = config["model"]
        if not os.path.exists(model_path(key)):
            self.set_tip(tr("tip"), balloon=tr("welcome", model=tr(key), size=model_size(key)))

    def set_tip(self, tip, add=False, balloon=None, error=False):
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        data = [self.hwnd, 0, flags, WM_TRAY, self.hicon, tip[:127]]
        if balloon:
            data[2] |= win32gui.NIF_INFO
            data += [balloon, 5000, tr("title"),
                     win32gui.NIIF_ERROR if error else win32gui.NIIF_INFO]
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD if add else win32gui.NIM_MODIFY, tuple(data))

    def run_job(self):
        if not _busy.acquire(blocking=False):
            return
        try:
            ok, msg = process_clipboard(self.hwnd, lambda s: self.set_tip(tr("title") + ": " + s))
            log(msg)
            self.set_tip(tr("tip"), balloon=msg, error=not ok)
        except MemoryError:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=tr("memory"), error=True)
        except Exception as e:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=tr("error", error=e), error=True)
        finally:
            _busy.release()
            schedule_unload()

    def set_model(self, key):
        if config["model"] == key:
            return
        config["model"] = key
        save_config(config)
        note = "" if os.path.exists(model_path(key)) else tr("next_download", size=model_size(key))
        self.set_tip(tr("tip"), balloon=tr("quality", model=tr(key)) + note)

    def set_language(self, language):
        if config["language"] != language:
            config["language"] = language
            save_config(config)
            self.set_tip(tr("tip"))

    def on_tray(self, hwnd, msg, wparam, lparam):
        if lparam == win32con.WM_LBUTTONDBLCLK:
            threading.Thread(target=self.run_job, daemon=True).start()
        elif lparam == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_RUN, tr("run"))
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, None)
            for key, mid in (("lite", ID_LITE), ("general", ID_GENERAL)):
                label = tr(key)
                if not os.path.exists(model_path(key)):
                    label = tr("download_label", model=label, size=model_size(key))
                flag = win32con.MF_STRING | (win32con.MF_CHECKED if config["model"] == key else 0)
                win32gui.AppendMenu(menu, flag, mid, label)
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, None)
            languages = win32gui.CreatePopupMenu()
            for mid, language in LANGUAGE_IDS.items():
                label = {"auto": tr("auto"), "en": "English", "ko": "한국어"}[language]
                flag = win32con.MF_STRING | (win32con.MF_CHECKED if config["language"] == language else 0)
                win32gui.AppendMenu(languages, flag, mid, label)
            win32gui.AppendMenu(menu, win32con.MF_POPUP, languages, tr("language"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_FOLDER, tr("folder"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_QUIT, tr("quit"))
            try:
                pos = win32gui.GetCursorPos()
                win32gui.SetForegroundWindow(self.hwnd)
                win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN, pos[0], pos[1], 0, self.hwnd, None)
                win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
            finally:
                win32gui.DestroyMenu(menu)
        return True

    def on_command(self, hwnd, msg, wparam, lparam):
        cmd = win32api.LOWORD(wparam)
        if cmd == ID_RUN:
            threading.Thread(target=self.run_job, daemon=True).start()
        elif cmd == ID_LITE:
            self.set_model("lite")
        elif cmd == ID_GENERAL:
            self.set_model("general")
        elif cmd in LANGUAGE_IDS:
            self.set_language(LANGUAGE_IDS[cmd])
        elif cmd == ID_FOLDER:
            os.startfile(os.path.dirname(model_path(config["model"])))
        elif cmd == ID_QUIT:
            win32gui.DestroyWindow(self.hwnd)
        return 0

    def on_destroy(self, hwnd, msg, wparam, lparam):
        win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 0))
        win32gui.PostQuitMessage(0)
        return 0


def main():
    name = "ClipNukkiSingleInstance" if PERSONAL_DIR else "ClipNukki.Tray.SingleInstance"
    mutex = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return
    Tray()
    log("tray started")
    win32gui.PumpMessages()
    del mutex


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--once":
        hwnd = win32gui.CreateWindow("STATIC", APP, 0, 0, 0, 0, 0, 0, 0, 0, None)
        try:
            ok, msg = process_clipboard(hwnd, print)
        except Exception as e:
            log(traceback.format_exc())
            ok, msg = False, tr("error", error=e)
        finally:
            win32gui.DestroyWindow(hwnd)
        log(msg)
        print(msg)
        sys.exit(0 if ok else 1)
    else:
        main()
