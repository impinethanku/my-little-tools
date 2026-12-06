# Ask Popup setup

Use Windows, Python 3.10 or later, Windows PowerShell 5.1, and a version of Claude Code that supports command hook arguments and `asyncRewake`. Keep this folder in a stable location. Open PowerShell in the folder and run:

```powershell
python .\manage_hooks.py check
python .\manage_hooks.py install
python .\ask_popup.py settings
```

Restart Claude Code after installation. The installer registers `PreToolUse` for `AskUserQuestion`, an asynchronous `Stop` hook for text questions, and `UserPromptSubmit` to close the active popup when you answer in Claude Code. It keeps other hooks and saves a backup beside the settings file when it writes a change.

To remove registrations for this copy, run `python .\manage_hooks.py uninstall` from the same folder. To try installation or removal with a temporary settings file, add `--settings PATH`. When switching from another copy, remove that copy's registrations before adding the new ones.

## WebView2

Without WebView2, the app opens a Windows Forms fallback. For the WebView2 interface, install the Evergreen Runtime and extract the following files from the Microsoft.Web.WebView2 NuGet package into a `wv2` folder here:

- `lib/net462/Microsoft.Web.WebView2.Core.dll`
- `lib/net462/Microsoft.Web.WebView2.WinForms.dll`
- `runtimes/win-x64/native/WebView2Loader.dll` for x64 PowerShell. Pick the loader matching the host PowerShell architecture.

Run `python .\manage_hooks.py check` to verify the assemblies and browser version. The runtime can still fail when starting the UI. In that case Ask Popup tries Windows Forms. [Microsoft.Web.WebView2 package](https://www.nuget.org/packages/Microsoft.Web.WebView2/), [Microsoft WebView2 downloads](https://developer.microsoft.com/microsoft-edge/webview2/).

## Preferences

`python .\ask_popup.py settings` opens the existing popup editor. Edit the values and choose **Save** to write `ask-popup.local.json` in this folder. You can also put any of the JSON examples below in that file and edit it directly. Each new popup picks up the saved values. `ask-popup.defaults.json` documents the defaults.

| Setting | Default | Behavior |
| --- | --- | --- |
| `WAIT_SEC` | `1500` | Maximum open time in seconds, from 1 to 1500. |
| `IDLE_SKIP` | `120` | Skip a multiple-choice popup if the keyboard and mouse have been idle for this many seconds. Use 0 to disable. |
| `AWAY_SEC` | `180` | Close an open multiple-choice popup after this many idle seconds. Use 0 to disable. |
| `SKIP_FRONT` | `[]` | Executable names with the `.exe` suffix. Skip the popup while any listed app is in the foreground. |
| `FOCUS_APP` | `""` | Process to bring forward when you choose **Answer in the app**. An empty string closes the popup. |
| `SKIP_CWD` | `[]` | Skip questions from working directories containing any listed substring. |
| `ATTACH_DIR` | `~/.claude/ask_popup_attachments` | Folder for pasted images. The reply includes their file paths. Relative paths are based on this folder. |
| `LANGUAGE` | `"en"` | Use `"en"` for English or `"ko"` for Korean. Question and option text comes from Claude. |
| `BOARD_SYNC` | `false` | Enable file exchange only if you already use a compatible board. Standard Claude Code hook answers work with the default. |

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

Click the popup before typing, use Ctrl+Enter to submit, and use Esc to close. In WebView2, HTTP(S) links and recognized absolute local paths can open after a click. Very long text questions show up to the last 3,000 characters. The plain-text question detector uses Korean and English heuristics. The `AskUserQuestion` tool supplies its own structured input.

To temporarily turn off new popups, create an empty `ask_popup.off` file in this folder. Runtime logs are in `%TEMP%\claude_ask_popup.log`.

Run the headless unit checks with `python -m unittest discover -s ask-popup -v` from the repository root.
