import json
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import ask_config
import ask_md
import ask_popup
import manage_hooks
from popup_session import PopupSession

# Tests never write the record files of the folder they run from.
_RECORDS = tempfile.mkdtemp(prefix="ask_popup_test_")
manage_hooks.REGISTERED = Path(_RECORDS, "ask-popup.registered")
ask_config.LAST_CALL = Path(_RECORDS, "ask-popup.lastcall")

# Expected Stop classifier outcomes. PreToolUse bypasses this heuristic.
QUESTION_CASES = [
    ("Should I keep the existing export format?", True),
    ("Could you confirm the destination", True),
    ("Should I keep the working copy", True),
    ("Please select the destination folder.", True),
    ("Let me know whether to preserve the source.", True),
    ("**Can you review the table?**\n\n| Option | Size |\n| --- | --- |\n| A | 2 |", True),
    ("Would you prefer A or B？", True),
    ("The destination is ready.", False),
    ("I wondered whether to keep the old behavior.", False),
    ("See https://example.com/search?q=why?", False),
    ("> Is this still a question?\nI recorded the quote.", False),
    ('"Ready?"\nThat was the original label.', False),
    ("```text\nShould I run this?\n```\nThe code block is a fixture.", False),
    ("Hi! What can I help you with today?", False),
    ("기존 폴더를 유지할까요?", True),
    ("어느 버전을 사용할까요", True),
    ("배포할 경로를 알려 주세요.", True),
    ("기존 폴더도 확인 부탁드립니다.", True),
    ("**원본도 남겨 주실래요?**", True),
    ("경로를 확인했습니다.", False),
    ("> 어느 폴더로 옮길까요?\n이전 질문을 기록했습니다.", False),
    ("어떤 경로가 맞는지 조사했습니다.", False),
    # Requests that end with a period still need the user (Iris review, round 4).
    ("Please approve the plan.", True),
    ("Waiting for your approval before I push.", True),
    ("I need your decision on the folder.", True),
    ("계획을 승인해 주세요.", True),
    ("검토 후 진행 여부 확인 바랍니다.", True),
    ("결정해 주시면 바로 진행하겠습니다.", True),
    # A question already settled in the same message is a report.
    ("Should I keep the old file?\nI went ahead and kept it, so no action is needed.", False),
    ("Please approve the plan.\nI already pushed it.", False),
    ("기존 폴더를 유지할까요?\n이미 유지하도록 적용했습니다.", False),
    ("어느 쪽으로 할까요?\n답이 없어 A로 진행했습니다.", False),
    # Done first, question last, or a plain note after the question: still a question.
    ("Applied the change.\nShould I also push it?", True),
    ("적용했습니다.\n다음으로 배포할까요?", True),
    ("배포할까요?\n테스트는 통과했습니다.", True),
    ("Should I use A?\nNote: B is also fine.", True),
    ("The approval flow is documented.", False),
]


class QuestionTests(unittest.TestCase):
    def test_classification(self):
        for text, expected in QUESTION_CASES:
            with self.subTest(text=text):
                self.assertEqual(ask_popup.is_question(text), expected)

    def test_chat_markdown_and_escaped_links(self):
        html = ask_md.to_html("| A | B |\n| -- | -- |\n| one | two |\n\n[open](https://example.com/a)\n\n<script>alert(1)</script>")
        self.assertIn("<table>", html)
        self.assertIn('data-open="https://example.com/a"', html)
        self.assertNotIn("<script>", html)


