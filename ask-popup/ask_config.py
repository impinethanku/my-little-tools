"""Read, validate, and save Ask Popup preferences."""

import json
import os
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
LOCAL = HERE / "ask-popup.local.json"
DEFAULTS = HERE / "ask-popup.defaults.json"

LABELS = {
    "en": {
        "question": "Question", "questions": "Questions", "close": "Close (Esc)",
        "send": "Send", "skip": "Answer in the app", "note": "Free text / note",
        "memo": "note", "answer": "Answer", "paste": "Paste an image with Ctrl+V",
        "remove": "Remove", "image": "See attached image", "attachment": "[Attached images]",
        "test": "Test window. Answers stay here.", "visual": "Open the visual in Orca.",
        "settings": "Settings", "save": "Save", "cancel": "Cancel",
    },
    "ko": {
        "question": "질문", "questions": "질문", "close": "닫기 (Esc)",
        "send": "보내기", "skip": "앱에서 답할게요", "note": "직접 입력 / 메모",
        "memo": "메모", "answer": "답", "paste": "사진은 Ctrl+V로 붙여 넣을 수 있어요",
        "remove": "빼기", "image": "사진 참고", "attachment": "[첨부 사진]",
        "test": "테스트 창: 답은 전달되지 않음", "visual": "그림은 앱에서 보세요",
        "settings": "설정", "save": "저장", "cancel": "취소",
    },
}


def validate(values, defaults):
    if not isinstance(values, dict):
        raise ValueError("Settings must be a JSON object.")
    for key, value in values.items():
        if key not in defaults or type(value) is not type(defaults[key]):
            raise ValueError(f"Unknown setting or wrong value type: {key}")
        if isinstance(value, list) and any(not isinstance(item, str) or not item for item in value):
            raise ValueError(f"{key} must contain nonempty strings.")
    config = defaults | values
    # The installed hooks allow 1600 seconds including setup and fallback.
    for key in ("WAIT_SEC", "IDLE_SKIP", "AWAY_SEC"):
        minimum = 1 if key == "WAIT_SEC" else 0
        if not minimum <= config[key] <= 1500:
            raise ValueError(f"{key} must be between {minimum} and 1500 seconds.")
    if not config["ATTACH_DIR"].strip():
        raise ValueError("ATTACH_DIR must be a nonempty path.")
    if config["LANGUAGE"] not in LABELS:
        raise ValueError("LANGUAGE must be en or ko.")
    return config


def load():
    defaults = json.loads(DEFAULTS.read_text(encoding="utf-8-sig"))
    try:
        return validate(json.loads(LOCAL.read_text(encoding="utf-8-sig")), defaults), None
    except FileNotFoundError:
        return defaults, None
    except (OSError, ValueError) as error:
        return defaults, str(error)


def save(text):
    values = json.loads(text)
    validate(values, json.loads(DEFAULTS.read_text(encoding="utf-8-sig")))
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=HERE, delete=False) as file:
        temporary = Path(file.name)
        json.dump(values, file, ensure_ascii=False, indent=2)
        file.write("\n")
    try:
        temporary.replace(LOCAL)
    finally:
        temporary.unlink(missing_ok=True)
