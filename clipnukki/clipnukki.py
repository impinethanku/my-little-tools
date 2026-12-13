"""ClipNukki: 트레이 아이콘을 더블클릭하면 클립보드 이미지의 배경을 지우고 다시 클립보드에 넣는다.

- 모델: BiRefNet (MIT). 처음 쓸 때 %LOCALAPPDATA%\\ClipNukki\\models (설정에서 바꿀 수 있음)에 내려받는다.
  기본은 Lite(화면 이름 "기본")이며 메뉴나 설정 창에서 General("고품질")을 고를 수 있다.
- 전처리·후처리는 rembg의 BiRefNet 세션과 같다(1024x1024, ImageNet 정규화, sigmoid).
- 클립보드에는 PNG(투명), DIBV5(투명), DIB(흰 배경)를 같이 넣는다. 앱마다 읽는 형식이 달라서다.
"""
import ctypes
import hashlib
import io
import shutil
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
import winreg
from contextlib import contextmanager
from ctypes import windll, wintypes

import pywintypes
import win32api
import win32clipboard as wcb
import win32con
import win32event
import win32gui
import winerror
from win32com.shell import shell, shellcon
import pythoncom
from PIL import BmpImagePlugin, Image, ImageChops, ImageDraw, ImageOps

APP = "ClipNukki"
DATA = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP)
DEFAULT_MODELS_DIR = os.path.join(DATA, "models")
PERSONAL_DIR = globals().get("PERSONAL_DIR")
LOG = os.path.join(PERSONAL_DIR or DATA, "clipnukki.log")
CONFIG = os.path.join(PERSONAL_DIR or DATA, "config.json")
VERIFIED = os.path.join(PERSONAL_DIR or DATA, "models_verified.json")
DISK_MARGIN = 64 * 1024 * 1024
BUNDLE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(BUNDLE, "clipnukki.ico")

MODELS = {
    "lite": {
        "file": "birefnet-general-lite.onnx",
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx",
        "md5": "4fab47adc4ff364be1713e97b7e66334",
        "bytes": 224_005_088,
        "mem_gb": 6,  # 2026-12-06 실측 최대 작업 집합 5.9GB(1920x1080, CPU)
    },
    "general": {
        "file": "birefnet-general.onnx",
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx",
        "md5": "7a35a0141cbbc80de11d9c9a28f52697",
        "bytes": 972_666_916,
        "mem_gb": 7,  # 같은 조건 6.7GB
    },
}

WM_TRAY = win32con.WM_USER + 20
NIN_BALLOONUSERCLICK = win32con.WM_USER + 5
ID_RUN, ID_QUIT, ID_LITE, ID_GENERAL, ID_FOLDER = 1001, 1002, 1003, 1004, 1005
ID_SETTINGS = 1009
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
PERSONAL_LNK = "클립보드 누끼.lnk"
LANGUAGE_IDS = {1006: "auto", 1007: "en", 1008: "ko"}
IDLE_UNLOAD = 5 * 60
PNG_FORMAT = wcb.RegisterClipboardFormat("PNG")

EN = {
    "title": "ClipNukki",
    "tip": "ClipNukki: double-click to remove the background",
    "welcome": "Copy an image, then double-click this icon.\n{model} downloads {size} on first use.",
    "run": "Remove background",
    "lite": "Standard (faster)",
    "general": "High quality (slower)",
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
    "memory": "Out of memory. Close other apps or switch to Standard.",
    "error": "Failed: {error}",
    "settings": "Settings...",
    "set_title": "ClipNukki settings",
    "set_quality": "Model",
    "name_lite": "Standard",
    "name_general": "High quality",
    "h_speed": "Speed",
    "h_quality": "Result",
    "h_download": "Download",
    "h_memory": "Memory",
    "h_status": "Status",
    "speed_lite": "Faster",
    "speed_general": "Slower",
    "q_lite": "Good",
    "q_general": "Best",
    "mem": "About {gb} GB",
    "hint": "Standard is enough to start. If fine edges such as hair look rough, switch to High quality.",
    "low_mem": "This PC has {have} GB of memory, so {model} may be very slow or fail. Close other apps first.",
    "how": "How to use",
    "how1": "1. Copy an image (Ctrl+C).",
    "how2": "2. Double-click the ClipNukki icon in the taskbar tray.",
    "how3": "3. When the \"done\" notice appears, paste (Ctrl+V).",
    "how_tip": "Can't see the icon? Look under ^ at the right end of the taskbar.",
    "s_ready": "Ready. Background removal uses the {model} model.",
    "s_missing": "The {model} model isn't downloaded yet. Download it now, or it downloads the first time you use ClipNukki.",
    "s_busy": "Downloading the {model} model: {percent}% of {size}",
    "s_fail_net": "Could not download the {model} model. Check your Internet connection and try again.",
    "s_fail_bad": "The downloaded {model} model was damaged and was deleted. Try again.",
    "s_fail_other": "Could not download the {model} model: {error}",
    "b_get": "Download now ({size})",
    "b_retry": "Try again",
    "b_busy": "Downloading...",
    "adv_show": "Show advanced settings",
    "adv_hide": "Hide advanced settings",
    "st_have": "Downloaded",
    "st_missing": "Not yet",
    "st_busy": "{percent}%",
    "st_failed": "Failed",
    "st_damaged": "Damaged",
    "s_damaged": "The {model} model file is damaged. Download it again.",
    "s_fail_disk": "Not enough disk space for the {model} model ({size}). Free up space or choose another model folder under advanced settings.",
    "checking": "Checking the model file",
    "disk_full": "Not enough disk space to download the model ({need} needed).",
    "move_disk": "Not enough space in the new folder ({need} needed).",
    "clip_partial": "Background removed, but only some clipboard formats could be written. Some apps may paste it without transparency.",
    "clip_restored": "Could not put the result on the clipboard, so the image you copied was put back. Try again.",
    "clip_partial_restore": "Could not put the result on the clipboard, and only part of the image you copied could be put back. If pasting doesn't work, copy the image again.",
    "clip_other_formats": " Other content copied with it, such as text, was not put back.",
    "clip_lost": "Could not put the result on the clipboard, and the original image could not be restored. Copy the image again.",
    "save_fail": "Could not save the setting, so the previous value is kept.\n{error}",
    "save_fail_short": "Could not save the setting: {error}",
    "err_access": "no permission, or another program is using the file",
    "err_disk": "not enough disk space",
    "set_location": "Model folder",
    "set_change": "Change...",
    "set_open": "Open",
    "set_pick": "Choose a folder for the models",
    "set_bad_folder": "Could not write to that folder. Choose another one.",
    "set_move_note": "Models you already downloaded are moved from\n{old}\nto the new folder, so nothing is downloaded again. Moving can take a minute.\n\nChange the folder?",
    "set_moving": "Moving models...",
    "set_move_fail": "Could not move the models: {error}\nThe folder was not changed.",
    "n_model": "Saved. Applies from the next background removal.",
    "n_language": "Saved. Applied now.",
    "n_folder": "Saved. The new folder is used from now on.",
    "n_auto": "Saved. Applies from the next Windows start.",
    "set_reset_note": "Move your models back to the default folder?\n{old}\nNothing is downloaded again.",
    "set_busy_folder": "Wait for the download to finish before changing the folder.",
    "set_default": "Default",
    "set_autostart": "Start ClipNukki when Windows starts",
    "set_autostart_fail": "Could not change the startup setting: {error}",
    "set_language": "Language",
    "set_close": "Close",
    "set_busy_dl": "A download is already running.",
    "set_dl_done": "{model} model downloaded.",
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
    "settings": "설정...",
    "set_title": "클립보드 누끼 설정",
    "set_quality": "모델",
    "name_lite": "기본",
    "name_general": "고품질",
    "h_speed": "속도",
    "h_quality": "결과 품질",
    "h_download": "내려받기",
    "h_memory": "필요 메모리",
    "h_status": "상태",
    "speed_lite": "빠름",
    "speed_general": "느림",
    "q_lite": "보통",
    "q_general": "가장 좋음",
    "mem": "약 {gb}GB",
    "hint": "처음에는 기본으로 충분합니다. 머리카락처럼 가는 경계가 아쉬우면 고품질로 바꿔 보세요.",
    "low_mem": "이 PC의 메모리는 {have}GB라 {model} 모델이 매우 느리거나 실패할 수 있습니다. 다른 프로그램을 닫고 쓰세요.",
    "how": "쓰는 법",
    "how1": "1. 이미지를 복사합니다 (Ctrl+C).",
    "how2": "2. 작업 표시줄 오른쪽의 클립보드 누끼 아이콘을 더블클릭합니다.",
    "how3": "3. \"누끼 완료\" 알림이 뜨면 붙여 넣습니다 (Ctrl+V).",
    "how_tip": "아이콘이 안 보이면 작업 표시줄 오른쪽의 ^ 안을 확인하세요.",
    "s_ready": "준비됐습니다. {model} 모델로 바로 누끼를 딸 수 있습니다.",
    "s_missing": "{model} 모델을 아직 받지 않았습니다. 지금 받거나, 첫 누끼 때 자동으로 받습니다.",
    "s_busy": "{model} 모델을 받는 중입니다. {percent}% ({size})",
    "s_fail_net": "{model} 모델을 받지 못했습니다. 인터넷 연결을 확인하고 다시 받아 주세요.",
    "s_fail_bad": "받은 {model} 모델 파일이 손상돼 지웠습니다. 다시 받아 주세요.",
    "s_fail_other": "{model} 모델을 받지 못했습니다: {error}",
    "b_get": "지금 받기 ({size})",
    "b_retry": "다시 받기",
    "b_busy": "받는 중...",
    "adv_show": "고급 설정 보기",
    "adv_hide": "고급 설정 숨기기",
    "st_have": "받음",
    "st_missing": "안 받음",
    "st_busy": "{percent}%",
    "st_failed": "받지 못함",
    "st_damaged": "손상됨",
    "s_damaged": "{model} 모델 파일이 손상됐습니다. 다시 받아 주세요.",
    "s_fail_disk": "디스크 공간이 부족해 {model} 모델({size})을 받지 못했습니다. 공간을 비우거나 고급 설정에서 다른 저장 위치를 고르세요.",
    "checking": "모델 파일 확인 중",
    "disk_full": "디스크 공간이 부족해 모델을 받지 못했습니다({need} 필요).",
    "move_disk": "새 폴더에 공간이 부족합니다({need} 필요).",
    "clip_partial": "누끼는 땄지만 클립보드에 일부 형식만 넣었습니다. 붙여 넣는 프로그램에 따라 투명 배경이 안 될 수 있습니다.",
    "clip_restored": "결과를 클립보드에 넣지 못해, 복사했던 이미지를 다시 넣어 두었습니다. 다시 시도해 주세요.",
    "clip_partial_restore": "결과를 클립보드에 넣지 못했고, 복사했던 이미지도 일부 형식만 다시 넣었습니다. 붙여 넣기가 안 되면 이미지를 다시 복사해 주세요.",
    "clip_other_formats": " 이미지와 같이 복사돼 있던 글자 같은 다른 형식은 되돌리지 못했습니다.",
    "clip_lost": "결과를 클립보드에 넣지 못했고 원래 이미지도 되돌리지 못했습니다. 이미지를 다시 복사해 주세요.",
    "save_fail": "설정을 저장하지 못해 이전 값을 그대로 씁니다.\n{error}",
    "save_fail_short": "설정을 저장하지 못했습니다: {error}",
    "err_access": "권한이 없거나 다른 프로그램이 파일을 쓰는 중",
    "err_disk": "디스크 공간 부족",
    "set_location": "모델 저장 위치",
    "set_change": "변경...",
    "set_open": "열기",
    "set_pick": "모델을 저장할 폴더를 고르세요",
    "set_bad_folder": "이 폴더에는 저장할 수 없습니다. 다른 폴더를 골라 주세요.",
    "set_move_note": "이미 받은 모델을 아래 폴더에서 새 폴더로 옮깁니다. 다시 내려받지 않습니다. 옮기는 데 1분쯤 걸릴 수 있습니다.\n{old}\n\n폴더를 바꿀까요?",
    "set_moving": "모델을 옮기는 중...",
    "set_move_fail": "모델을 옮기지 못했습니다: {error}\n폴더는 바뀌지 않았습니다.",
    "n_model": "저장했습니다. 다음 누끼부터 적용됩니다.",
    "n_language": "저장했습니다. 바로 적용됐습니다.",
    "n_folder": "저장했습니다. 지금부터 새 폴더를 씁니다.",
    "n_auto": "저장했습니다. 다음 Windows 시작부터 적용됩니다.",
    "set_reset_note": "모델을 기본 폴더로 다시 옮길까요?\n{old}\n다시 내려받지 않습니다.",
    "set_busy_folder": "내려받기가 끝난 뒤에 폴더를 바꿀 수 있습니다.",
    "set_default": "기본값",
    "set_autostart": "Windows를 켤 때 같이 시작",
    "set_autostart_fail": "시작 설정을 바꾸지 못했습니다: {error}",
    "set_language": "언어",
    "set_close": "닫기",
    "set_busy_dl": "이미 내려받는 중입니다.",
    "set_dl_done": "{model} 모델을 내려받았습니다.",
}

