"""Register or remove Ask Popup hooks in Claude Code user settings."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "ask_popup.py"
# When this copy's registration last changed. A hook run recorded before this time doesn't prove the current registration works.
REGISTERED = HERE / "ask-popup.registered"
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


def is_other_copy(handler, mode):
    """A registration of this mode for some other copy of ask_popup.py (command string or args)."""
    path = hook_path(handler)
    if not path or Path(path.replace("\\", "/")).name.lower() != "ask_popup.py" or is_ours(handler, mode):
        return False
    args = handler.get("args")
    if isinstance(args, list):
        return mode in [a for a in args if isinstance(a, str)]
    return bool(re.search(r"\s['\"]?" + mode + r"['\"]?\s*$", handler.get("command") or ""))


def merge(settings, install):
    """Remove this copy's hooks; on install also move other copies' registrations here."""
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
            handlers = [handler for handler in group["hooks"] if not is_ours(handler, mode)
                        and not (install and is_other_copy(handler, mode))]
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


def hook_path(handler):
    """Script path of a command hook that runs some copy of ask_popup.py, else None."""
    if not isinstance(handler, dict) or handler.get("type") != "command":
        return None
    args = handler.get("args")
    parts = [a for a in args if isinstance(a, str)] if isinstance(args, list) else []
    parts.append(handler.get("command") if isinstance(handler.get("command"), str) else "")
    for part in parts:
        match = re.search(r""""([^"]*ask_popup\.py)"|'([^']*ask_popup\.py)'|([A-Za-z]:[\\/][^"']*?ask_popup\.py|\S*ask_popup\.py)""", part, re.IGNORECASE)
        if match:
            return next(group for group in match.groups() if group)
    return None


def runs_for(group, tool):
    """Whether Claude Code runs this hook group for the tool (no matcher, "" and "*" mean every tool)."""
    matcher = group.get("matcher")
    if tool is None or matcher in (None, "", "*"):
        return True
    try:
        if re.fullmatch(r"[\w\-, |]+", matcher, re.ASCII):  # plain names; anything else is a regular expression
            return tool in (name.strip() for name in re.split(r"[,|]", matcher))
        return bool(re.search(re.sub(r"\(\?<(?![=!])", "(?P<", matcher), tool))  # JavaScript writes named groups as (?<name>
    except (TypeError, re.error):
        return False


def status(path):
    """Which of this copy's hooks are registered, and any other Ask Popup copies."""
    path = Path(path).expanduser().resolve()
    result = {"settings": str(path), "ours": {event: False for event in EVENTS}, "others": [], "error": ""}
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return result
    except (OSError, ValueError) as error:
        result["error"] = str(error)
        return result
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    for event, (mode, tool, _) in EVENTS.items():
        groups = hooks.get(event) if isinstance(hooks, dict) else None
        for group in groups if isinstance(groups, list) else []:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            for handler in handlers if isinstance(handlers, list) else []:
                if not isinstance(handler, dict):
                    continue
                if is_ours(handler, mode):
                    result["ours"][event] = result["ours"][event] or runs_for(group, tool)
                else:
                    other = hook_path(handler)
                    if other and other not in result["others"]:
                        result["others"].append(other)
    return result


def update(path, install):
    changed, backup, path = change(path, install)
    if changed is None:
        return "Settings file is absent."
    if not changed:
        return "No changes needed."
    return f"Updated {path}" + (f"\nBackup: {backup}" if backup else "")


def change(path, install):
    """Apply install or removal. Returns (changed, backup, path); changed is None for a missing file."""
    path = path.expanduser().resolve()
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        original = None
    if original is None and not install:
        return None, None, path
    settings = json.loads(original.decode("utf-8-sig")) if original is not None else {}
    if not isinstance(settings, dict):
        raise ValueError("Claude Code settings must be a JSON object.")
    before = json.dumps(settings, ensure_ascii=False, sort_keys=True)
    merge(settings, install)
    if json.dumps(settings, ensure_ascii=False, sort_keys=True) == before:
        return False, None, path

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
    try:
        REGISTERED.write_text(json.dumps({"time": datetime.now().isoformat(), "install": install}), encoding="utf-8")
    except OSError:
        pass
    return True, backup, path


def webview_status():
    """(exit code, message) from the WebView2 check in ask_popup_wv.ps1."""
    process = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(HERE / "ask_popup_wv.ps1"), "-Check"],
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True, text=True, errors="replace",
    )
    return process.returncode, (process.stdout or process.stderr).strip()


def check_webview():
    code, message = webview_status()
    print(message)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall", "check"])
    parser.add_argument("--settings", type=Path, default=Path.home() / ".claude/settings.json")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This tool requires Windows.")
    try:
        if args.action == "check":
            code = check_webview()
            state = status(args.settings)
            count = sum(state["ours"].values())
            print(f"Hooks for this copy: {count} of {len(EVENTS)} registered in {state['settings']}.")
            for other in state["others"]:
                print(f"Another Ask Popup copy is registered: {other}")
            if state["error"]:
                print(f"Could not read the settings file: {state['error']}")
            return code
        if args.action == "install":
            check_webview()
        print(update(args.settings, install=args.action == "install"))
        return 0
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
