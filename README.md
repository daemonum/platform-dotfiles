# platform-dotfiles

Personal macOS workstation configuration managed as a GNU Stow dotfiles repository, with guardrails built into its Git and AI-agent workflows. Configuration for zsh, tmux, Ghostty, Starship, Herdr.app, OpenCode, and Claude Code is versioned as separate Stow packages and linked into `$HOME`. The agent setup is deliberately least-privilege: a read-only facilitator plans, a fail-closed hook allowlist restricts its Bash commands, and implementation work runs in isolated git worktrees under scoped builder, debugger, runner, and reviewer roles.

## Highlights

### Safe-by-default Git hooks

The `git` package sets `core.hooksPath = ~/.config/git/hooks`. Each global hook sources `_chain`, which runs an executable repo-local hook of the same name from the repository's git common dir, so a global `core.hooksPath` does not disable per-repo hooks.

- `pre-commit`: blocks commits on `main` and `master` unless `ALLOW_MAIN` is set; rejects any branch with the forbidden `agent/` prefix; allows `feature/`, `fix/`, `chore/`, `refactor/`, and `docs/` branches; blocks other branch names unless `ALLOW_ANY_BRANCH` is set; skips the naming check on detached HEAD.
- `commit-msg`: requires a Conventional Commit subject (`feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `ci`, `build`, `perf`, `style`, or `revert`, with optional scope and `!`). Merge, Revert, and fixup!/squash!/amend! subjects are passed through.
- `pre-push`: blocks direct pushes to `refs/heads/main` or `refs/heads/master` unless `ALLOW_MAIN` is set; the message directs the user to open a PR instead.

### Least-privilege AI agent workflow

- `claude/.claude/architect.md` defines the facilitator role: it never edits code, plans tasks on `<type>/<slug>` branches with one git worktree per task (under `~/.herdr/worktrees/REPO/SLUG`), delegates work to agents, limits fixes to three review rounds, and asks before pushing, opening a PR, or removing a worktree. Live infrastructure changes and reading secrets/`.env` state are explicitly off-limits.
- `claude/.claude/hooks/architect-guard.py` is a `PreToolUse` Bash hook wired in `settings.json`. It tokenizes every command with `shlex`, splits pipelines and command lists, and requires every segment to match an explicit allowlist (read-only Git, read-only `hc`/`herdr`/`herdr-app`, `gh pr` reads, scoped `opencode run`, agent worktree management). Shell expansion outside single quotes, unparseable input, `.env` access, write-capable flags, and anything unexpected are denied (fail closed). Single-segment pushes, PR creation, worktree removal, and runner commands return `ask` for a user permission prompt; merges are always denied.
- `claude/.claude/hooks/test_architect_guard.py` tests the guard with `unittest` across allow, ask, and deny command lists.
- OpenCode agents live in `opencode/.config/opencode/agents`: `builder` and `debugger` can edit and run checks but deny pushing, branch switching, history rewriting, `gh`, live cluster/infrastructure mutations (`tofu`/`terraform` apply/destroy/state, destructive `kubectl`/`helm`/`talosctl`/`flux`), `sudo`, `rm -rf`, and reading `.env` files; `runner` has edits disabled, denies repo and cluster mutations, and explicitly re-allows read/fetch commands such as `talosctl kubeconfig`/`get` and `flux get`.
- `claude/.claude/agents/reviewer.md` defines the read-only Claude reviewer: it inspects the branch diff and plan with `Read`, `Grep`, `Glob`, and `Bash`, has `Edit`, `Write`, and `NotebookEdit` disallowed, does not run checks or start other agents, and returns ranked findings and a verdict.
- One git worktree per task is enforced by the architect workflow and the guard's `git worktree add ~/.herdr/worktrees/REPO/SLUG -b <type>/<slug> <main|master>` rule.

### Reproducible install

GNU Stow links each package into `$HOME`; `stow/.stowrc` sets `--target="$HOME"` and `stow/.stow-global-ignore` ignores `.DS_Store`.

## Repository layout

| Package | Purpose |
| --- | --- |
| `claude` | Claude Code facilitator config, settings, architect guard hook and tests, reviewer agent, lessons, and Herdr skill |
| `ghostty` | Ghostty terminal configuration |
| `git` | Global Git config (`core.hooksPath`) and global hooks |
| `herdr-app` | Herdr.app settings, keys, layouts, and space-tree mod |
| `opencode` | OpenCode config, shared agent rules, and builder/debugger/runner agents |
| `starship` | Starship prompt configuration |
| `stow` | GNU Stow configuration (target `$HOME`, global ignore) |
| `tmux` | tmux configuration and Starship status helper |
| `zsh` | zsh environment, startup files, plugins, and aliases |

## Install

Prerequisites referenced by the configuration: Git, GNU Stow, Python 3 (the Claude hook is `/usr/bin/python3 -I` and the guard tests use `python3`), Claude Code (`claude`), OpenCode (`opencode`), and `hc`/Herdr.app. The configured tools themselves are zsh, tmux, Ghostty, Starship, and fzf; Homebrew paths appear in the zsh, tmux, and Claude statusline configs.

From the repository root:

```sh
stow --target="$HOME" stow
stow claude ghostty git herdr-app opencode starship tmux zsh
```

After the first command, `~/.stowrc` supplies the `$HOME` target for later `stow` runs. To re-link after moving the repo or changing symlinks, add `-R`.

## Design principles

- **Guardrails over trust:** global Git hooks enforce branch and commit conventions; the agent hook fails closed on unparseable or unexpected commands.
- **Least privilege:** the planner is read-only, the reviewer cannot edit, the runner cannot edit, and mutating infrastructure commands require a human.
- **Small reviewable changes:** one branch per task, one worktree per task, Conventional Commits, and no commits on `main`/`master`.
- **No secrets in the repo:** `.env` and state files are ignored, agent settings deny reading them, and shell secrets load from an untracked local directory.