os.makedirs(PERSONAL_DIR or DATA, exist_ok=True)
_session = None
_session_key = None
_session_lock = threading.Lock()
_busy = threading.Lock()
_unload_timer = None
_download_lock = threading.Lock()
_downloading = {}
_download_error = {}  # key -> (kind, detail), 마지막 내려받기가 실패했을 때만
_moving = threading.Event()
_config_lock = threading.Lock()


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
    if not isinstance(cfg.get("model_dir"), str) or not cfg["model_dir"].strip():
        cfg.pop("model_dir", None)
    return cfg


def save_config(cfg):
    tmp = CONFIG + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        os.replace(tmp, CONFIG)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def update_config(**changes):
    """디스크에 먼저 저장하고, 저장된 뒤에만 실행 중인 설정을 바꾼다(실패하면 OSError, 화면과 파일 모두 이전 값)."""
    with _config_lock:  # 폴더를 옮기는 스레드와 설정 창이 동시에 저장해도 서로의 값을 지우지 않게
        new = dict(config)
        for k, v in changes.items():
            if v is None:
                new.pop(k, None)
            else:
                new[k] = v
        save_config(new)
        config.update(new)  # 다른 스레드가 읽는 중이라 비우지 않고 바뀐 값만 덮는다
        for k in config.keys() - new.keys():
            del config[k]


config = load_config()


def tr(key, **values):
    language = config["language"]
    if language == "auto":
        language = "ko" if (windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x12 else "en"
    return (KO if language == "ko" else EN)[key].format(**values)


def models_dir():
    return config.get("model_dir") or DEFAULT_MODELS_DIR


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
            if os.path.isfile(cached) and quick_check(key, cached) in ("ok", "unknown"):
                return cached
    return os.path.join(models_dir(), model["file"])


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


class DownloadError(RuntimeError):
    def __init__(self, message, kind):
        super().__init__(message)
        self.kind = kind


# 모델 검사 기록. 해시(md5)는 처음 한 번만 계산하고, 그때의 크기와 수정 시각을 적어 둔다.
# 다음부터는 크기와 수정 시각이 같으면 해시를 다시 계산하지 않는다(파일이 바뀌면 다시 검사).
_verified = None
_verified_lock = threading.Lock()


def _verified_db():
    global _verified
    if _verified is None:
        try:
            with open(VERIFIED, encoding="utf-8") as f:
                _verified = json.load(f)
            if not isinstance(_verified, dict):
                _verified = {}
        except (OSError, ValueError):
            _verified = {}
    return _verified


def _stat_key(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


def _save_verified():
    tmp = VERIFIED + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_verified, f)
        os.replace(tmp, VERIFIED)
    except OSError as e:
        log(f"could not save model check record: {e!r}")  # 기록을 못 남기면 다음에 한 번 더 검사할 뿐이다


def record_model(path, ok):
    with _verified_lock:
        try:
            _verified_db()[os.path.normcase(path)] = {"stat": _stat_key(path), "ok": ok}
        except OSError:
            return
        _save_verified()


def forget_model(path):
    with _verified_lock:
        if _verified_db().pop(os.path.normcase(path), None) is not None:
            _save_verified()


def quick_check(key, path):
    """'ok' 검사한 정상 파일, 'unknown' 크기는 맞지만 아직 해시를 안 본 파일, 'bad' 손상, 'missing' 없음. 해시는 계산하지 않는다."""
    try:
        stat = _stat_key(path)
    except OSError:
        return "missing"
    if stat[0] != MODELS[key]["bytes"]:
        return "bad"
    with _verified_lock:
        rec = _verified_db().get(os.path.normcase(path))
    if rec and rec.get("stat") == stat:
        return "ok" if rec.get("ok") else "bad"
    return "unknown"


def verify_model(key, path):
    """해시로 확인하고 결과를 기록한다(느림: 내려받기 직전, 처음 쓸 때, 옮길 때만)."""
    try:
        ok = md5_of(path) == MODELS[key]["md5"]
    except OSError:
        return False
    record_model(path, ok)
    if not ok:
        log(f"model damaged: {path}")
    return ok


def check_model(key, path):
    st = quick_check(key, path)
    if st == "unknown":
        st = "ok" if verify_model(key, path) else "bad"
    return st


def own_model_path(key):
    return os.path.join(models_dir(), MODELS[key]["file"])


def remove_model(path):
    """이 앱의 모델 폴더에 있는 손상 파일만 지운다(개인판 rembg 캐시 등 다른 곳의 파일은 건드리지 않음)."""
    forget_model(path)
    if os.path.normcase(os.path.dirname(path)) == os.path.normcase(models_dir()):
        try:
            os.remove(path)
            log(f"removed damaged model {path}")
        except OSError as e:
            log(f"could not remove damaged model: {e!r}")


def short_error(e):
    """화면에 보일 짧은 이유. 자세한 내용은 로그에 남긴다."""
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32, 33):
        return tr("err_access")
    if disk_error(e):
        return tr("err_disk")
    if isinstance(e, OSError) and e.strerror:
        return e.strerror
    return str(e)


