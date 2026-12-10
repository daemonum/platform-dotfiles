# Lessons

- OpenCode: `OPENCODE_CONFIG_CONTENT` (e.g. per-pane default_agent) is ignored by the shared background service; it only applies with `opencode --standalone`.
- OpenCode TUI has no `--agent` flag (only `opencode run` does); select the agent via `OPENCODE_CONFIG_CONTENT={"default_agent":"..."}` + `--standalone`.
- Global git hooks do nothing until `core.hooksPath` is set AND the hook files are executable (`chmod +x`); hooksPath also disables repo-local `.git/hooks` unless the global hook chains to them.
- `claude --append-system-prompt-file` is not a listed CLI option; use `--append-system-prompt "$(<file)"`.
- macOS herdr `pane run` and `agent start` reject commands longer than the tty canonical line limit; send long prompts with `herdr agent prompt`, not `pane run`.
- Herdr.app (desktop) runs its terminals on `herdr-core`/`hc`, which has no tab/space/split API; layout goes through `herdr-app do …`. The `herdr` CLI is a separate TUI product with its own server. Check `$HC_TERMINAL_ID` vs `$HERDR_ENV` before assuming which one a session runs in (full guide: the `herdr` skill).
- `workmux setup` refuses to run without an interactive TTY; install the OpenCode status plugin manually from the matching release tag (`resources/opencode/v2/workmux-status/`).
- `workmux add -p` injects the prompt into EVERY pane running an agent; with builder+debugger in one window, send tasks per pane with `workmux send <%pane-id>`.
- workmux `send --wait` fails with `agent_status_unknown` on a fresh OpenCode (no status until its first turn); send a warm-up without `--wait` first. `workmux wait` is per worktree, not per pane.
- workmux merge merges locally only, into the branch checked out in the main worktree, and with no argument merges the current branch; ship via a pushed branch + PR instead.
- OpenCode's background service caches agent profiles: after adding/changing `agents/*.md`, run `opencode reload` or `opencode run --agent <new>` fails with "Agent not found".
- OpenCode V2 still accepts V1 agent frontmatter (`permission:` + `bash:` map) and converts it in order (last match wins); verify with `opencode debug agents`. `ask` has no one to answer under `opencode run`, so unattended agents need explicit allow/deny.
- zsh: quoting several fzf-tab `fzf-flags` as one string (`'--height=60% --border'`) passes ONE invalid flag; fzf exits instantly and Tab just prints a blank line. Give each flag as its own word.
- zsh: Homebrew completions (`/opt/homebrew/share/zsh/site-functions`) are not on macOS `/bin/zsh`'s fpath; add it before `compinit` or kubectl/helm/etc. fall back to file completion.
- Herdr.app does not hot-reload a mod folder that is a stow symlink; editing a stowed mod needs `app.restart` (command palette Restart, terminals survive) before the change shows.
- `opencode run` and `opencode mini` emit no OSC 7501 status under hc, so `hc wait` only returns on exit and `send --wait` times out; use the full TUI (`opencode --prompt`) when status is needed.
