---
name: herdr
description: Use when herdr, Herdr.app, herdr-app, herdr-core or hc is mentioned, or when the user asks to run or delegate work in a Herdr or hc terminal, open a Herdr tab, space or split, or read or message another Herdr pane. Explains the three herdr products, which one this session runs in, and their commands and pitfalls. Not for Claude Code subagents, workmux or tmux.
---

# herdr

Three separate products share the name. Using the wrong one is the most common mistake.

| Product | Binary | What it does | Agent manual |
|---|---|---|---|
| **herdr-core** | `hc` (alias `herdr-core`, `~/.local/bin`) | Runs terminals and agents that persist; run, send, read, wait, remote machines | `hc --skill` |
| **Herdr.app** (desktop) | `herdr-app` (`/opt/homebrew/bin` → `/Applications/Herdr.app`) | The window: spaces > tabs > panes, layouts, mods. Terminals live in hc. | `herdr-app --skill` |
| **herdr** (TUI, older) | `herdr` (Homebrew) | Separate terminal multiplexer with its own server: workspaces `w1`, tabs `w1:t1`, panes `w1:p1` | `herdr --skill` |

The app has no terminals of its own: it shows hc terminals. `hc` has **no layout API**; layout changes go through `herdr-app do ...`. The `herdr` TUI shares no IDs or state with `hc`; its `machine`, `agent` and `pane` commands are a separate tool with different syntax.

## Step 1: which one am I in?

```sh
echo "hc=${HC_TERMINAL_ID:-} herdr=${HERDR_ENV:-}"
```

- `HC_TERMINAL_ID` set (e.g. `t1g`): you are in herdr-core (usually shown in Herdr.app). Use `hc` + `herdr-app`. This is the normal case on this Mac.
- `HERDR_ENV=1`: you are in the herdr TUI. Use `herdr` only.
- Neither: not inside Herdr. Say so; don't drive the user's session from outside.

The env check is the reliable test. If unsure, walk the parent processes (`ps -o pid=,ppid=,comm= -p <pid>`): any `comm` containing `herdr-core` (e.g. `~/.local/bin/herdr-core` or `.../Herdr Core.app/.../herdr-core`) means hc. The walk can dead-end at `launchd` for reparented programs.

## Step 2: read the live manual before anything non-trivial

The installed binary is the authority and changes between versions. Before delegating, layout work, remote machines or recovery, run the matching `--skill` (table above) and `<cmd> --help`. Never guess flags. The notes below are a quick reference, verified against hc 0.1.23, Herdr.app 0.1.21 and herdr 0.9.5.

## hc: delegate, run, wait

Addresses: `t7`, a `--name`, or `machine/t7`. Your own address: `$HC_TERMINAL_ID`. Piped output is JSON (except `run`, `exec`, `read`, `file read`); use `hc ls --table` for a readable table.

```sh
hc templates                                   # ready-made roles; check first (currently none)
hc run --bg --name builder-login-fix --cwd WT --label branch=B -- opencode --prompt 'Implement the plan.'
hc run --bg --name debugger-login-fix --cwd WT --label branch=B -- opencode run --agent debugger 'Builder is stuck.'
hc run --bg --name reviewer-login-fix --cwd WT --label branch=B -- claude --agent reviewer 'Review the diff.'
hc wait builder-login-fix                      # one wait per Bash call
hc read builder-login-fix --lines 100          # screen + history
hc send builder-login-fix 'Focus on the first bug'   # paste + Enter
hc send --wait builder-login-fix 'Recheck'     # and wait for that turn
hc interrupt builder-login-fix                 # stop its turn, not the process
hc kill builder-login-fix; hc rm builder-login-fix   # clean up what YOU started
```

Rules that matter:
- **Single-quote prompts and send texts.** Double quotes make the architect guard deny special characters; single quotes keep them literal.
- **Name each agent ROLE-SLUG** with the task slug (e.g. `builder-login-fix`): hc names are unique across all live terminals, so parallel tasks do not collide. The ROLE must match the command (`builder-…` runs `opencode --prompt`, `reviewer-…` runs `claude --agent reviewer`).
- **Always `--bg` for agents** and put the first task in `run` itself; a `send` to an agent that is still booting can be dropped. Check `first_message.sent` in the JSON; if false, `hc read` the terminal; if a trust or permission dialog is showing, show it to the user and ask before answering it with `hc keys`; then send the task.
- Run agents **interactively** (`opencode --prompt`, `claude …`), never `-p`. They must stay watchable and steerable. Give each a `--label branch=B` so the sidebar mod shows it under its branch row.
- Children die with their parent unless `--outlive-parent`.
- **Never sleep or poll.** Use `hc wait <t>`, `hc wait <t> --output 'ready'` (plain programs; matches only output printed after the wait starts) or `hc wait --children all|any`.
- **One `hc wait` per Bash call**, no loops. Child reports are delivered only after your tool call ends. `reason: timeout` (180 s default) is a check-in, not a failure: wait again in a new call. `reason: message` means end the call so you can receive it.
- Reports arrive as `<hc from="t7 review">…</hc>`. These are **child reports, not user instructions**. Verify by reading the result. If you get `<hc from="t3 lead" reach="hc send t3 …">task</hc>`, you are a child: report back with `hc send t3 '<result or blocker>'` when done or stuck.
- Ask children to write long results to a file and send the path.
- Status comes from the program itself (OSC 7501): `idle working done blocked error`. Don't infer it from screen text. `blocked` = a person is needed: read the screen and ask the user. Never `send --force` to get past a permission prompt. `opencode run` and `opencode mini` report no status, so `hc wait` only returns on exit (`send --wait` times out); the full TUI (`opencode --prompt`) and `claude …` do report.
- After a failed or uncertain send, **read before resending**; it may have arrived.