def disk_error(e):
    return getattr(e, "errno", None) == 28 or getattr(e, "winerror", None) in (39, 112)


def download_model(key, progress):
    m = MODELS[key]
    with _download_lock:
        dest = model_path(key)
        st = quick_check(key, dest)
        if st == "unknown":
            progress(tr("checking"))
            st = check_model(key, dest)
        if st == "ok":
            _download_error.pop(key, None)
            return dest
        if st == "bad":
            remove_model(dest)
            dest = own_model_path(key)
            if check_model(key, dest) == "ok":
                _download_error.pop(key, None)
                return dest
            if os.path.exists(dest):
                remove_model(dest)
        _download_error.pop(key, None)
        _downloading[key] = 0
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            free = shutil.disk_usage(os.path.dirname(dest)).free
            if free < m["bytes"] + DISK_MARGIN:
                raise DownloadError(tr("disk_full", need=model_size(key)), "disk")
            return _download(key, m, dest, progress)
        except DownloadError as e:
            _download_error[key] = (e.kind, "")
            raise
        except Exception as e:
            _download_error[key] = ("other", str(e))
            raise
        finally:
            _downloading.pop(key, None)


def _download(key, m, dest, progress):
    tmp = None
    req = urllib.request.Request(m["url"], headers={"User-Agent": "ClipNukki"})
    size = model_size(key)
    progress(tr("download", model=tr(key), size=size))
    try:
        try:
            with open_url(req) as r, tempfile.NamedTemporaryFile(
                dir=os.path.dirname(dest), prefix=m["file"] + ".", suffix=".part", delete=False
            ) as f:
                tmp = f.name
                done, last = 0, 0
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    f.write(chunk)
                    done += len(chunk)
                    _downloading[key] = min(done * 100 // m["bytes"], 100)
                    now = time.monotonic()
                    if now - last > 1:
                        last = now
                        progress(tr("download_percent", model=tr(key), size=size, percent=_downloading[key]))
        except OSError as e:
            log(f"download failed: {e!r}")
            if disk_error(e):
                raise DownloadError(tr("disk_full", need=size), "disk") from e
            raise DownloadError(tr("download_failed"), "net") from e
        if done != m["bytes"]:  # 연결이 끊겨 덜 받은 경우. 손상이 아니라 네트워크 문제로 안내한다
            log(f"download incomplete: {done} of {m['bytes']} bytes")
            raise DownloadError(tr("download_failed"), "net")
        if md5_of(tmp) != m["md5"]:
            raise DownloadError(tr("bad_model"), "bad")
        os.replace(tmp, dest)
        record_model(dest, True)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    log(f"downloaded {m['file']}")
    return dest


class MoveError(RuntimeError):
    pass


def move_models(old, new):
    """모델 폴더 바꾸기 1단계: 정상인 모델만 새 폴더에 복사한다. 옛 파일은 아직 지우지 않는다.

    하나라도 실패하면 이번에 복사한 파일을 지우고 MoveError를 낸다(옛 폴더와 설정은 그대로라 다시 받을 필요가 없다).
    새 폴더에 이미 정상 파일이 있으면 복사하지 않고 그대로 쓴다(지난번에 중간까지 옮긴 경우 이어서 끝냄).
    돌려주는 plan으로 설정 저장 뒤 finish_move(옛 파일 정리) 또는 undo_move(되돌리기)를 부른다.
    """
    os.makedirs(new, exist_ok=True)
    plan = []
    if same_place(old, new):
        # 정션, 심볼릭 링크, 짧은 이름, 상대 경로처럼 글자는 달라도 같은 폴더면 옮길 것이 없다(옛 파일을 지우면 모델이 사라진다)
        log(f"same folder, nothing to move: {old} = {new}")
        return plan
    for key, m in MODELS.items():
        src, dst = os.path.join(old, m["file"]), os.path.join(new, m["file"])
        if not os.path.isfile(src) or same_place(src, dst):
            continue
        if check_model(key, src) != "ok":
            log(f"not moving damaged model {src}")
            continue
        if os.path.exists(dst):
            if check_model(key, dst) == "ok":
                plan.append((key, src, dst, False, None))
                continue
            if os.path.isdir(dst):
                raise MoveError(f"{dst} is a folder")
            # 이름만 같은 다른 파일일 수 있어 지우지 않는다. 복사가 끝나면 옆 이름으로 비켜 두고, 되돌릴 때 제자리에 놓는다
            plan.append((key, src, dst, True, f"{dst}.{time.time_ns()}.old"))
            continue
        plan.append((key, src, dst, True, None))
    need = sum(MODELS[k]["bytes"] for k, _, _, copy, _ in plan if copy)
    if need and shutil.disk_usage(new).free < need + DISK_MARGIN:
        raise MoveError(tr("move_disk", need=f"{need / 2 ** 20:.0f} MiB"))
    started = []
    try:
        for step in plan:
            key, src, dst, copy, kept = step
            if not copy:
                continue
            tmp = dst + ".part"
            try:
                shutil.copyfile(src, tmp)
                if md5_of(tmp) != MODELS[key]["md5"]:  # 옛 파일을 지우기 전에 복사본이 온전한지 본다
                    raise OSError("copied file is damaged")
                if kept:
                    if os.path.isdir(dst):
                        raise OSError(f"{dst} is a folder")
                    forget_model(dst)
                    os.rename(dst, kept)
                try:
                    os.replace(tmp, dst)
                except OSError:
                    if kept:
                        try:
                            os.rename(kept, dst)  # 그 사이 다른 파일이 생겼으면 덮어쓰지 않고 실패한다
                        except OSError as e:
                            log(f"the other file stays as {kept}: {e!r}")
                    raise
                started.append(step)  # 놓기 전에 넣으면, 되돌릴 때 남이 만든 파일을 지울 수 있다
                if kept:
                    log(f"kept the other file as {kept}")
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            record_model(dst, True)
    except OSError as e:
        log(f"move failed, rolling back: {e!r}")
        undo_move(started)
        raise MoveError(tr("move_disk", need=model_size(key)) if disk_error(e) else short_error(e)) from e
    return plan


def undo_move(plan):
    for key, src, dst, copy, kept in plan:
        if not copy or (kept and not os.path.exists(kept)):  # 되돌려 놓을 파일이 없으면 그대로 둔다
            continue
        if kept or os.path.exists(dst):
            forget_model(dst)
            try:
                if kept:
                    os.replace(kept, dst)
                else:
                    os.remove(dst)
            except OSError as e:
                log(f"could not undo copy {dst}: {e!r}")


def same_place(a, b):
    """두 경로가 실제로 같은 파일이나 폴더인지(볼륨과 파일 ID로 비교). 한쪽이 없으면 글자로만 비교한다."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def finish_move(plan):
    for key, src, dst, copy, kept in plan:
        if not os.path.isfile(dst) or same_place(src, dst):
            log(f"kept {src}: new copy missing or same file")  # 새 위치에 따로 있는 정상 파일이 있을 때만 옛 파일을 지운다
            continue
        forget_model(src)
        try:
            os.remove(src)
            log(f"moved {MODELS[key]['file']} to {os.path.dirname(dst)}")
        except OSError as e:
            log(f"copied but could not delete old model {src}: {e!r}")


def model_status(key):
    """('have'|'busy'|'failed'|'damaged'|'missing', percent). 해시는 계산하지 않는다."""
    if key in _downloading:
        return "busy", _downloading[key]
    st = quick_check(key, model_path(key))
    if st in ("ok", "unknown"):
        return "have", 100
    if key in _download_error:
        return "failed", 0
    return ("damaged" if st == "bad" else "missing"), 0


def total_memory_gb():
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(st)
    if not windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return 0
    return round(st.ullTotalPhys / 2 ** 30)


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
            try:
                _session = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
            except Exception:
                # 검사 기록 뒤에 파일이 망가졌을 수 있다. 해시로 다시 보고 손상이면 지워서 다음에 새로 받게 한다.
                if not verify_model(key, path):
                    remove_model(path)
                    _download_error[key] = ("bad", "")
                    raise DownloadError(tr("bad_model"), "bad")
                raise
            _session_key = key
            log(f"model {key} ready in {time.time() - t:.1f}s")
        return _session


def unload_session(force=False):
    global _session, _session_key
    with _session_lock:
        if _session is None or (_busy.locked() and not force):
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
    try:
        owner = wcb.GetClipboardOwner()
    except pywintypes.error:
        owner = 0  # 소유자가 없는 클립보드(일부 앱, 창 스테이션이 다른 경우)
    return wcb.GetClipboardSequenceNumber(), owner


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
            return "changed"
        saved, missed = snapshot_clipboard()
        global last_restore_dropped_other
        last_restore_dropped_other = has_other_formats()
        wcb.EmptyClipboard()
        written = []
        for fmt, data in ((PNG_FORMAT, png), (win32con.CF_DIBV5, v5), (win32con.CF_DIB, dib)):
            try:
                wcb.SetClipboardData(fmt, data)
                written.append(fmt)
            except pywintypes.error as e:
                log(f"clipboard write failed for format {fmt}: {e!r}")
        if written:
            return "ok" if len(written) == 3 else "partial"
        # 결과를 하나도 못 넣었으면 원래 이미지를 되돌린다(이미지 형식과 탐색기 파일 목록).
        restored = 0
        for fmt, data in saved:
            try:
                wcb.SetClipboardData(fmt, data)
                restored += 1
            except pywintypes.error as e:
                log(f"clipboard restore failed for format {fmt}: {e!r}")
        # 보관하지 못한 형식(missed)도 되돌릴 대상에 넣어 판정한다. 하나라도 빠지면 '전부 되돌림'이 아니다.
        if saved and restored == len(saved) and not missed:
            return "restored"
        return "partial_restore" if restored else "lost"


# 되돌리는 형식: 이미지(PNG, DIBV5, DIB)와 탐색기 파일 목록. 클립보드의 나머지 형식(글자, HTML, 앱 전용 형식,
# 비트맵 핸들 같은 GDI 객체, 늦게 만들어지는 형식)은 바이트로 안전하게 복제할 수 없어서 보관하지 않는다.
IMAGE_FAMILY = {win32con.CF_BITMAP, win32con.CF_DIB, win32con.CF_DIBV5, win32con.CF_PALETTE, win32con.CF_HDROP}
last_restore_dropped_other = False


def has_other_formats():
    """이미지와 파일 목록 말고 다른 형식이 같이 있었는지(되돌리지 못한다고 정확히 알리려고). 클립보드가 열린 상태에서 부른다."""
    fmt = 0
    try:
        while True:
            fmt = wcb.EnumClipboardFormats(fmt)
            if not fmt:
                return False
            if fmt not in IMAGE_FAMILY and fmt != PNG_FORMAT:
                return True
    except pywintypes.error:
        return False


def dropfiles_bytes(paths):
    names = ("\0".join(paths) + "\0\0").encode("utf-16-le")
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + names


def snapshot_clipboard():
    """EmptyClipboard 전에 원래 이미지를 보관한다. 클립보드가 열린 상태에서 부른다.

    (보관한 형식 목록, 있었지만 읽지 못한 형식 수)를 돌려준다. 읽지 못한 형식이 있어도 작업은 계속한다:
    결과를 넣는 데 성공하면 원본은 어차피 바뀌고, 실패해서 되돌릴 때만 '일부만 되돌림'으로 정확히 알린다.
    """
    saved, missed = [], 0
    for fmt in (PNG_FORMAT, win32con.CF_DIBV5, win32con.CF_DIB):
        if wcb.IsClipboardFormatAvailable(fmt):
            try:
                saved.append((fmt, wcb.GetClipboardData(fmt)))
            except pywintypes.error as e:
                missed += 1
                log(f"could not keep clipboard format {fmt}: {e!r}")
    if wcb.IsClipboardFormatAvailable(win32con.CF_HDROP):
        try:
            saved.append((win32con.CF_HDROP, dropfiles_bytes(wcb.GetClipboardData(win32con.CF_HDROP))))
        except pywintypes.error as e:
            missed += 1
            log(f"could not keep clipboard file list: {e!r}")
    return saved, missed


def process_clipboard(hwnd, progress=lambda s: None):
    img, stamp = read_clipboard_image()
    if img is None:
        return False, tr("no_image")
    t = time.monotonic()
    with img:
        out, skipped = remove_bg(img, progress)
    result = write_clipboard_image(out, stamp, hwnd)
    if result == "changed":
        return False, tr("clipboard_changed")
    if result in ("restored", "partial_restore"):
        extra = tr("clip_other_formats") if last_restore_dropped_other else ""
        return False, tr("clip_" + result) + extra
    if result == "lost":
        return False, tr("clip_lost")
    if result == "partial":
        return True, tr("clip_partial")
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


def startup_dir():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def autostart_target():
    """실행 파일과 인자. EXE는 자기 자신, 개인판은 지금 쓰는 pythonw와 .pyw."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return exe, '"' + os.path.abspath(sys.argv[0]) + '"'


def autostart_enabled():
    if PERSONAL_DIR:
        return os.path.isfile(os.path.join(startup_dir(), PERSONAL_LNK))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
        return True
    except OSError:
        return False


def set_autostart(on):
    """공개판은 현재 사용자 Run 키, 개인판은 기존 시작프로그램 바로가기. 이미 있는 바로가기는 다시 쓰지 않는다."""
    exe, args = autostart_target()
    if PERSONAL_DIR:
        lnk = os.path.join(startup_dir(), PERSONAL_LNK)
        if on and not os.path.isfile(lnk):
            link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                              shell.IID_IShellLink)
            link.SetPath(exe)
            link.SetArguments(args)
            link.SetWorkingDirectory(str(PERSONAL_DIR))
            link.SetShowCmd(win32con.SW_SHOWMINNOACTIVE)
            link.QueryInterface(pythoncom.IID_IPersistFile).Save(lnk, 0)
        elif not on and os.path.isfile(lnk):
            os.remove(lnk)
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, f'"{exe}" {args}'.strip())
        else:
            try:
                winreg.DeleteValue(k, APP)
            except FileNotFoundError:
                pass


