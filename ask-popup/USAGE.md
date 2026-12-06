# Ask Popup setup

Use Windows, Python 3.10 or later, Windows PowerShell 5.1, and a version of Claude Code that supports command hook arguments and `asyncRewake`. Keep this folder in a stable location. Open PowerShell in the folder and run:

```powershell
.\settings.cmd
```

The settings window shows whether the hooks are registered and, separately, when Claude Code last ran them. **Install hooks** and **Preview popup** are at the top; **Install again** and **Remove hooks** are under **Advanced settings**. The same actions are available from PowerShell:

```powershell
python .\manage_hooks.py check      # WebView2 and hook status
python .\manage_hooks.py install
python .\manage_hooks.py uninstall
```

Restart Claude Code after installation. The installer registers `PreToolUse` for `AskUserQuestion`, an asynchronous `Stop` hook for text questions, and `UserPromptSubmit` to close the active popup when you answer in Claude Code. It keeps other hooks and saves a backup beside the settings file when it writes a change.

To remove registrations for this copy, use **Remove hooks** or run `python .\manage_hooks.py uninstall` from the same folder. To try installation or removal with a temporary settings file, add `--settings PATH`, or open the window with `python .\ask_popup.py settings PATH`. The settings window and `check` show the path of any other registered copy, and the install button reads **Move to this folder**. If another copy of Ask Popup is registered (for example, after moving this folder), installing moves those registrations to this copy so each question opens one popup. Removing deletes only this copy's registrations and tells you if another copy is still registered.

## WebView2

Without WebView2, the app opens a Windows Forms fallback. For the WebView2 interface, install the Evergreen Runtime and extract the following files from the Microsoft.Web.WebView2 NuGet package into a `wv2` folder here:

- `lib/net462/Microsoft.Web.WebView2.Core.dll`
- `lib/net462/Microsoft.Web.WebView2.WinForms.dll`
- `runtimes/win-x64/native/WebView2Loader.dll` for x64 PowerShell. Pick the loader matching the host PowerShell architecture.

Run `python .\manage_hooks.py check` to verify the assemblies and browser version. The runtime can still fail when starting the UI. In that case Ask Popup tries Windows Forms. [Microsoft.Web.WebView2 package](https://www.nuget.org/packages/Microsoft.Web.WebView2/), [Microsoft WebView2 downloads](https://developer.microsoft.com/microsoft-edge/webview2/).

## Preferences

`settings.cmd` opens a form with a plain name and a short description for each value. Invalid values are marked and not saved. **Save** writes `ask-popup.local.json` in this folder, keeping the keys already in it. **Preview popup** opens a popup with the values typed in the form, even before saving; it doesn't send anything to Claude. App fields accept Orca, orca.exe or a full program path and store the form each setting needs. Times are entered in seconds or minutes; a switch that is off saves 0. You can also put any of the JSON examples below in that file. Each new popup picks up the saved values. `ask-popup.defaults.json` documents the defaults. **Pause new popups** creates or removes `ask_popup.off`.

| Setting | Default | Behavior |
| --- | --- | --- |
| `WAIT_SEC` | `1500` | Maximum open time in seconds, from 1 to 1500. |
| `IDLE_SKIP` | `120` | Skip a multiple-choice popup if the keyboard and mouse have been idle for this many seconds. Use 0 to disable. |
| `AWAY_SEC` | `180` | Close an open multiple-choice popup after this many idle seconds. Use 0 to disable. |
| `SKIP_FRONT` | `[]` | Executable names with the `.exe` suffix. Skip the popup while any listed app is in the foreground. |
| `FOCUS_APP` | `""` | Process to bring forward when you choose **Answer in the app**. An empty string closes the popup. |
| `SKIP_CWD` | `[]` | Skip questions from working directories containing any listed substring, ignoring case. |
| `ATTACH_DIR` | `~/.claude/ask_popup_attachments` | Folder for pasted images. The reply includes their file paths. Relative paths are based on this folder. |
| `LANGUAGE` | `"en"` | Use `"en"` for English or `"ko"` for Korean. Question and option text comes from Claude. |
| `BOARD_SYNC` | `false` | Enable file exchange only if you already use a compatible board. Standard Claude Code hook answers work with the default. Each question file has a `qid`; a board should copy it into its answer file. Answers with a different `qid`, written before the question, or keyed to other questions are ignored. |

### Orca

```json
{"SKIP_FRONT": ["orca.exe"], "FOCUS_APP": "Orca"}
```

This suppresses the popup when Orca is already in front. Orca sessions with existing CLI session information can also switch to their terminal or Git workspace after the button is clicked. Folder workspaces may need to be selected in Orca.

### Windows Terminal

```json
{"FOCUS_APP": "WindowsTerminal"}
```

This brings Windows Terminal forward. Choose the relevant tab within the app. To suppress the popup while Terminal is in front, add `"SKIP_FRONT": ["WindowsTerminal.exe"]`.

### VS Code

```json
{"FOCUS_APP": "Code", "SKIP_FRONT": ["Code.exe"]}
```

Use the actual executable name if you run a different build. This setup is for Claude Code sessions that use the installed hooks, such as Claude Code in the integrated terminal.

Click the popup before typing, use Ctrl+Enter to submit, and use Esc to close. In WebView2, HTTP(S) links and recognized absolute local paths can open after a click. Very long text questions show up to the last 3,000 characters. The plain-text question detector runs Korean and English regular expressions on the last three lines of the reply. It can miss a question or show a popup for a reply that isn't one, and it skips a question followed by a line saying it was already handled. The `AskUserQuestion` tool supplies its own structured input and doesn't go through this check.

Each Claude Code session has its own popup. While a session's popup is open, a new question from the same session doesn't open another one. Answering in Claude Code closes only that session's popup.

The last-run time in the settings window comes from `ask-popup.lastcall`, which any of the three hooks writes when it runs, even if no popup is shown. A run from before the last install or removal counts only as history.

To temporarily turn off new popups, create an empty `ask_popup.off` file in this folder. Runtime logs are in `%TEMP%\claude_ask_popup.log`.

Run the headless unit checks with `python -m unittest discover -s ask-popup -v` from the repository root.
