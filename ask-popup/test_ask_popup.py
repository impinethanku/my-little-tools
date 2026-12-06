import json
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import ask_config
import ask_md
import ask_popup
import manage_hooks
from popup_session import PopupSession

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


@unittest.skipUnless(os.name == "nt", "Windows session events")
class SessionTests(unittest.TestCase):
    def test_duplicate_sessions_app_reply_and_stale_pid(self):
        sid, other_sid = uuid4().hex, uuid4().hex
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            stale = temp / f"claude_ask_popup_{sid}.pid"
            stale.write_text(str(os.getpid()), encoding="ascii")
            env = dict(os.environ, TEMP=directory, TMP=directory)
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

    def test_removes_only_same_copy_of_legacy_hook(self):
        same = {"type": "command", "command": f'python "{manage_hooks.SCRIPT}" stop'}
        other = {"type": "command", "command": 'python "C:/another/ask_popup.py" stop'}
        settings = {"hooks": {"Stop": [{"matcher": "*", "hooks": [same, other]}]}}
        manage_hooks.merge(settings, install=False)
        self.assertEqual(settings["hooks"]["Stop"], [{"matcher": "*", "hooks": [other]}])


if __name__ == "__main__":
    unittest.main()