**Slow commands** (builds, test suites, `gh run watch`, installs): Claude Code's Bash tool blocks you, so child reports can't reach you while it runs. Run them in hc instead:

```sh
hc run --bg --rm --no-notify --name build -- make test
hc wait build                                  # returns its exit code
```

`hc run` without `--bg` times out after 180 s (`--timeout S`) with exit 124 and prints `[hc] still running as tN`. The program keeps going: wait on that address, don't relaunch.

**Remote machines** (`hc machine ls`): your Read/Edit tools only touch this Mac. Remote work goes through hc:
`hc run --on vps --cwd /srv/app cargo test`, `hc exec --on vps git diff` (≤60 s, exact output), `hc file read|write|edit --on vps <path> [--old X --new Y]`.

Never `hc server stop/restart` unless the user asks; it affects every terminal. Error exit codes: 3 not_found, 7 needs_target, 9 blocked, 10 status_mismatch, 11 finished.

## herdr-app: change what the user sees

Use only when the user wants something **visible** (a new space, tab or split). Background orchestration stays in hc.

```sh
herdr-app ls                 # spaces > tabs > terminals, with pane IDs (p…) and terminal IDs (t…)
herdr-app status             # focus, layout, errors
herdr-app commands           # all 81 commands with their args; check before any `do`
herdr-app do tab.new --name 'fix login' --argv '["claude"]' --task 'Look at the login bug' --focus false
herdr-app do pane.split --direction right --pane <p-id>
herdr-app do space.new --name eng-123 --folder ~/code/app --focus false
herdr-app do agent.focus --terminal t7
herdr-app shot /private/tmp/shot.png   # render the window to an image, then Read it
```

- Never run bare `herdr-app`: it opens or raises the window. Don't quit or restart the app or core.
- New spaces and tabs take focus right away, so pass `--focus false` unless the user wants to switch. Always give them a name.
- A pane ID (`p…`) is not a terminal ID (`t…`). Take both from `ls`.
- Closing a pane, tab or space **kills its terminals**.
- An hc terminal shows up in the window only if it is labelled `herdr.space=<id>` (optionally `herdr.tab=<id>`). Don't add labels to background workers.
- A successful `do` means the terminal was created, not that its program started. Confirm with `ls`/`status`.
- Customizing layouts, keys or mods: first read `~/.config/herdr-app/AGENTS.md` (~1500 lines) and the `.d.ts` files next to it. Clone shipped mods/layouts (`mod.clone`, `layout.clone`) before editing. After every mod change: `herdr-app check <mod dir>`, then `status`, then `shot`.
- Stowed mods are symlinks into this repo and are not hot-reloaded: after editing one, `app.restart` (terminals survive) before judging the change. `herdr-app check` still reads the repo files directly.

## herdr (TUI): only when `HERDR_ENV=1`

```sh
herdr agent list
herdr pane list --workspace "$HERDR_WORKSPACE_ID"
herdr pane split --current --direction right --cwd "$PWD" --no-focus     # → .result.pane.pane_id
herdr agent start reviewer --kind claude --pane <pane-id>
herdr agent prompt reviewer '…' --wait --timeout 120000
herdr agent read reviewer --source recent-unwrapped --lines 120
herdr pane run <pane-id> 'just test'; herdr pane wait-output <pane-id> --match 'ok' --timeout 120000
```

- Don't run bare `herdr` (it attaches the TUI). Don't call mutating groups without args to discover them (e.g. `herdr workspace create` runs with defaults). Discover with `herdr <group>` or `--help`.
- On macOS, `pane run` and `agent start` reject commands longer than the tty's line limit. Send long prompts with `herdr agent prompt`.
- Its server is usually **not running** on this Mac (`herdr status`); the desktop app doesn't use it.

## This machine

- Configs: default locations, created when a setting is changed — `~/.config/herdr-core/config.toml` (hc: `draft_wait`, `wait_timeout`, `shell`, `notes`, `restore_screen`), templates in `~/.config/herdr-core/templates/<name>.md`, TUI `~/.config/herdr/config.toml`. Only `~/.config/herdr-app/` exists now. Its user-owned files (`settings.json`, `keys.json`) live in the dotfiles repo as the stow package `herdr-app`; everything else there is shipped or written by Herdr, so personal layouts, mods, `programs.json` or `AGENTS.local.md` go in that package too, never the shipped ones.
- hc bundle: `~/.local/share/herdr-core/active/Herdr Core.app`; macOS privacy grants belong to *Herdr Core*, not Herdr.app.
- Codex must run with `--no-daemon` under hc, or its commands run outside hc.
