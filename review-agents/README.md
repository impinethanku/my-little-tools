# Review Agents

[한국어](README.ko.md)

A set of Claude Code subagents I use to review writing, comics, UI, data and more. Each is a separate Claude with one point of view: it receives only the finished work, not the reasoning of the session that produced it, and reviews that. All of them only give opinions; their instructions say not to edit the original files.

| File | Reviewer | Tools it can use |
|---|---|---|
| `blog-tech-savvy.md` | Blog reader who knows tech (20s): context, flow, shallow explanations | open and search files |
| `blog-noob-genz.md` | Blog reader who doesn't know tech (20s): confusing terms, sentences that don't parse | open and search files |
| `comic-script-reviewer.md` | Comic dialogue reviewer: would a person really say this, does it follow the previous panel | open, search, write files |
| `fact-checker.md` | Fact checker: checks dates and numbers against official sources | files, web search |
| `comic-art-reviewer.md` | Comic art reviewer: lettering, speech bubbles, composition | open, search, write files |
| `screen-designer.md` | Screen designer: alignment, line breaks, overflow and pointless decoration in screenshots | open and search files |
| `app-first-user.md` | First-time user: walks through a web tool's screens and finds where they get stuck | open and search files |
| `repo-public-checker.md` | Public repo checker: personal info, secret keys and mismatched numbers before you publish | files, read-only commands |
| `voc-reviewer.md` | VOC reviewer: re-checks AI-assigned classification labels against the criteria document | open files |

## How to use

1. Copy the md files you want into `~/.claude/agents/` (on Windows `%USERPROFILE%\.claude\agents\`, for all projects) or a project's `.claude/agents/`.
2. Restart Claude Code; they should show up in `/agents`.
3. Ask in plain words ("review this blog post", "fact-check this") or call an agent by name.

`tools` at the top of each file lists the tools it may use, and `model` the model it runs on (`opus`, `sonnet`, `haiku`). Change them to suit you. The instructions are written in Korean and the agents answer in Korean.

## Good to know

- No file depends on other tools, skills or scripts. File paths are given by whoever calls the agent, so there are no paths to edit.
- What to pass in: the two blog agents take a post's file path; `app-first-user` and `screen-designer` take screenshot paths; the `comic-*` agents take the dialogue list and comic image paths; `voc-reviewer` takes the classification criteria document and the first-pass classification file; `repo-public-checker` takes the path of the repository to inspect.
- `comic-art-reviewer`, `comic-script-reviewer` and `voc-reviewer` were made for Korean comics and game-feedback work, so you need to rewrite their instructions to use them for anything else.
- `app-first-user`, `comic-art-reviewer` and `screen-designer` are set to `opus` and read images, which costs more. Change `model` to bring it down.
- The three files with `Write` (`comic-*`, `fact-checker`) say in their instructions not to edit your files, but the tool permission itself allows writing. Remove `Write` from `tools` if you don't need it. Likewise, `repo-public-checker` is only told not to run commands that change anything; `Bash` isn't restricted.
- I haven't checked in this repository that a copied file appears in Claude Code's `/agents` list.