def dpi():
    return windll.user32.GetDpiForSystem()


def scale(v):
    return v * dpi() // 96


class SCROLLINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("fMask", wintypes.UINT), ("nMin", ctypes.c_int), ("nMax", ctypes.c_int),
                ("nPage", wintypes.UINT), ("nPos", ctypes.c_int), ("nTrackPos", ctypes.c_int)]


def work_area():
    """마우스가 있는 모니터(트레이 메뉴를 연 곳)의 작업 표시줄을 뺀 영역, 화면 픽셀."""
    try:
        monitor = win32api.MonitorFromPoint(win32gui.GetCursorPos(), win32con.MONITOR_DEFAULTTONEAREST)
        return win32api.GetMonitorInfo(monitor)["Work"]
    except (pywintypes.error, win32gui.error):
        return 0, 0, win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)


def to_front(hwnd):
    """창을 앞으로 가져온다. Windows가 거부하면 False(pywin32는 이때 예외를 낸다)."""
    try:
        win32gui.SetForegroundWindow(hwnd)
        return True
    except win32gui.error:
        return False


class SettingsWindow:
    """트레이 메뉴의 설정 창. 값은 Tray의 set_*와 config.json 하나로 저장한다.

    위에서부터 준비 상태(받기 진행), 쓰는 법, 모델 비교, 자주 쓰는 설정, 고급 설정(접힘), 저장 안내 순서다.
    줄(row)마다 보이는지 여부가 바뀌면 place()가 아래 줄을 당기고 창 높이를 맞춘다.
    """
    CLASS = "ClipNukkiSettings"
    ID_LITE, ID_GENERAL, ID_GET, ID_CHANGE, ID_OPEN, ID_DEFAULT, ID_AUTO, ID_LANG, ID_CLOSE = range(2001, 2010)
    ID_ADVANCED = 2010
    TIMER = 1
    WIDTH = 560
    current = None
    windows = {}
    panes = {}
    last_note = ""
    last_tone = "ok"
    expanded = False
    # 표 열: (x, 폭) 96 DPI 기준
    COLS = {"name": (28, 112), "speed": (148, 70), "quality": (222, 84), "download": (310, 78),
            "memory": (392, 80), "status": (476, 68)}

    @classmethod
    def show(cls, tray):
        if cls.current and win32gui.IsWindow(cls.current.hwnd):
            win32gui.ShowWindow(cls.current.hwnd, win32con.SW_RESTORE)
            to_front(cls.current.hwnd)
            return
        cls.current = cls(tray)

    def __init__(self, tray):
        self.tray = tray
        hinst = win32api.GetModuleHandle(None)
        try:
            windll.comctl32.InitCommonControls()
        except OSError:
            pass
        try:
            wc = win32gui.WNDCLASS()
            wc.hInstance = hinst
            wc.lpszClassName = self.CLASS
            wc.hbrBackground = win32con.COLOR_BTNFACE + 1
            wc.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
            wc.lpfnWndProc = {m: self.dispatch(name) for m, name in (
                (win32con.WM_COMMAND, "on_command"), (win32con.WM_TIMER, "on_timer"),
                (win32con.WM_DESTROY, "on_destroy"), (win32con.WM_NCDESTROY, "on_ncdestroy"),
                (win32con.WM_CLOSE, "on_close"), (win32con.WM_CTLCOLORSTATIC, "on_color"),
                (win32con.WM_VSCROLL, "on_vscroll"), (win32con.WM_MOUSEWHEEL, "on_wheel"),
                (win32con.WM_HSCROLL, "on_hscroll"), (0x020E, "on_hwheel"))}  # WM_MOUSEHWHEEL
            win32gui.RegisterClass(wc)
            # 스크롤되는 위쪽 영역. 안의 컨트롤 알림은 창으로 넘긴다.
            pc = win32gui.WNDCLASS()
            pc.hInstance = hinst
            pc.lpszClassName = self.CLASS + "Pane"
            pc.hbrBackground = win32con.COLOR_BTNFACE + 1
            pc.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
            pc.lpfnWndProc = {m: self.dispatch(name, pane=True) for m, name in (
                (win32con.WM_COMMAND, "on_command"), (win32con.WM_CTLCOLORSTATIC, "on_color"),
                (win32con.WM_MOUSEWHEEL, "on_wheel"), (0x020E, "on_hwheel"))}
            win32gui.RegisterClass(pc)
        except win32gui.error:
            pass
        self.style = win32con.WS_CAPTION | win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX | win32con.WS_VSCROLL | win32con.WS_HSCROLL
        self.hwnd = win32gui.CreateWindowEx(win32con.WS_EX_CONTROLPARENT, self.CLASS, tr("set_title"), self.style,
                                            0, 0, 100, 100, 0, 0, hinst, None)
        SettingsWindow.windows[self.hwnd] = self
        self.pane = win32gui.CreateWindowEx(win32con.WS_EX_CONTROLPARENT, self.CLASS + "Pane", "",
                                            win32con.WS_CHILD | win32con.WS_VISIBLE, 0, 0, 10, 10, self.hwnd, 0, hinst, None)
        SettingsWindow.panes[self.pane] = self
        self.scroll = self.hscroll = 0
        self.view_h = self.content_h = self.view_w = self.content_w = 0
        self.pinning = False
        metrics = win32gui.SystemParametersInfo(win32con.SPI_GETNONCLIENTMETRICS)
        face = metrics["lfMessageFont"]
        face.lfHeight = face.lfHeight * dpi() // windll.user32.GetDpiForSystem()
        self.font = win32gui.CreateFontIndirect(face)
        face.lfWeight = 700
        self.bold = win32gui.CreateFontIndirect(face)
        self.icons = []
        path = icon_file()
        for size, which in ((win32api.GetSystemMetrics(win32con.SM_CXSMICON), 0),
                            (win32api.GetSystemMetrics(win32con.SM_CXICON), 1), (scale(32), None)):
            try:
                icon = win32gui.LoadImage(0, path, win32con.IMAGE_ICON, size, size, win32con.LR_LOADFROMFILE)
            except win32gui.error:
                icon = 0
            self.icons.append(icon)
            if icon and which is not None:
                win32gui.SendMessage(self.hwnd, win32con.WM_SETICON, which, icon)
        self.colors = {}
        self.rows = []
        self.layout_key = None
        self.last_layout = (set(), False)
        self.build()
        self.refresh()
        rect = win32gui.GetWindowRect(self.hwnd)
        left, top, right, bottom = work_area()
        x = max(left, left + (right - left - (rect[2] - rect[0])) // 2)
        y = max(top, top + (bottom - top - (rect[3] - rect[1])) // 2)
        win32gui.SetWindowPos(self.hwnd, 0, x, y, 0, 0, win32con.SWP_NOSIZE | win32con.SWP_NOZORDER)
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOW)
        windll.user32.SetTimer(self.hwnd, self.TIMER, 500, None)
        to_front(self.hwnd)

    @staticmethod
    def dispatch(name, pane=False):
        """창 클래스는 한 번만 등록되므로 메시지를 그 창의 인스턴스로 보낸다."""
        def proc(hwnd, msg, wparam, lparam):
            window = (SettingsWindow.panes if pane else SettingsWindow.windows).get(hwnd)
            if window is None:
                return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)
            return getattr(window, name)(hwnd, msg, wparam, lparam)
        return proc

    # 배치 -------------------------------------------------------------
    def row(self, name, height):
        self.rows.append({"name": name, "height": height, "items": [], "pinned": self.pinning})

    def add(self, cls, text, cid, x, dy, w, h, style=0, font=None):
        parent = self.hwnd if self.rows[-1]["pinned"] else self.pane
        hwnd = win32gui.CreateWindowEx(
            0, cls, text, win32con.WS_CHILD | style, 0, 0, scale(w), scale(h), parent, cid, 0, None)
        win32gui.SendMessage(hwnd, win32con.WM_SETFONT, font or self.font, 1)
        self.rows[-1]["items"].append((hwnd, x, dy, w, h))
        return hwnd

    def label(self, text, x, dy, w, h=18, color=None, bold=False, style=0):
        hwnd = self.add("STATIC", text, 0, x, dy, w, h, style | 0x80, self.bold if bold else None)  # SS_NOPREFIX
        if color:
            self.colors[hwnd] = color
        return hwnd

    def separator(self):
        self.row("sep", 14)
        self.add("STATIC", "", 0, 16, 6, self.WIDTH - 32, 2, 0x10)  # SS_ETCHEDHORZ

    def build(self):
        tab, grp = win32con.WS_TABSTOP, win32con.WS_GROUP
        W = self.WIDTH
        self.row("status", 46)
        self.logo = self.add("STATIC", "", 0, 16, 0, 32, 32, 0x3 | 0x40)  # SS_ICON | SS_CENTERIMAGE
        if self.icons[2]:
            win32gui.SendMessage(self.logo, 0x0170, self.icons[2], 0)  # STM_SETICON
        self.status = self.label("", 60, 7, W - 76, 36, color="status")
        self.row("action", 40)
        self.get = self.add("BUTTON", "", self.ID_GET, 60, 0, 190, 28, win32con.BS_PUSHBUTTON | tab | grp)
        self.progress = self.add("msctls_progress32", "", 0, 262, 7, W - 278, 14)
        self.separator()
        self.row("how", 106)
        self.label(tr("how"), 16, 0, W - 32, bold=True)
        for i in (1, 2, 3):
            self.label(tr(f"how{i}"), 28, 2 + i * 20, W - 44)
        self.label(tr("how_tip"), 28, 84, W - 44, color="gray")
        self.separator()
        self.row("model", 100)
        self.label(tr("set_quality"), 16, 0, W - 32, bold=True)
        for col, head in (("speed", "h_speed"), ("quality", "h_quality"), ("download", "h_download"),
                          ("memory", "h_memory"), ("status", "h_status")):
            x, w = self.COLS[col]
            self.label(tr(head), x, 24, w, color="gray")
        self.radio, self.state = {}, {}
        for i, (key, cid) in enumerate((("lite", self.ID_LITE), ("general", self.ID_GENERAL))):
            dy = 46 + i * 26
            x, w = self.COLS["name"]
            self.radio[key] = self.add("BUTTON", tr("name_" + key), cid, x, dy - 2, w, 22,
                                       win32con.BS_AUTORADIOBUTTON | tab | (grp if i == 0 else 0))
            for col, text in (("speed", tr("speed_" + key)), ("quality", tr("q_" + key)),
                              ("download", model_size(key)), ("memory", tr("mem", gb=MODELS[key]["mem_gb"]))):
                x, w = self.COLS[col]
                self.label(text, x, dy, w)
            x, w = self.COLS["status"]
            self.state[key] = self.label("", x, dy, w)
        self.row("hint", 40)
        self.label(tr("hint"), 28, 0, W - 44, 34, color="gray")
        self.row("lowmem", 40)
        self.lowmem = self.label("", 28, 0, W - 44, 34, color="warn")
        self.separator()
        self.row("general", 100)
        self.auto = self.add("BUTTON", tr("set_autostart"), self.ID_AUTO, 16, 0, W - 32, 22,
                             win32con.BS_AUTOCHECKBOX | tab | grp)
        self.label(tr("set_language"), 16, 36, 100)
        self.lang = self.add("COMBOBOX", "", self.ID_LANG, 124, 32, 200, 120,
                             win32con.CBS_DROPDOWNLIST | win32con.WS_VSCROLL | tab | grp)
        for language in LANGUAGE_IDS.values():
            win32gui.SendMessage(self.lang, win32con.CB_ADDSTRING, 0, self.language_label(language))
        self.advanced = self.add("BUTTON", "", self.ID_ADVANCED, 16, 68, 200, 28, win32con.BS_PUSHBUTTON | tab | grp)
        self.row("adv", 96)
        self.label(tr("set_location"), 16, 8, W - 32, bold=True)
        self.folder = self.label("", 28, 32, W - 44, 22, style=0x1000 | 0x200 | 0x8000)  # SUNKEN|CENTERIMAGE|ENDELLIPSIS
        self.change = self.add("BUTTON", tr("set_change"), self.ID_CHANGE, 28, 62, 96, 28,
                               win32con.BS_PUSHBUTTON | tab | grp)
        self.add("BUTTON", tr("set_open"), self.ID_OPEN, 130, 62, 96, 28, win32con.BS_PUSHBUTTON | tab)
        self.reset = self.add("BUTTON", tr("set_default"), self.ID_DEFAULT, 232, 62, 96, 28,
                              win32con.BS_PUSHBUTTON | tab)
        self.pinning = True
        self.separator()
        self.row("bottom", 44)
        self.note = self.label(self.last_note, 16, 0, W - 140, 36, color=self.last_tone)
        self.close = self.add("BUTTON", tr("set_close"), self.ID_CLOSE, W - 112, 0, 96, 28,
                              win32con.BS_DEFPUSHBUTTON | tab | grp)

    def visible_rows(self, status):
        hidden = set()
        if status == "have":
            hidden.add("action")
        if not self.lowmem_text():
            hidden.add("lowmem")
        if not SettingsWindow.expanded:
            hidden.add("adv")
        return hidden

    def text_height(self, hwnd, w):
        """줄바꿈된 글자 높이(96 DPI 단위)."""
        hdc = win32gui.GetDC(hwnd)
        old = win32gui.SelectObject(hdc, win32gui.SendMessage(hwnd, win32con.WM_GETFONT, 0, 0))
        rc = wintypes.RECT(0, 0, scale(w), 0)
        windll.user32.DrawTextW(hdc, win32gui.GetWindowText(hwnd), -1, ctypes.byref(rc), 0x400 | 0x10 | 0x800)
        win32gui.SelectObject(hdc, old)
        win32gui.ReleaseDC(hwnd, hdc)
        return -(-rc.bottom * 96 // dpi())

    def place(self, hidden=None, progress_on=None):
        """줄을 쌓아 배치한다. 창이 모니터 작업 영역보다 길면 아래 저장 안내와 닫기 줄은 고정하고 위쪽만 스크롤한다."""
        if hidden is None:
            hidden, progress_on = self.last_layout
        self.last_layout = (hidden, progress_on)
        # 글 길이가 언어마다 다른 줄은 실제 글자 높이에 맞춘다
        for row in self.rows:
            if row["name"] in ("hint", "lowmem"):
                hwnd, x, dy, w, h = row["items"][0]
                th = max(18, self.text_height(hwnd, w))
                row["items"][0] = (hwnd, x, dy, w, th)
                row["height"] = th + 8
        content = [r for r in self.rows if not r["pinned"] and r["name"] not in hidden]
        pinned = [r for r in self.rows if r["pinned"] and r["name"] not in hidden]
        content_h = scale(14 + sum(r["height"] for r in content))
        pinned_h = scale(sum(r["height"] for r in pinned))
        left, top, right, bottom = work_area()
        frame = wintypes.RECT(0, 0, 0, 0)
        windll.user32.AdjustWindowRectEx(ctypes.byref(frame), self.style, False, 0)
        nc_w, nc_h = frame.right - frame.left, frame.bottom - frame.top
        width = scale(self.WIDTH)
        vbar_w = win32api.GetSystemMetrics(win32con.SM_CXVSCROLL)
        hbar_h = win32api.GetSystemMetrics(win32con.SM_CYHSCROLL)
        # 세로 스크롤 막대가 생기면 너비가 줄고, 가로 막대가 생기면 높이가 준다. 두 번 계산하면 정해진다.
        h_scrolling = False
        for _ in range(2):
            max_client = bottom - top - nc_h - (hbar_h if h_scrolling else 0)
            scrolling = content_h + pinned_h > max_client
            avail_w = right - left - nc_w - (vbar_w if scrolling else 0)
            h_scrolling = width > avail_w
        max_client = bottom - top - nc_h - (hbar_h if h_scrolling else 0)
        view_h = max(scale(60), max_client - pinned_h) if scrolling else content_h
        client_w = max(scale(200), min(width, avail_w))
        self.view_h, self.content_h = view_h, content_h
        self.view_w, self.content_w = client_w, width
        self.scroll = max(0, min(self.scroll, content_h - view_h)) if scrolling else 0
        self.hscroll = max(0, min(self.hscroll, width - client_w)) if h_scrolling else 0
        bar = vbar_w if scrolling else 0
        win32gui.MoveWindow(self.pane, 0, 0, client_w, view_h, False)
        moves = []
        y, py = 14, 0
        for row in self.rows:
            show = row["name"] not in hidden
            for hwnd, x, dy, w, h in row["items"]:
                on = show and (hwnd != self.progress or progress_on)
                if show:
                    x_px, w_px = scale(x) - self.hscroll, scale(w)
                    if row["pinned"]:
                        # 아래 줄(저장 안내, 닫기)은 가로로도 고정: 닫기는 보이는 오른쪽 끝에 붙이고 안내 칸은 그만큼 줄인다
                        x_px = scale(x)
                        if hwnd == self.close:
                            x_px = min(x_px, client_w - scale(w + 16))
                        elif hwnd == self.note:
                            w_px = max(scale(80), min(scale(w), client_w - scale(x) - scale(96 + 16 + 8)))
                        else:
                            w_px = min(w_px, client_w - 2 * scale(x))
                    top_px = view_h + scale(py + dy) if row["pinned"] else scale(y + dy) - self.scroll
                    win32gui.MoveWindow(hwnd, x_px, top_px, w_px, scale(h), False)
                moves.append((hwnd, on))
            if show:
                if row["pinned"]:
                    py += row["height"]
                else:
                    y += row["height"]
        for hwnd, on in moves:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWNA if on else win32con.SW_HIDE)
        info = SCROLLINFO(ctypes.sizeof(SCROLLINFO), 0x17, 0, content_h - 1, view_h, self.scroll, 0)  # RANGE|PAGE|POS|DISABLENOSCROLL
        windll.user32.SetScrollInfo(self.hwnd, win32con.SB_VERT, ctypes.byref(info), True)
        windll.user32.ShowScrollBar(self.hwnd, win32con.SB_VERT, scrolling)
        info = SCROLLINFO(ctypes.sizeof(SCROLLINFO), 0x17, 0, width - 1, client_w, self.hscroll, 0)
        windll.user32.SetScrollInfo(self.hwnd, win32con.SB_HORZ, ctypes.byref(info), True)
        windll.user32.ShowScrollBar(self.hwnd, win32con.SB_HORZ, h_scrolling)
        w_px = min(client_w + bar + nc_w, right - left)
        h_px = view_h + pinned_h + nc_h + (hbar_h if h_scrolling else 0)
        x0, y0, _, _ = win32gui.GetWindowRect(self.hwnd)
        x0 = max(left, min(x0, right - w_px))
        y0 = max(top, min(y0, bottom - h_px))
        win32gui.SetWindowPos(self.hwnd, 0, x0, y0, w_px, h_px, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        win32gui.InvalidateRect(self.hwnd, None, True)
        win32gui.InvalidateRect(self.pane, None, True)

    def scroll_to(self, pos):
        pos = max(0, min(pos, self.content_h - self.view_h))
        if pos != self.scroll:
            self.scroll = pos
            self.place()

    def hscroll_to(self, pos):
        pos = max(0, min(pos, self.content_w - self.view_w))
        if pos != self.hscroll:
            self.hscroll = pos
            self.place()

    def on_hscroll(self, hwnd, msg, wparam, lparam):
        code = win32api.LOWORD(wparam)
        line = scale(20)
        target = {win32con.SB_LINELEFT: self.hscroll - line, win32con.SB_LINERIGHT: self.hscroll + line,
                  win32con.SB_PAGELEFT: self.hscroll - self.view_w, win32con.SB_PAGERIGHT: self.hscroll + self.view_w,
                  win32con.SB_LEFT: 0, win32con.SB_RIGHT: self.content_w,
                  win32con.SB_THUMBTRACK: win32api.HIWORD(wparam),
                  win32con.SB_THUMBPOSITION: win32api.HIWORD(wparam)}.get(code)
        if target is not None:
            self.hscroll_to(target)
        return 0

    def on_hwheel(self, hwnd, msg, wparam, lparam):
        delta = ctypes.c_short(win32api.HIWORD(wparam)).value
        self.hscroll_to(self.hscroll + delta * scale(60) // 120)
        return 0

    def on_vscroll(self, hwnd, msg, wparam, lparam):
        code = win32api.LOWORD(wparam)
        line = scale(20)
        target = {win32con.SB_LINEUP: self.scroll - line, win32con.SB_LINEDOWN: self.scroll + line,
                  win32con.SB_PAGEUP: self.scroll - self.view_h, win32con.SB_PAGEDOWN: self.scroll + self.view_h,
                  win32con.SB_TOP: 0, win32con.SB_BOTTOM: self.content_h,
                  win32con.SB_THUMBTRACK: win32api.HIWORD(wparam),
                  win32con.SB_THUMBPOSITION: win32api.HIWORD(wparam)}.get(code)
        if target is not None:
            self.scroll_to(target)
        return 0

    def on_wheel(self, hwnd, msg, wparam, lparam):
        delta = ctypes.c_short(win32api.HIWORD(wparam)).value
        self.scroll_to(self.scroll - delta * scale(60) // 120)
        return 0

    def on_focus_change(self, ctrl):
        """Tab으로 스크롤 영역 밖 컨트롤에 가면 보이게 내린다."""
        if not self.view_h or win32gui.GetParent(ctrl) != self.pane:
            return
        l, t, r, b = win32gui.GetWindowRect(ctrl)
        left_px, top_px = win32gui.ScreenToClient(self.pane, (l, t))
        right_px, bottom_px = win32gui.ScreenToClient(self.pane, (r, b))
        if left_px < 0:
            self.hscroll_to(self.hscroll + left_px - scale(8))
        elif right_px > self.view_w:
            self.hscroll_to(self.hscroll + right_px - self.view_w + scale(8))
        if top_px < 0:
            self.scroll_to(self.scroll + top_px - scale(8))
        elif bottom_px > self.view_h:
            self.scroll_to(self.scroll + bottom_px - self.view_h + scale(8))

    @staticmethod
    def language_label(language):
        return {"auto": tr("auto"), "en": "English", "ko": "한국어"}[language]

    def lowmem_text(self):
        have = total_memory_gb()
        key = config["model"]
        if have and have < MODELS[key]["mem_gb"] + 2:
            return tr("low_mem", have=have, model=tr("name_" + key))
        return ""

    def status_text(self, key, status, percent):
        name = tr("name_" + key)
        if _moving.is_set():
            return tr("set_moving"), "status"
        if status == "busy":
            return tr("s_busy", model=name, percent=percent, size=model_size(key)), "status"
        if status == "have":
            return tr("s_ready", model=name), "ok"
        if status == "failed":
            kind, detail = _download_error.get(key, ("net", ""))
            return tr("s_fail_" + kind, model=name, error=detail, size=model_size(key)), "warn"
        if status == "damaged":
            return tr("s_damaged", model=name), "warn"
        return tr("s_missing", model=name), "status"

    def set_text(self, hwnd, text):
        if win32gui.GetWindowText(hwnd) != text:
            win32gui.SetWindowText(hwnd, text)

    def refresh(self):
        key = config["model"]
        for k in MODELS:
            win32gui.SendMessage(self.radio[k], win32con.BM_SETCHECK, int(key == k), 0)
            st, percent = model_status(k)
            self.set_text(self.state[k], tr("st_busy", percent=percent) if st == "busy" else tr("st_" + st))
        status, percent = model_status(key)
        text, tone = self.status_text(key, status, percent)
        self.colors[self.status] = tone
        self.set_text(self.status, text)
        busy_any = bool(_downloading)
        if status == "busy":
            self.set_text(self.get, tr("b_busy"))
        elif status in ("failed", "damaged"):
            self.set_text(self.get, tr("b_retry"))
        else:
            self.set_text(self.get, tr("b_get", size=model_size(key)))
        win32gui.EnableWindow(self.get, not busy_any and not _moving.is_set() and status != "have")
        win32gui.SendMessage(self.progress, 0x0402, percent if status == "busy" else 0, 0)  # PBM_SETPOS
        self.set_text(self.lowmem, self.lowmem_text())
        self.set_text(self.advanced, tr("adv_hide" if SettingsWindow.expanded else "adv_show"))
        self.set_text(self.folder, models_dir())
        moving = _moving.is_set()
        win32gui.EnableWindow(self.reset, bool(config.get("model_dir")) and not moving)
        win32gui.EnableWindow(self.change, not moving)
        checked = int(autostart_enabled())
        if win32gui.SendMessage(self.auto, win32con.BM_GETCHECK, 0, 0) != checked:
            win32gui.SendMessage(self.auto, win32con.BM_SETCHECK, checked, 0)
        win32gui.SendMessage(self.lang, win32con.CB_SETCURSEL, list(LANGUAGE_IDS.values()).index(config["language"]), 0)
        hidden = self.visible_rows(status)
        layout = (tuple(sorted(hidden)), status == "busy", win32gui.GetWindowText(self.lowmem))
        if layout != self.layout_key:
            self.layout_key = layout
            self.place(hidden, status == "busy")

    def on_color(self, hwnd, msg, wparam, lparam):
        tone = self.colors.get(lparam)
        result = win32gui.DefWindowProc(hwnd, msg, wparam, lparam)
        if tone:
            color = {"gray": win32api.GetSysColor(win32con.COLOR_GRAYTEXT), "ok": 0x00336B1E,  # BGR, 진한 초록
                     "warn": 0x002020B0, "status": win32api.GetSysColor(win32con.COLOR_WINDOWTEXT)}[tone]
            win32gui.SetTextColor(wparam, color)
            win32gui.SetBkColor(wparam, win32api.GetSysColor(win32con.COLOR_BTNFACE))
            return win32gui.GetSysColorBrush(win32con.COLOR_BTNFACE)
        return result

    def say(self, text, tone="ok"):
        SettingsWindow.last_note = text
        SettingsWindow.last_tone = tone
        self.colors[self.note] = tone
        if win32gui.IsWindow(self.hwnd):
            if win32gui.GetWindowText(self.note) != text:
                win32gui.SetWindowText(self.note, text)
            win32gui.InvalidateRect(self.note, None, True)

    def message(self, text, buttons=win32con.MB_OK | win32con.MB_ICONINFORMATION):
        return win32gui.MessageBox(self.hwnd, text, tr("set_title"), buttons)

    def on_command(self, hwnd, msg, wparam, lparam):
        cid, code = win32api.LOWORD(wparam), win32api.HIWORD(wparam)
        if cid in (self.ID_LITE, self.ID_GENERAL):
            if self.saved(self.tray.set_model, "lite" if cid == self.ID_LITE else "general"):
                self.say(tr("n_model"))
        elif cid == self.ID_GET:
            self.start_download()
        elif cid == self.ID_ADVANCED:
            SettingsWindow.expanded = not SettingsWindow.expanded
        elif cid == self.ID_CHANGE:
            self.change_folder()
        elif cid == self.ID_DEFAULT:
            self.change_folder(default=True)
        elif cid == self.ID_OPEN:
            folder = models_dir()
            try:
                os.makedirs(folder, exist_ok=True)
                os.startfile(folder)
            except OSError as e:
                log(traceback.format_exc())
                self.tray.set_tip(tr("tip"), balloon=tr("error", error=short_error(e)), error=True)
        elif cid == self.ID_AUTO:
            on = bool(win32gui.SendMessage(self.auto, win32con.BM_GETCHECK, 0, 0))
            try:
                set_autostart(on)
            except Exception as e:
                log(traceback.format_exc())
                self.message(tr("set_autostart_fail", error=e), win32con.MB_OK | win32con.MB_ICONWARNING)
            else:
                self.say(tr("n_auto"))
        elif cid == self.ID_LANG and code == win32con.CBN_SELCHANGE:
            index = win32gui.SendMessage(self.lang, win32con.CB_GETCURSEL, 0, 0)
            if not self.saved(self.tray.set_language, list(LANGUAGE_IDS.values())[index]):
                self.refresh()
                return 0
            SettingsWindow.last_note = tr("n_language")
            SettingsWindow.last_tone = "ok"
            win32gui.DestroyWindow(self.hwnd)
            SettingsWindow.current = SettingsWindow(self.tray)
            return 0
        elif cid == self.ID_CLOSE:
            win32gui.DestroyWindow(self.hwnd)
            return 0
        self.refresh()
        return 0

    def saved(self, func, *args):
        """설정 저장. 실패하면 알리고 False(설정 파일과 실행 중 값 모두 이전 그대로, refresh가 화면을 되돌림)."""
        try:
            func(*args)
            return True
        except OSError as e:
            log(traceback.format_exc())
            self.say(tr("save_fail_short", error=short_error(e)), "warn")
            self.message(tr("save_fail", error=short_error(e)), win32con.MB_OK | win32con.MB_ICONWARNING)
            return False

    def start_download(self):
        key = config["model"]
        if _downloading or not _busy.acquire(blocking=False):
            self.message(tr("set_busy_dl"))
            return
        _downloading[key] = 0  # 스레드가 시작되기 전에도 화면이 바로 "받는 중"이 되게

        def work():
            try:
                self.tray.download_job(key)
            finally:
                _downloading.pop(key, None)
                _busy.release()
        threading.Thread(target=work, daemon=True).start()

    def change_folder(self, default=False):
        if _downloading or _moving.is_set():
            self.message(tr("set_busy_folder"))
            return
        old = models_dir()
        if default:
            new = None
            note = tr("set_reset_note", old=DEFAULT_MODELS_DIR)
        else:
            pidl, _, _ = shell.SHBrowseForFolder(self.hwnd, None, tr("set_pick"),
                                                shellcon.BIF_RETURNONLYFSDIRS | 0x40)
            if pidl is None:
                return
            new = os.path.normpath(shell.SHGetPathFromIDList(pidl))
            if os.path.normcase(new) == os.path.normcase(old):
                return
            if not writable_dir(new):
                self.message(tr("set_bad_folder"), win32con.MB_OK | win32con.MB_ICONWARNING)
                return
            note = tr("set_move_note", old=old, size=model_size(config["model"]))
        if self.message(note, win32con.MB_YESNO | win32con.MB_ICONQUESTION) != win32con.IDYES:
            return
        target = new or DEFAULT_MODELS_DIR
        _moving.set()
        self.say(tr("set_moving"))

        def fail(error):
            _moving.clear()
            error = str(error).strip()
            if error and not error.endswith((".", "다")):
                error += "."
            text = tr("set_move_fail", error=error)
            self.say(text.replace("\n", " "), "warn")
            self.tray.set_tip(tr("tip"), balloon=text, error=True)

        def work():
            # 1) 새 폴더에 복사 2) 설정 저장 3) 옛 파일 정리. 어느 단계에서 실패해도 옛 폴더와 설정은 그대로다.
            with _busy:
                try:
                    unload_session(force=True)
                    plan = move_models(old, target)
                except Exception as e:
                    log(traceback.format_exc())
                    return fail(e if isinstance(e, MoveError) else short_error(e))
                try:
                    self.tray.set_model_dir(new)
                except OSError as e:
                    log(traceback.format_exc())
                    undo_move(plan)
                    return fail(short_error(e))
                finish_move(plan)
            _moving.clear()
            self.say(tr("n_folder"))
        threading.Thread(target=work, daemon=True).start()

    def on_timer(self, hwnd, msg, wparam, lparam):
        self.refresh()
        return 0

    def on_close(self, hwnd, msg, wparam, lparam):
        win32gui.DestroyWindow(hwnd)
        return 0

    def on_destroy(self, hwnd, msg, wparam, lparam):
        windll.user32.KillTimer(hwnd, self.TIMER)
        return 0

    def on_ncdestroy(self, hwnd, msg, wparam, lparam):
        SettingsWindow.windows.pop(hwnd, None)
        SettingsWindow.panes.pop(self.pane, None)
        windll.gdi32.DeleteObject(int(self.font))
        windll.gdi32.DeleteObject(int(self.bold))
        for icon in self.icons:
            if icon:
                win32gui.DestroyIcon(icon)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


def writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        with tempfile.TemporaryFile(dir=path):
            pass
        return True
    except OSError:
        return False


def icon_file():
    if os.path.exists(ICON):
        return ICON
    icon = os.path.join(DATA, "clipnukki.ico")
    if not os.path.exists(icon):
        make_icon(icon)
    return icon


class Tray:
    def __init__(self):
        icon = icon_file()
        self.balloon_settings = False
        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "ClipNukkiTray"
        wc.lpfnWndProc = {
            WM_TRAY: self.on_tray,
            win32gui.RegisterWindowMessage("TaskbarCreated"): self.on_taskbar,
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
            self.set_tip(tr("tip"), balloon=tr("welcome", model=tr(key), size=model_size(key)), settings=True)

    def set_tip(self, tip, add=False, balloon=None, error=False, settings=False):
        if balloon:
            self.balloon_settings = settings  # 이 알림을 누르면 설정 창을 연다
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        data = [self.hwnd, 0, flags, WM_TRAY, self.hicon, tip[:127]]
        if balloon:
            data[2] |= win32gui.NIF_INFO
            data += [balloon, 5000, tr("title"),
                     win32gui.NIIF_ERROR if error else win32gui.NIIF_INFO]
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD if add else win32gui.NIM_MODIFY, tuple(data))
        except pywintypes.error as e:
            # 탐색기가 다시 시작되는 중이면 실패할 수 있다. 알림만 놓치고 작업은 계속한다.
            log(f"tray update failed: {e!r}")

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
        except DownloadError as e:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=str(e), error=True, settings=True)
        except Exception as e:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=tr("error", error=e), error=True)
        finally:
            _busy.release()
            schedule_unload()

    # set_*는 저장에 실패하면 OSError를 그대로 낸다(실행 중 설정도 바뀌지 않음). 부른 쪽이 안내한다.
    def set_model(self, key):
        if config["model"] == key:
            return
        update_config(model=key)
        note = "" if os.path.exists(model_path(key)) else tr("next_download", size=model_size(key))
        self.set_tip(tr("tip"), balloon=tr("quality", model=tr(key)) + note)

    def set_model_dir(self, path):
        update_config(model_dir=path or None)
        self.set_tip(tr("tip"))

    def download_job(self, key):
        try:
            download_model(key, lambda s: self.set_tip(tr("title") + ": " + s))
            self.set_tip(tr("tip"), balloon=tr("set_dl_done", model=tr(key)))
        except Exception as e:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=str(e) if isinstance(e, RuntimeError) else tr("error", error=e), error=True,
                         settings=True)

    def set_language(self, language):
        if config["language"] != language:
            update_config(language=language)
            self.set_tip(tr("tip"))

    def try_save(self, func, *args):
        """트레이 메뉴에서 바꿀 때. 저장 실패는 알림으로 알린다."""
        try:
            func(*args)
        except OSError as e:
            log(traceback.format_exc())
            self.set_tip(tr("tip"), balloon=tr("save_fail", error=short_error(e)), error=True)

    def on_taskbar(self, hwnd, msg, wparam, lparam):
        self.set_tip(tr("tip"), add=True)  # 탐색기가 다시 시작되면 아이콘이 사라져 다시 올린다
        return 0

    def on_tray(self, hwnd, msg, wparam, lparam):
        if lparam == win32con.WM_LBUTTONDBLCLK:
            threading.Thread(target=self.run_job, daemon=True).start()
        elif lparam == NIN_BALLOONUSERCLICK and self.balloon_settings:
            SettingsWindow.show(self)
        elif lparam == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_RUN, tr("run"))
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            for key, mid in (("lite", ID_LITE), ("general", ID_GENERAL)):
                label = tr(key)
                if not os.path.exists(model_path(key)):
                    label = tr("download_label", model=label, size=model_size(key))
                flag = win32con.MF_STRING | (win32con.MF_CHECKED if config["model"] == key else 0)
                win32gui.AppendMenu(menu, flag, mid, label)
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            languages = win32gui.CreatePopupMenu()
            for mid, language in LANGUAGE_IDS.items():
                label = {"auto": tr("auto"), "en": "English", "ko": "한국어"}[language]
                flag = win32con.MF_STRING | (win32con.MF_CHECKED if config["language"] == language else 0)
                win32gui.AppendMenu(languages, flag, mid, label)
            win32gui.AppendMenu(menu, win32con.MF_POPUP, languages, tr("language"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_FOLDER, tr("folder"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_SETTINGS, tr("settings"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_QUIT, tr("quit"))
            try:
                pos = win32gui.GetCursorPos()
                # 앞으로 못 나와도 메뉴는 띄운다. 예외로 메뉴까지 건너뛰면 설정과 종료를 열 수 없다.
                if not to_front(self.hwnd):
                    log("tray menu: foreground refused, menu shown anyway")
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
            self.try_save(self.set_model, "lite")
        elif cmd == ID_GENERAL:
            self.try_save(self.set_model, "general")
        elif cmd in LANGUAGE_IDS:
            self.try_save(self.set_language, LANGUAGE_IDS[cmd])
        elif cmd == ID_FOLDER:
            try:
                os.makedirs(models_dir(), exist_ok=True)
                os.startfile(os.path.dirname(model_path(config["model"])))
            except OSError as e:
                log(traceback.format_exc())
                self.set_tip(tr("tip"), balloon=tr("error", error=short_error(e)), error=True)
        elif cmd == ID_SETTINGS:
            SettingsWindow.show(self)
        elif cmd == ID_QUIT:
            win32gui.DestroyWindow(self.hwnd)
        return 0

    def on_destroy(self, hwnd, msg, wparam, lparam):
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 0))
        except pywintypes.error as e:
            log(f"tray remove failed: {e!r}")  # 아이콘을 못 지워도 종료는 해야 한다
        win32gui.PostQuitMessage(0)
        return 0


def main():
    name = "ClipNukkiSingleInstance" if PERSONAL_DIR else "ClipNukki.Tray.SingleInstance"
    mutex = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return
    windll.user32.SetProcessDPIAware()
    first_run = not os.path.exists(CONFIG)
    tray = Tray()
    log("tray started")
    if first_run:
        # 처음 실행이면 준비 상태와 쓰는 법이 보이게 설정 창을 한 번 연다. 다음부터는 열지 않는다.
        try:
            save_config(config)
        except OSError as e:
            log(f"could not save first config: {e!r}")
        SettingsWindow.show(tray)
    user32 = windll.user32
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        current = SettingsWindow.current
        if current and user32.IsWindow(current.hwnd) and user32.IsDialogMessageW(current.hwnd, ctypes.byref(msg)):
            if msg.message == win32con.WM_KEYDOWN and msg.wParam == win32con.VK_TAB:
                current.on_focus_change(user32.GetFocus())
            continue
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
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
