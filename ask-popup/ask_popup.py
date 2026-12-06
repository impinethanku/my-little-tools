"""Windows Claude Code hooks for AskUserQuestion, Stop and UserPromptSubmit."""

import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import ask_config
from popup_session import PopupSession

HERE = str(ask_config.HERE)
UI = os.path.join(HERE, "ask_popup_ui.ps1")
UI_WV = os.path.join(HERE, "ask_popup_wv.ps1")
LOG = os.path.join(tempfile.gettempdir(), "claude_ask_popup.log")
NO_WINDOW = 0x08000000


def board_resend():
    """보드에서 '다시 보내기'를 누른 답(세션이 못 읽은 답)이 있으면 그 글. 보낸 것으로 표시한다."""
    if not config['BOARD_SYNC']:
        return None
    try:
        with open(BS, encoding="utf-8") as f:
            r = json.load(f)
        if r.get("state") != "resend":
            return None
        r["state"], r["at"] = "resent", time.time()
        with open(BS, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False)
        return r.get("text")
    except (OSError, ValueError):
        return None


def board_put(spec, answerable):
    if not config['BOARD_SYNC']:
        return None
    try:
        os.makedirs(BOARD, exist_ok=True)
        Path(BA).unlink(missing_ok=True)
        body = {"sid": data.get("session_id", ""), "cwd": data.get("cwd", ""), "created": time.time(),
                "answerable": answerable, **{k: spec[k] for k in ("mode", "questions", "text") if k in spec}}
        tmp = BQ + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(body, f, ensure_ascii=False)
        os.replace(tmp, BQ)
    except Exception as e:
        log(f"{mode} board_put {e!r}")


def board_clear():
    if not config['BOARD_SYNC']:
        return None
    for f in (BQ, BA):
        try:
            os.remove(f)
        except OSError:
            pass


