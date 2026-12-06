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
- **Replies that end in a question**: when Claude's reply ends with a question, the popup shows the reply, tables and lists included, with an answer box. Only the last 3,000 characters are shown. Whether a reply is a question is decided by Korean and English regular expressions on its last three lines (a question mark, or request phrasing such as "Should I keep..." or "Please confirm"). It isn't perfect: it can miss a question or pop up for a reply that isn't one. A question followed by a line saying it was already handled doesn't open a popup. Multiple-choice questions skip this check.
- **Answer in the app**: closes the popup and brings the app you configured to the front. It does not forward your answer; you reply in Claude Code as usual.
- If you answer in Claude Code first, only that session's popup closes.
- With no keyboard or mouse input, a multiple-choice popup is skipped (default 120 s) or closed (default 180 s).
- Each session gets its own window. A question that arrives while the same session's popup is open doesn't open a second one.
- If WebView2 isn't available, a Windows Forms window is used instead.

## Setup

You need Windows, Python 3.10 or later, Windows PowerShell 5.1, and a Claude Code version whose command hooks support `args` and `asyncRewake`. Put this folder somewhere permanent.

Double-click `settings.cmd` (or run `python .\ask_popup.py settings`). The top of the window shows the next step. If the hooks aren't registered yet, choose **Install hooks** and reopen Claude Code. After one exchange with Claude Code, the Live check line shows when Claude Code last ran this folder's hooks. The time updates when any of the three hooks runs; it doesn't mean a popup appeared. A run from before the hooks were last installed or removed only shows as history.

![Settings window](images/settings-en.jpg)

- **Registration and live check**: whether the hooks are in the settings file, and separately whether Claude Code has actually run them. **Preview popup** only shows the popup and the "Answer in the app" button; nothing is sent to Claude. If Ask Popup from another folder is registered, **Move to this folder** switches that registration here so you never get two popups.
- **"Answer in the app" button**: the app it brings forward. Pick a running app or a program file, or type the name. Answers reach the Claude Code session that asked whatever this is set to.
- **When not to show a popup**: apps in front (Orca, orca.exe or a full path all work; the program file name is saved), working folders (any path that contains the text you type, ignoring case; Add folder skips that folder and its subfolders), and while you're away (multiple-choice questions only).
- **Timing**: an on/off switch and a separate time in seconds or minutes (up to 25 minutes).
- **Advanced settings**: hook count, settings file location, install again and remove (other hooks are kept and the file is backed up first), image folder, board sync.

If you save invalid values, every one of them is marked and the window takes you to the first. The footer shows how many values changed, and saved values apply from the next question. Settings are saved to `ask-popup.local.json`, so you never edit the source or JSON. The UI is in English by default.

From PowerShell you can also run `python .\manage_hooks.py check`, `install` and `uninstall`. [USAGE.md](USAGE.md) has the WebView2 files, every setting, and example settings for Orca, Windows Terminal and VS Code.

## What I've checked

- Settings window, on temporary copies: saving and keeping values after a restart, refusing invalid numbers, app names and folders, changing the image folder (a pasted test image was saved to the new folder), keeping every value of an existing settings file, and installing 10 times and removing 5 times without duplicate hooks or touching other hooks. Korean and English, WebView2 and Windows Forms, at 175%, 200% and 150% display scaling and laid out at 100% (run at 96 DPI).
- Headless automated tests: hook input and output, saving and rejecting settings, installing and removing hooks while keeping other hooks, duplicate and concurrent popups, closing when answered elsewhere, WebView2 loading and the Windows Forms fallback, 37 Korean and English sample sentences for question detection (including approval requests that end with a period and questions already settled later in the same message), and board answers that arrive late for an earlier question. Run them with `python -m unittest discover -s ask-popup -v`.
- On a real desktop (Windows 11, three monitors at 175% and 200% scaling): the popup doesn't take focus while you're typing in another app, keyboard input works after you click it, Ctrl+Enter and Esc work, Korean IME composition works, multi-select works, and a long table stays scrollable and usable after dragging the window to another monitor.
- In Orca, with two Claude Code sessions running at once: an answer picked in the popup and an answer typed first in the original session each reached the right session.
- Not yet tested end to end: pasting an image from the real clipboard with Ctrl+V and sending it (the paste handler and saving the file were checked separately).
- The Claude Code version I tested with is 2.1.334.

To turn it off, create an empty `ask_popup.off` file in this folder; no new popups appear. Logs are in `%TEMP%\claude_ask_popup.log`.
