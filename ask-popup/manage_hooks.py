"""Register or remove Ask Popup hooks in Claude Code user settings."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "ask_popup.py"
EVENTS = {
    "PreToolUse": ("pre", "AskUserQuestion", 1600),
    "Stop": ("stop", None, 1600),
    "UserPromptSubmit": ("close", None, 10),
}


def is_ours(handler, mode):
    if handler.get("type") != "command":
        return False
    args = handler.get("args")
    if isinstance(args, list) and len(args) == 2 and args[1] == mode and isinstance(args[0], str):
        path = args[0]
    elif args is None and isinstance(handler.get("command"), str):
        # Older manual registration for this same copy of ask_popup.py.
        match = re.fullmatch(r'(?:python(?:\.exe)?|py(?:\.exe)?)\s+["\']?(.+?)["\']?\s+' + mode,
                             handler["command"], re.IGNORECASE)
        if not match:
            return False
        path = match[1]
    else:
        return False
    return Path(path).is_absolute() and Path(path).resolve() == SCRIPT


def merge(settings, install):
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("The settings hooks field must be an object.")
    for event, (mode, matcher, timeout) in EVENTS.items():
        groups = hooks.get(event, [])
        if not isinstance(groups, list):
            raise ValueError(f"The {event} hook groups must be a list.")
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise ValueError(f"Invalid hook group in {event}.")
            if any(not isinstance(handler, dict) for handler in group["hooks"]):
                raise ValueError(f"Invalid command hook in {event}.")
        kept = []
        for group in groups:
            handlers = [handler for handler in group["hooks"] if not is_ours(handler, mode)]
            if len(handlers) == len(group["hooks"]):
                kept.append(group)
            elif handlers:
                kept.append({**group, "hooks": handlers})
        if install:
            handler = {"type": "command", "command": sys.executable,
                       "args": [str(SCRIPT), mode], "timeout": timeout}
            if mode == "stop":
                handler["asyncRewake"] = True
            group = {"hooks": [handler]}
            if matcher:
                group["matcher"] = matcher
            kept.append(group)
        if kept or (event in hooks and kept == groups):
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if hooks or "hooks" in settings:
        settings["hooks"] = hooks


def update(path, install):
    path = path.expanduser().resolve()
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        original = None
    if original is None and not install:
        return "Settings file is absent."
    settings = json.loads(original.decode("utf-8-sig")) if original is not None else {}
    if not isinstance(settings, dict):
        raise ValueError("Claude Code settings must be a JSON object.")
    before = json.dumps(settings, ensure_ascii=False, sort_keys=True)
    merge(settings, install)
    if json.dumps(settings, ensure_ascii=False, sort_keys=True) == before:
        return "No changes needed."

    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", delete=False) as file:
        pending = Path(file.name)
        file.write((json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    try:
        if (path.read_bytes() if path.exists() else None) != original:
            raise OSError("Settings changed during the update. Run the command again.")
        if original is not None:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".",
                                             suffix=".bak", delete=False) as file:
                backup = Path(file.name)
                file.write(original)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return f"Updated {path}" + (f"\nBackup: {backup}" if backup else "")


def check_webview():
    process = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(HERE / "ask_popup_wv.ps1"), "-Check"],
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True, text=True, errors="replace",
    )
    print((process.stdout or process.stderr).strip())
    return process.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall", "check"])
    parser.add_argument("--settings", type=Path, default=Path.home() / ".claude/settings.json")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This tool requires Windows.")
    try:
        if args.action == "check":
            return check_webview()
        if args.action == "install":
            check_webview()
        print(update(args.settings, install=args.action == "install"))
        return 0
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