def board_answer():
    if not config['BOARD_SYNC']:
        return None
    try:
        with open(BA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def log(m):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S") + " hook " + m + "\n")


def idle_sec():
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LII(); li.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000


def project_name(cwd=None):
    """누가 물었는지: Orca 봇이면 봇 이름, 아니면 저장소(워크스페이스) 폴더 이름."""
    cwd = (data.get("cwd", "") if cwd is None else cwd).rstrip("\\/")
    parts = re.split(r"[\\/]", cwd)
    low = [x.lower() for x in parts]
    for i in range(len(low) - 2):
        if low[i] == ".orca" and low[i + 1] == "bots":
            bot = os.sep.join(parts[:i + 3])
            try:
                with open(os.path.join(bot, "bot.json"), encoding="utf-8") as f:
                    name = (json.load(f).get("name") or "").strip()
                if name:
                    return name
            except (OSError, ValueError):
                pass
            try:
                with open(os.path.join(bot, "SOUL.md"), encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("# "):
                            return line[2:].strip()
            except OSError:
                pass
            return parts[i + 2]
    d = cwd
    while d:
        g = os.path.join(d, ".git")
        if os.path.isdir(g):
            return os.path.basename(d)
        if os.path.isfile(g):                     # git worktree: .git 파일이 원래 저장소를 가리킨다
            try:
                with open(g, encoding="utf-8") as f:
                    m = re.match(r"gitdir:\s*(.+)", f.read().strip())
                if m:
                    gd = m.group(1).replace("\\", "/")
                    k = gd.lower().rfind("/.git/")
                    if k > 0:
                        return os.path.basename(gd[:k])
            except OSError:
                pass
            return os.path.basename(d)
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return os.path.basename(cwd) or "Claude"


AV_COLORS = ["#f6e3a1", "#a8d8ea", "#c3e6a5", "#f7c5a8", "#d5c3f0", "#f4b6c2"]


def asker_color(cwd=None):
    """아바타 색: Orca 봇이면 bot.json avatarColor, 아니면 이름으로 정한 색."""
    cwd = (data.get("cwd", "") if cwd is None else cwd).rstrip("\\/")
    parts = re.split(r"[\\/]", cwd)
    low = [x.lower() for x in parts]
    for i in range(len(low) - 2):
        if low[i] == ".orca" and low[i + 1] == "bots":
            try:
                with open(os.path.join(os.sep.join(parts[:i + 3]), "bot.json"), encoding="utf-8") as f:
                    c = (json.load(f).get("avatarColor") or "").strip()
                if re.fullmatch(r"#[0-9a-fA-F]{3,8}", c):
                    return c
            except (OSError, ValueError):
                pass
    name = project_name(cwd)
    return AV_COLORS[sum(map(ord, name)) % len(AV_COLORS)]


def open_in_orca():
    """'앱에서 답할게요'를 누르면 질문한 세션을 Orca 화면에서 연다. 창은 ps1이 이미 앞으로 올렸다."""
    sid = os.environ.get("ORCA_AGENT_SESSION_ID", "")
    exe = os.environ.get("ORCA_CLI_COMMAND") or "orca"
    if not sid:
        log(f"{mode} orca: ORCA_AGENT_SESSION_ID 없음")
        return

    def run(*args):
        r = subprocess.run([exe, *args, "--json"], capture_output=True, timeout=8, creationflags=0x08000000)
        out = r.stdout.decode("utf-8", "replace")
        try:
            j = json.loads(out) if out.strip().startswith("{") else {}
        except ValueError:
            j = {}
        code = r.returncode if r.returncode else (0 if j.get("ok", True) else 1)
        return code, j

    def err(j):
        return ((j.get("error") or {}).get("message") or "")[:120]

    try:
        code, j = run("agent", "show", f"orca_session_id:{sid.removeprefix('orca_session_id:')}")
        places = (j.get("result") or {}).get("places") or []
        if not places:
            log(f"{mode} orca: 세션 위치 없음 code={code}")
            return
        pl = places[0]
        term = pl.get("terminalHandle") or pl.get("terminal") or pl.get("handle")
        wid = pl.get("worktreeId") or ""
        if term and pl.get("kind") == "terminal":
            code, j = run("terminal", "switch", "--terminal", str(term))
            log(f"{mode} orca: terminal switch code={code} {err(j)}")
        elif wid.startswith("folder:"):
            # 봇(취준 코치 등)은 폴더 워크스페이스라 CLI로 열 수 없다(Orca CLI가 거부). Orca 창만 올린 채로 둔다.
            log(f"{mode} orca: 폴더 워크스페이스({pl.get('workspace')})라 창만 올림")
        elif wid:
            code, j = run("worktree", "activate", "--worktree", "id:" + wid)
            log(f"{mode} orca: worktree activate code={code} {err(j)}")
        else:
            log(f"{mode} orca: 열 곳 없음 kind={pl.get('kind')}")
    except Exception as e:
        log(f"{mode} orca: {e!r}")


def front_exe():
    """맨 앞 창의 실행 파일 이름(소문자). 알 수 없으면 ''."""
    try:
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        h = u.GetForegroundWindow()
        if not h:
            return ""
        pid = ctypes.c_ulong(0)
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if not pid.value:
            return ""
        k.OpenProcess.restype = ctypes.c_void_p
        ph = k.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not ph:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(len(buf))
            if not k.QueryFullProcessImageNameW(ctypes.c_void_p(ph), 0, buf, ctypes.byref(n)):
                return ""
            return os.path.basename(buf.value).lower()
        finally:
            k.CloseHandle(ctypes.c_void_p(ph))
    except Exception:
        return ""


def ui_page(spec):
    """WebView2판 창 HTML 한 장: ask_ui.html에 spec(본문·질문은 HTML로 바꿔서)을 넣는다."""
    import ask_md
    d = {k: spec.get(k) for k in ("mode", "who", "color", "test", "_test", "labels", "language", "initial", "editing") if spec.get(k) is not None}
    if spec.get("mode") == "text":
        d["html"] = ask_md.to_html(spec.get("text") or "", spec["labels"]["visual"])
        d["bottom"] = not spec.get("editing")
    else:
        d["questions"] = [{"question": q.get("question") or "", "header": q.get("header") or "",
                           "multiSelect": bool(q.get("multiSelect")),
                           "html": ask_md.to_html(q.get("question") or "", spec["labels"]["visual"]),
                           "options": [{"label": o.get("label") or "",
                                        "dhtml": ask_md.inline(o.get("description") or "")}
                                       for o in q.get("options") or []]}
                          for q in spec.get("questions") or []]
    js = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    with open(os.path.join(HERE, "ask_ui.html"), encoding="utf-8") as f:
        page = f.read().replace("__SPEC__", js)
    try:                                     # Orca 채팅과 같은 Geist 글꼴을 data URL로 넣음(2026-11-29)
        import base64
        with open(os.path.join(HERE, "Geist-Variable.woff2"), "rb") as g:
            font = "data:font/woff2;base64," + base64.b64encode(g.read()).decode()
    except OSError:
        font = "about:blank"                 # 글꼴 파일이 없으면 Segoe UI·맑은 고딕으로
    return page.replace("__GEIST__", font)


def ui_spec(spec):
    """창에 넘길 spec: 마크다운을 HTML(본문)과 기호 뺀 글(라벨)로 바꿔 붙인다. 보드에는 원래 spec이 간다."""
    try:
        import ask_md
    except Exception as e:
        log(f"{mode} ask_md import {e!r}")
        return spec
    try:
        out = dict(spec)
        try:
            out["page"] = ui_page(spec)
        except Exception as e:
            log(f"{mode} ui_page {e!r}")
        if spec.get("mode") == "text" and spec.get("text"):
            out["html"] = ask_md.page(spec["text"])
        if spec.get("questions"):
            qs = []
            for q in spec["questions"]:
                q = dict(q)
                t = q.get("question") or ""
                if ask_md.has_blocks(t):
                    q["_html"] = ask_md.page(t, bg="#1e1e1e", font_px=16, pad="0", bold=True)
                else:
                    q["_plain"] = ask_md.plain(t)
                q["options"] = [dict(o, _plain=ask_md.plain(o.get("description") or "")) for o in q.get("options") or []]
                qs.append(q)
            out["questions"] = qs
        return out
    except Exception as e:
        log(f"{mode} ask_md {e!r}")
        return spec



def run_ui(spec, session=None):
    deadline = time.monotonic() + spec["wait_sec"] + 60
    with tempfile.TemporaryDirectory(prefix="claude_ask_") as directory:
        sp, op = Path(directory, "spec.json"), Path(directory, "out.json")
        uspec = ui_spec(spec)
        if session:
            uspec["owner_event"] = session.lifetime
        sp.write_text(json.dumps(uspec, ensure_ascii=False), encoding="utf-8")
        uis = [UI]
        if uspec.get("page") and Path(UI_WV).is_file() and Path(HERE, "wv2").is_dir():
            uis.insert(0, UI_WV)
        for ui in uis:
            if session and session.cancelled():
                return None
            with tempfile.TemporaryFile() as errors:
                with subprocess.Popen(
                    ["powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass",
                     "-WindowStyle", "Hidden", "-File", ui, str(sp), str(op)],
                    stdout=subprocess.DEVNULL, stderr=errors, creationflags=NO_WINDOW,
                ) as process:
                    try:
                        while process.poll() is None and time.monotonic() < deadline:
                            if session and session.cancelled():
                                log(f"{mode} closed after app reply")
                                return None
                            got = board_answer() if session else None
                            if isinstance(got, dict) and got:
                                log(f"{mode} board answer")
                                return {**got, "_board": True}
                            time.sleep(0.2)
                    finally:
                        if process.poll() is None:
                            process.kill()  # Uses the original process handle, never a recorded PID.
                            process.wait()
                errors.seek(0)
                log(f"{mode} ui {Path(ui).name} exit={process.returncode} out={op.exists()} "
                    f"err={errors.read(300).decode('utf-8', 'replace')!r}")
            if session and session.cancelled():
                return None
            if op.exists():
                return json.loads(op.read_text(encoding="utf-8-sig"))
            if process.returncode != 3 or time.monotonic() >= deadline:
                break
    return None


def show(spec, session, away=True):
    if away and config["IDLE_SKIP"] and idle_sec() > config["IDLE_SKIP"]:
        log(f"{mode} skipped after inactivity")
        board_put(spec, False)
        return None
    if front_exe() in {name.casefold() for name in config["SKIP_FRONT"]}:
        log(f"{mode} skipped in configured foreground app")
        board_put(spec, False)
        return None
    who = project_name()
    labels = ask_config.LABELS[config["LANGUAGE"]]
    focus = re.sub(r"(?i)\.exe$", "", config["FOCUS_APP"].strip())
    attachment = os.path.expanduser(os.path.expandvars(config["ATTACH_DIR"]))
    spec = {
        "title": f"{who} · {labels['question']}", "who": who, "color": asker_color(),
        "labels": labels, "language": config["LANGUAGE"], "wait_sec": config["WAIT_SEC"],
        "away_sec": config["AWAY_SEC"] if away else 0, "focus_app": focus,
        "attach_dir": str(ask_config.HERE / attachment), **spec,
    }
    board_put(spec, True)
    try:
        got = run_ui(spec, session)
        if got and got.get("skip") and focus.casefold() == "orca" and not session.cancelled():
            open_in_orca()
        return got
    finally:
        board_clear()


QUESTION_END = re.compile(
    r"(?:[?？]|까요|할래요|인가요|있나요|나요|주세요|주실래요|주시겠어요|부탁드립니다)"
    r"[.!~\s*_\x60)\]»”]*$"
)
PROMPT_START = re.compile(
    r"^(?:please\s+(?:choose|pick|confirm|specify|tell me|let me know|reply|select|provide)"
    r"|(?:can|could|would|will) you\s+(?:choose|pick|confirm|specify|tell me|let me know|reply|select|provide)"
    r"|(?:should|shall) I\s+(?:use|keep|start|continue|apply|leave|remove|change|proceed)"
    r"|let me know\s+(?:if|whether|which|what|how))\b", re.IGNORECASE
)
GREETING = re.compile(r"^(?:(?:hi|hello|hey)[!.!, ]+)?(?:what can i help you with(?: today)?|how can i help(?: you)?(?: today)?)\?$", re.IGNORECASE)
FENCE = re.compile(r"^(?:\x60{3,}|~{3,})")
MARKUP = re.compile(r"^(?:#{1,6}\s+|[*+-]\s+|\d+[.)]\s+)")


def is_question(text):
    candidates = []
    fence = ""
    for line in text.splitlines():
        line = line.strip()
        marker = FENCE.match(line)
        if marker:
            char = marker[0][0]
            if not fence:
                fence = char
            elif char == fence:
                fence = ""
            continue
        if not line or fence or line.startswith((">", "|", '"', "“", "\x60")):
            continue
        line = MARKUP.sub("", line).lstrip("*_ ")
        line = re.sub(r"\bhttps?://\S+", "", line).strip()
        if line and not GREETING.fullmatch(line):
            candidates.append(line)
    return any(QUESTION_END.search(line) or PROMPT_START.match(line) for line in candidates[-3:])


def edit_settings(error):
    labels = ask_config.LABELS[config["LANGUAGE"]]
    initial = json.dumps(config, ensure_ascii=False, indent=2)
    if error:
        try:
            initial = ask_config.LOCAL.read_text(encoding="utf-8-sig")
        except OSError:
            pass
    while True:
        help_text = "Edit the settings JSON and save. SKIP_FRONT and SKIP_CWD are lists. Use 0 to disable idle limits."
        if config["LANGUAGE"] == "ko":
            help_text = "설정 JSON을 편집하고 저장하세요. SKIP_FRONT와 SKIP_CWD는 목록입니다. 자리 비움 제한을 끄려면 0을 입력하세요."
        spec = {"mode": "text", "title": labels["settings"], "who": "Ask Popup",
                "labels": labels, "language": config["LANGUAGE"], "wait_sec": 1500,
                "editing": True, "initial": initial, "text": help_text + (f"\n\n{error}" if error else "")}
        got = run_ui(spec)
        if not got or "answer" not in got:
            return 0
        initial = got["answer"]
        try:
            ask_config.save(initial)
            print(f"{labels['save']} · {ask_config.LOCAL}")
            return 0
        except (OSError, ValueError) as exc:
            error = str(exc)


def handle(session_id):
    popup = PopupSession(session_id)
    if mode == "close":
        if not popup.cancel():
            board_clear()
        return 0
    if os.path.exists(os.path.join(HERE, "ask_popup.off")):
        return 0
    cwd = data.get("cwd", "").casefold()
    if any(part.casefold() in cwd for part in config["SKIP_CWD"]):
        return 0

    with popup as session:
        if session is None:
            log(f"{mode} duplicate popup ignored")
            return 0
        if mode == "pre":
            ti = data.get("tool_input") or {}
            qs = ti.get("questions") or []
            if data.get("tool_name") != "AskUserQuestion" or not qs:
                return 0
            answers = (show({"mode": "questions", "questions": qs}, session) or {}).get("answers")
            if answers and not session.cancelled():
                sys.stdout.write(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "permissionDecisionReason": "The user answered in Ask Popup.",
                    "updatedInput": {**ti, "answers": answers},
                }}, ensure_ascii=False))
            return 0

        board_clear()
        again = board_resend()
        if again and not session.cancelled():
            sys.stderr.write(f"사용자가 보드에서 다시 보낸 답: {again}\n"
                             f"앱에서도 보이게 이번 답장 첫 줄에 '> 보드 답: {again}'를 적고 시작할 것.")
            return 2
        text = data.get("last_assistant_message")
        if data.get("stop_hook_active") or not isinstance(text, str) or not is_question(text):
            return 0
        shown = text.strip()
        if len(shown) > 3000:
            shown = shown[-3000:]
            newline = shown.find("\n")
            shown = "…" + ("\n" + shown[newline + 1:] if 0 <= newline < 400 else shown)
        got = show({"mode": "text", "text": shown}, session, away=False) or {}
        answer = got.get("answer")
        if not answer or session.cancelled():
            return 0
        channel = "보드" if got.get("_board") else "팝업"
        quote = "\n".join("> " + line for line in str(answer).splitlines())
        if config["LANGUAGE"] == "ko":
            sys.stderr.write(f"사용자가 {channel}에서 답함: {answer}\n"
                             f"앱에서도 보이게 아래 인용으로 답장을 시작할 것.\n> {channel} 답:\n{quote}")
        else:
            channel = "board" if got.get("_board") else "popup"
            sys.stderr.write(f"The user answered in the {channel}: {answer}\n"
                             f"Start your reply with this quote so it appears in the app.\n> {channel.title()} reply:\n{quote}")
        return 2


def main():
    global config, data, mode, BOARD, BQ, BA, BS
    mode = sys.argv[1] if len(sys.argv) > 1 else "pre"
    config, error = ask_config.load()
    if mode == "settings":
        return edit_settings(error)
    if mode not in {"pre", "stop", "close"}:
        return 0
    if error:
        log("Invalid local settings. Using defaults.")
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    if not isinstance(data, dict):
        return 0
    if not isinstance(data.get("cwd"), str):
        data["cwd"] = ""
    session_id = data.get("session_id", "")
    if not isinstance(session_id, str) or not re.fullmatch(r"[\w-]{1,128}", session_id):
        return 0
    BOARD = os.path.join(os.path.expanduser("~"), ".claude", "board_ask")
    BQ = os.path.join(BOARD, session_id + ".json")
    BA = os.path.join(BOARD, session_id + ".answer.json")
    BS = os.path.join(BOARD, "sent", session_id + ".json")
    return handle(session_id)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        log(f"{sys.argv[1:2]} hook could not complete: {exc!r}")
        sys.exit(0)
