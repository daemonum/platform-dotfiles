# Lessons

- OpenCode: `OPENCODE_CONFIG_CONTENT` (e.g. per-pane default_agent) is ignored by the shared background service; it only applies with `opencode --standalone`.
- OpenCode TUI has no `--agent` flag (only `opencode run` does); select the agent via `OPENCODE_CONFIG_CONTENT={"default_agent":"..."}` + `--standalone`.
- Global git hooks do nothing until `core.hooksPath` is set AND the hook files are executable (`chmod +x`); hooksPath also disables repo-local `.git/hooks` unless the global hook chains to them.
- `claude --append-system-prompt-file` is not a listed CLI option; use `--append-system-prompt "$(<file)"`.
- macOS herdr `pane run` rejects commands longer than the tty canonical line limit; send long prompts with `herdr agent prompt`, not `pane run`.