class ConfigTests(unittest.TestCase):
    def test_defaults_and_local_file(self):
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory, "test-settings.json")
            with patch.object(ask_config, "LOCAL", local), patch.object(ask_config, "HERE", local.parent):
                ask_config.save('{"WAIT_SEC": 200, "SKIP_FRONT": ["Code.exe"], "LANGUAGE": "ko"}')
                config, error = ask_config.load()
                self.assertIsNone(error)
                self.assertEqual(config["AWAY_SEC"], 180)
                self.assertEqual(config["SKIP_FRONT"], ["Code.exe"])
                self.assertEqual(config["LANGUAGE"], "ko")
                with self.assertRaises(ValueError):
                    ask_config.save('{"WAIT_SEC": 1501}')
                self.assertEqual(ask_config.load()[0], config)

    def test_settings_form_round_trip_and_refusals(self):
        import ask_settings
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory, "test-settings.json")
            local.write_text('{"WAIT_SEC": 1500, "LANGUAGE": "ko"}', encoding="utf-8")
            with patch.object(ask_config, "LOCAL", local), patch.object(ask_config, "HERE", local.parent):
                raw = ask_settings.to_form(ask_config.load()[0])
                # The window shows 1500 seconds as 25 minutes and a 0 as an unchecked switch.
                self.assertEqual((raw["WAIT_SEC"], raw["WAIT_SEC_unit"]), ("25", "m"))
                self.assertEqual((raw["IDLE_SKIP"], raw["IDLE_SKIP_unit"], raw["IDLE_SKIP_on"]), ("2", "m", True))
                raw.update(SKIP_FRONT='Code.exe\n\n orca \n"C:\\Apps\\ORCA.exe"', IDLE_SKIP_on=False,
                           FOCUS_APP="C:\\Program Files\\Orca\\Orca.exe")
                ask_config.save_values(ask_settings.from_form(raw, "ko"))
                saved = json.loads(local.read_text(encoding="utf-8"))
                # Keys already in the file stay even when equal to the defaults; app names in any form are stored one way.
                self.assertEqual(saved, {"WAIT_SEC": 1500, "LANGUAGE": "ko", "SKIP_FRONT": ["Code.exe", "orca.exe"],
                                         "IDLE_SKIP": 0, "FOCUS_APP": "Orca"})
                self.assertEqual(ask_settings.from_form(dict(raw, AWAY_SEC="90", AWAY_SEC_unit="s"), "en")["AWAY_SEC"], 90)
                # Older form values without switches or units are read as seconds.
                old_form = {k: v for k, v in raw.items() if not k.endswith(("_on", "_unit"))}
                self.assertEqual(ask_settings.from_form(dict(old_form, WAIT_SEC="200", IDLE_SKIP="0"), "en")["WAIT_SEC"], 200)
                for key, value in [("WAIT_SEC", "0"), ("WAIT_SEC", "26"), ("AWAY_SEC", "x"), ("SKIP_FRONT", "a|b"),
                                   ("FOCUS_APP", "a?b"), ("ATTACH_DIR", "a|b")]:
                    with self.subTest(key=key, value=value), self.assertRaises(ask_config.SettingError) as caught:
                        ask_settings.from_form(dict(raw, **{key: value}), "en")
                    self.assertEqual(caught.exception.key, key)
                with self.assertRaises(ask_config.SettingError):  # A switch that is on needs a time.
                    ask_settings.from_form(dict(raw, IDLE_SKIP_on=True, IDLE_SKIP="0"), "en")

    def test_hook_status_finds_other_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "settings.json")
            path.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
                {"type": "command", "command": 'python "C:/old copy/ask_popup.py" stop'}]}]}}), encoding="utf-8")
            self.assertEqual(manage_hooks.status(path)["others"], ["C:/old copy/ask_popup.py"])
            manage_hooks.update(path, install=True)
            state = manage_hooks.status(path)
            self.assertTrue(all(state["ours"].values()))
            # Installing moves the other copy's registration here instead of adding a second set.
            self.assertEqual(state["others"], [])
            stop = json.loads(path.read_text(encoding="utf-8"))["hooks"]["Stop"]
            self.assertEqual(len(stop), 1)

    def test_install_moves_other_copies_in_both_formats(self):
        other = {"keep": 7, "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "python C:/live/ask_popup.py stop", "timeout": 1600},
                                {"type": "command", "command": "notify"}]}],
            "PreToolUse": [{"matcher": "AskUserQuestion", "hooks": [
                {"type": "command", "command": "py", "args": ["D:/old/ask_popup.py", "pre"]}]},
                {"matcher": "Bash", "hooks": [{"type": "command", "command": "guard"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": 'python "C:/live/ask_popup.py" close'}]}]}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "settings.json")
            path.write_text(json.dumps(other), encoding="utf-8")
            for _ in range(3):
                manage_hooks.update(path, install=True)
                hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
                popup = [h for e in hooks.values() for g in e for h in g["hooks"] if manage_hooks.hook_path(h)]
                self.assertEqual(len(popup), 3)
                self.assertTrue(all(h["args"][0] == str(manage_hooks.SCRIPT) for h in popup))
                rest = sorted(h["command"] for e in hooks.values() for g in e for h in g["hooks"] if not manage_hooks.hook_path(h))
                self.assertEqual(rest, ["guard", "notify"])
            manage_hooks.update(path, install=False)
            self.assertEqual(manage_hooks.status(path)["others"], [])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["keep"], 7)


@unittest.skipUnless(os.name == "nt", "Windows session events")
class SessionTests(unittest.TestCase):
    def test_duplicate_sessions_app_reply_and_stale_pid(self):
        sid, other_sid = uuid4().hex, uuid4().hex
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            stale = temp / f"claude_ask_popup_{sid}.pid"
            stale.write_text(str(os.getpid()), encoding="ascii")
            env = dict(os.environ, TEMP=directory, TMP=directory, ASK_POPUP_LASTCALL=str(ask_config.LAST_CALL))
            with patch("popup_session.tempfile.gettempdir", return_value=directory):
                with PopupSession(sid) as first, PopupSession(other_sid) as other:
                    self.assertIsNotNone(first)
                    self.assertIsNotNone(other)
                    with PopupSession(sid) as duplicate:
                        self.assertIsNone(duplicate)
                    result = subprocess.run(
                        [sys.executable, str(ask_config.HERE / "ask_popup.py"), "close"],
                        input=json.dumps({"session_id": sid}), text=True, capture_output=True,
                        timeout=5, env=env,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(first.cancelled())
                    self.assertFalse(other.cancelled())
                    self.assertEqual(stale.read_text(encoding="ascii"), str(os.getpid()))
                with PopupSession(sid) as later:
                    self.assertFalse(later.cancelled())

    def test_hook_reply_contracts(self):
        config = json.loads(ask_config.DEFAULTS.read_text(encoding="utf-8"))
        session_id = uuid4().hex
        question = "Keep the source?"
        tool_input = {"questions": [{"question": question}], "other": True}
        data = {"tool_name": "AskUserQuestion", "tool_input": tool_input}
        output = io.StringIO()
        with patch.multiple(ask_popup, create=True, config=config, data=data, mode="pre"):
            with patch.object(ask_popup, "show", return_value={"answers": {question: "Yes"}}):
                with redirect_stdout(output):
                    self.assertEqual(ask_popup.handle(session_id), 0)
        reply = json.loads(output.getvalue())["hookSpecificOutput"]
        self.assertEqual(reply["permissionDecision"], "allow")
        self.assertEqual(reply["updatedInput"], tool_input | {"answers": {question: "Yes"}})

        output = io.StringIO()
        with patch.multiple(ask_popup, create=True, config=config,
                            data={"last_assistant_message": question}, mode="stop"):
            with patch.object(ask_popup, "show", return_value={"answer": "Yes\nKeep it."}):
                with redirect_stderr(output):
                    self.assertEqual(ask_popup.handle(session_id), 2)
        self.assertIn("> Popup reply:\n> Yes\n> Keep it.", output.getvalue())


class FakeWindow:
    """Stands in for the popup window process: stays open until killed, shows nothing."""
    returncode = None

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = 1

    def wait(self):
        return self.returncode


class BoardTests(unittest.TestCase):
    """BOARD_SYNC: an answer counts only for the question asked now (Iris review, round 4)."""

    def board(self, directory, session_id):
        board = Path(directory, "board_ask")
        return dict(BOARD=str(board), BQ=str(board / f"{session_id}.json"),
                    BA=str(board / f"{session_id}.answer.json"), BS=str(board / "sent" / f"{session_id}.json"),
                    LOG=str(Path(directory, "log.txt")))

    def test_stale_answers_are_ignored(self):
        config = json.loads(ask_config.DEFAULTS.read_text(encoding="utf-8")) | {"BOARD_SYNC": True}
        with tempfile.TemporaryDirectory() as directory:
            paths = self.board(directory, "s1")
            with patch.multiple(ask_popup, create=True, config=config, mode="pre",
                                data={"session_id": "s1", "cwd": ""}, **paths):
                answer = Path(paths["BA"])
                ask_popup.board_put({"mode": "questions", "questions": [{"question": "New?"}]}, True)
                qid = json.loads(Path(paths["BQ"]).read_text(encoding="utf-8"))["qid"]
                for stale in ({"answers": {"Old?": "yes"}}, {"qid": "other", "answers": {"New?": "yes"}},
                              {"answer": "text for a text question"}):
                    with self.subTest(stale=stale):
                        answer.write_text(json.dumps(stale), encoding="utf-8")
                        self.assertIsNone(ask_popup.board_answer())
                        self.assertFalse(answer.exists())  # A stale file is removed so it can't match later.
                answer.write_text(json.dumps({"answers": {"New?": "yes"}}), encoding="utf-8")
                os.utime(answer, (1, 1))  # Written before the question was asked.
                self.assertIsNone(ask_popup.board_answer())
                for good in ({"answers": {"New?": "yes"}}, {"qid": qid, "answers": {"New?": "yes"}}):
                    answer.write_text(json.dumps(good), encoding="utf-8")
                    self.assertEqual(ask_popup.board_answer()["answers"], {"New?": "yes"})
                ask_popup.board_put({"mode": "text", "text": "Next?"}, True)
                answer.write_text(json.dumps({"answers": {"New?": "late"}}), encoding="utf-8")
                self.assertIsNone(ask_popup.board_answer())
                answer.write_text(json.dumps({"answer": "ok"}), encoding="utf-8")
                self.assertEqual(ask_popup.board_answer(), {"answer": "ok"})

    def test_pre_hook_output_skips_a_late_answer_to_the_previous_question(self):
        """The real hook path: a late board answer for the earlier question arrives first and must not be used."""
        import threading
        config = json.loads(ask_config.DEFAULTS.read_text(encoding="utf-8")) | {"BOARD_SYNC": True}
        session_id = uuid4().hex
        tool_input = {"questions": [{"question": "Second question?", "options": [{"label": "B"}]}]}
        data = {"tool_name": "AskUserQuestion", "tool_input": tool_input, "session_id": session_id, "cwd": ""}
        with tempfile.TemporaryDirectory() as directory:
            paths = self.board(directory, session_id)

            def board_app():
                question = Path(paths["BQ"])
                deadline = time.monotonic() + 10
                while not question.exists():
                    if time.monotonic() > deadline:
                        return  # The hook never asked; the assertions below report it.
                    time.sleep(0.05)
                Path(paths["BA"]).write_text(json.dumps({"answers": {"First question?": "late A"}}), encoding="utf-8")
                time.sleep(0.6)  # The hook polls every 0.2 s, so it has seen and dropped the late answer by now.
                qid = json.loads(question.read_text(encoding="utf-8"))["qid"]
                Path(paths["BA"]).write_text(json.dumps({"qid": qid, "answers": {"Second question?": "B"}}), encoding="utf-8")

            output = io.StringIO()
            with patch.multiple(ask_popup, create=True, config=config, data=data, mode="pre", **paths), \
                    patch.object(ask_config, "LAST_CALL", Path(directory, "lastcall")), \
                    patch.object(ask_popup, "idle_sec", return_value=0), patch.object(ask_popup, "front_exe", return_value=""), \
                    patch.object(ask_popup.subprocess, "Popen", FakeWindow), redirect_stdout(output):
                worker = threading.Thread(target=board_app, daemon=True)
                worker.start()
                self.assertEqual(ask_popup.handle(session_id), 0)
                worker.join(15)
            reply = json.loads(output.getvalue())["hookSpecificOutput"]
            self.assertEqual(reply["updatedInput"]["answers"], {"Second question?": "B"})
            self.assertIn("board answer ignored: answers a different question", Path(paths["LOG"]).read_text(encoding="utf-8"))


class InstallTests(unittest.TestCase):
    def test_merge_idempotently_remove_ours_and_backup(self):
        with tempfile.TemporaryDirectory(prefix="Ask Popup ") as directory:
            path = Path(directory, "settings.json")
            original = ('{ "keep": 42, "hooks": { "SessionStart": [], "Stop": '
                        '[{"hooks": [{"type": "command", "command": "other"}]}] }}').encode()
            path.write_bytes(original)
            msg = manage_hooks.update(path, install=True)
            self.assertIn("Backup", msg)
            self.assertEqual(next(path.parent.glob("*.bak")).read_bytes(), original)
            settings = json.loads(path.read_bytes())
            self.assertEqual(settings["hooks"]["PreToolUse"][0]["matcher"], "AskUserQuestion")
            self.assertTrue(settings["hooks"]["Stop"][1]["hooks"][0]["asyncRewake"])
            self.assertEqual(manage_hooks.update(path, install=True), "No changes needed.")
            manage_hooks.update(path, install=False)
            self.assertEqual(json.loads(path.read_bytes()), json.loads(original))

    def test_status_counts_a_question_hook_only_where_it_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "settings.json")
            handler = {"type": "command", "command": sys.executable, "args": [str(manage_hooks.SCRIPT), "pre"]}
            for matcher, runs in (("Bash", False), ("[", False), ("AskUserQuestion", True), ("Bash|AskUserQuestion", True), ("^(?<tool>AskUser.*)$", True),
                                  ("Bash, AskUserQuestion", True), ("AskUser", False), ("^AskUser", True),
                                  ("*", True), ("", True), (None, True)):
                group = {"hooks": [handler]} | ({} if matcher is None else {"matcher": matcher})
                path.write_text(json.dumps({"hooks": {"PreToolUse": [group]}}), encoding="utf-8")
                state = manage_hooks.status(path)
                self.assertEqual((state["ours"]["PreToolUse"], state["others"]), (runs, []), matcher)

    def test_removes_only_same_copy_of_legacy_hook(self):
        same = {"type": "command", "command": f'python "{manage_hooks.SCRIPT}" stop'}
        other = {"type": "command", "command": 'python "C:/another/ask_popup.py" stop'}
        settings = {"hooks": {"Stop": [{"matcher": "*", "hooks": [same, other]}]}}
        manage_hooks.merge(settings, install=False)
        self.assertEqual(settings["hooks"]["Stop"], [{"matcher": "*", "hooks": [other]}])


if __name__ == "__main__":
    unittest.main()
