"""Read, validate, and save Ask Popup preferences."""

from datetime import datetime
import json
import os
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
LOCAL = HERE / "ask-popup.local.json"
DEFAULTS = HERE / "ask-popup.defaults.json"
# Written each time Claude Code runs one of this folder's hooks. The settings window shows it as the live check.
LAST_CALL = Path(os.environ.get("ASK_POPUP_LASTCALL") or HERE / "ask-popup.lastcall")  # The variable is for tests.

LABELS = {
    "en": {
        "question": "Question", "questions": "Questions", "close": "Close (Esc)",
        "send": "Send", "skip": "Answer in the app", "note": "Free text / note",
        "memo": "note", "answer": "Answer", "paste": "Paste an image with Ctrl+V",
        "remove": "Remove", "image": "See attached image", "image_fail": "Couldn't save the image. Try again or remove it.", "attachment": "[Attached images]",
        "test": "Preview window. Answers don't go to Claude.", "visual": "Open the visual in Orca.",
        "settings": "Settings", "save": "Save", "cancel": "Cancel",
    },
    "ko": {
        "question": "질문", "questions": "질문", "close": "닫기 (Esc)",
        "send": "보내기", "skip": "앱에서 답할게요", "note": "직접 입력 / 메모",
        "memo": "메모", "answer": "답", "paste": "사진은 Ctrl+V로 붙여 넣을 수 있어요",
        "remove": "빼기", "image": "사진 참고", "image_fail": "사진을 저장하지 못했어요. 다시 보내거나 사진을 빼 주세요.", "attachment": "[첨부 사진]",
        "test": "미리보기 창: 답은 Claude에 가지 않음", "visual": "그림은 앱에서 보세요",
        "settings": "설정", "save": "저장", "cancel": "취소",
    },
}


class SettingError(ValueError):
    """A rejected value. key names the field so the settings window can mark it."""

    def __init__(self, key, message, errors=None):
        super().__init__(message)
        self.key = key
        self.errors = errors or {key: message}  # Every rejected field when the form had more than one.


def validate(values, defaults):
    if not isinstance(values, dict):
        raise ValueError("Settings must be a JSON object.")
    for key, value in values.items():
        if key not in defaults or type(value) is not type(defaults[key]):
            raise SettingError(key, f"Unknown setting or wrong value type: {key}")
        if isinstance(value, list) and any(not isinstance(item, str) or not item for item in value):
            raise SettingError(key, f"{key} must contain nonempty strings.")
    config = defaults | values
    # The installed hooks allow 1600 seconds including setup and fallback.
    for key in ("WAIT_SEC", "IDLE_SKIP", "AWAY_SEC"):
        minimum = 1 if key == "WAIT_SEC" else 0
        if not minimum <= config[key] <= 1500:
            raise SettingError(key, f"{key} must be between {minimum} and 1500 seconds.")
    if not config["ATTACH_DIR"].strip():
        raise SettingError("ATTACH_DIR", "ATTACH_DIR must be a nonempty path.")
    if config["LANGUAGE"] not in LABELS:
        raise SettingError("LANGUAGE", "LANGUAGE must be en or ko.")
    return config


def load():
    defaults = json.loads(DEFAULTS.read_text(encoding="utf-8-sig"))
    try:
        return validate(json.loads(LOCAL.read_text(encoding="utf-8-sig")), defaults), None
    except FileNotFoundError:
        return defaults, None
    except (OSError, ValueError) as error:
        return defaults, str(error)


def record_call(event):
    try:
        LAST_CALL.write_text(json.dumps({"time": datetime.now().isoformat(), "event": event}),
                             encoding="utf-8")
    except OSError:
        pass


def default_values():
    return json.loads(DEFAULTS.read_text(encoding="utf-8-sig"))


def attach_path(value):
    """Where pasted images go. Relative paths are based on this folder."""
    return HERE / os.path.expanduser(os.path.expandvars(value.strip()))


def save(text):
    save_values(json.loads(text))


def save_values(values):
    """Write the local file. Keys already in it and values that differ from the defaults are kept."""
    base = default_values()
    validate(values, base)
    try:
        existing = json.loads(LOCAL.read_text(encoding="utf-8-sig"))
        existing = existing if isinstance(existing, dict) else {}
    except (OSError, ValueError):
        existing = {}
    kept = {key: value for key, value in values.items() if key in existing or base.get(key) != value}
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=HERE, delete=False) as file:
        temporary = Path(file.name)
        json.dump(kept, file, ensure_ascii=False, indent=2)
        file.write("\n")
    try:
        temporary.replace(LOCAL)
    finally:
        temporary.unlink(missing_ok=True)
