# Ask Popup (question popup for Claude Code)

[한국어](README.ko.md)

I use several Claude Code sessions at once through Orca. You hand a task to an AI, wait a long while, switch back to the Orca tab, and find it asked a confirmation question at the very start and never began the work. Has that happened to you?

Ask Popup shows a popup on the side of your screen when Claude Code asks you something. It doesn't steal focus while you're typing in another program. You can answer right in the popup: Ctrl+Enter sends and Esc closes it. It shows which project is asking, and it supports multiple-choice questions and image attachments.

It's built on Claude Code hooks, so it isn't Orca-only. If you use another tool, set which app suppresses the popup and which app the "Answer in the app" button brings forward to match your setup.

![Multiple-choice popup (Korean UI)](images/choices-ko.jpg)

![Popup for a reply that ends in a question, with a table (Korean UI)](images/text-ko.jpg)

The screenshots show the Korean UI. The default language is English.

## What it does

- **Multiple-choice questions** (AskUserQuestion): shows the options with their descriptions and a free-text box, and hands your choice back to Claude.
- **Replies that end in a question**: when Claude's reply ends with a question, the popup shows the reply, tables and lists included, with an answer box. Only the last 3,000 characters are shown. Detecting a question relies on Korean and English punctuation and request phrasing, so it can miss one or pop up when it shouldn't.
- **Answer in the app**: closes the popup and brings the app you configured to the front. It does not forward your answer; you reply in Claude Code as usual.
- If you answer in Claude Code first, the open popup closes.
- With no keyboard or mouse input, a multiple-choice popup is skipped (default 120 s) or closed (default 180 s).
- A second popup for the same session is blocked; questions from different sessions each get their own window.
- If WebView2 isn't available, a Windows Forms window is used instead.

## Setup

You need Windows, Python 3.10 or later, Windows PowerShell 5.1, and a Claude Code version whose command hooks support `args` and `asyncRewake`. Put this folder somewhere permanent and run in PowerShell:

```powershell
python .\manage_hooks.py check      # check WebView2
python .\manage_hooks.py install    # register the hooks (backs up your settings, keeps other hooks)
python .\ask_popup.py settings      # settings window: language, timings, apps
```

Restart Claude Code afterwards. To remove the hooks, run `python .\manage_hooks.py uninstall`. [USAGE.md](USAGE.md) has the WebView2 files, every setting, and example settings for Orca, Windows Terminal and VS Code.

The UI is in English by default; set `LANGUAGE` to `ko` for Korean. Settings are saved to `ask-popup.local.json`, so you never edit the source.

## What I've checked

- Headless automated tests: hook input and output, saving and rejecting settings, installing and removing hooks while keeping other hooks, duplicate and concurrent popups, closing when answered elsewhere, WebView2 loading and the Windows Forms fallback, and 22 Korean and English sample sentences for question detection. Run them with `python -m unittest discover -s ask-popup -v`.
- On a real desktop (Windows 11, three monitors at 175% and 200% scaling): the popup doesn't take focus while you're typing in another app, keyboard input works after you click it, Ctrl+Enter and Esc work, Korean IME composition works, multi-select works, and a long table stays scrollable and usable after dragging the window to another monitor.
- In Orca, with two Claude Code sessions running at once: an answer picked in the popup and an answer typed first in the original session each reached the right session.
- Not yet tested end to end: pasting an image from the real clipboard with Ctrl+V and sending it (the paste handler and saving the file were checked separately).
- The Claude Code version I tested with is 2.1.334.

To turn it off, create an empty `ask_popup.off` file in this folder; no new popups appear. Logs are in `%TEMP%\claude_ask_popup.log`.
