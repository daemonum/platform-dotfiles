# platform-dotfiles

Dotfiles for a macOS platform-engineering workstation, built so AI coding agents can work on infrastructure repos without pushing to `main` or touching live clusters. It is a personal macOS workstation configuration managed as a GNU Stow dotfiles repository: configuration for zsh, tmux, Ghostty, Starship, Herdr.app, OpenCode, and Claude Code is versioned as separate Stow packages and linked into `$HOME`. The agent setup is deliberately least-privilege: a facilitator that cannot edit files plans, a fail-closed hook allowlist restricts its Bash commands, and implementation work runs in isolated git worktrees under scoped builder, debugger, runner, and reviewer roles.

## Highlights

### Safe-by-default Git hooks

The `git` package sets `core.hooksPath = ~/.config/git/hooks`. Each global hook sources `_chain`, which in the normal case runs an executable repo-local hook of the same name from the repository's git common dir, so a global `core.hooksPath` usually does not disable per-repo hooks.

- `pre-commit`: blocks commits on `main` and `master` unless `ALLOW_MAIN` is set; rejects any branch with the forbidden `agent/` prefix; allows `feature/`, `fix/`, `chore/`, `refactor/`, and `docs/` branches; blocks other branch names unless `ALLOW_ANY_BRANCH` is set; skips the naming check on detached HEAD.
- `commit-msg`: requires a Conventional Commit subject (`feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `ci`, `build`, `perf`, `style`, or `revert`, with optional scope and `!`). Merge, Revert, and fixup!/squash!/amend! subjects are passed through.
- `pre-push`: blocks direct pushes to `refs/heads/main` or `refs/heads/master` unless `ALLOW_MAIN` is set; the message directs the user to open a PR instead.

### Least-privilege AI agent workflow

- `claude/.claude/architect.md` defines the facilitator role with three rules: it runs any read-only command itself, sends every change (switching to main, pulling, committing, pushing, opening a PR, live infrastructure changes, and any refused read) to the runner for user approval in the prompt, and never merges. It plans tasks on `<type>/<slug>` branches with one git worktree per task (under `~/.herdr/worktrees/REPO/SLUG`), delegates work to agents as visible `hc run --bg --name ROLE-SLUG --cwd WT --label branch=<branch>` terminals in matching worktrees (builder: one-shot `opencode run --agent builder`; debugger: one-shot `opencode run --agent debugger`; reviewer: `claude --agent reviewer`), lets the runner start without a branch label in the main checkout (`hc run --bg --name runner-SLUG --cwd REPO -- opencode run --agent runner`), limits fixes to three review rounds, and proposes adding any refused read-only command to the allowlist instead of working around the guard. Reading secrets/`.env`/state files is explicitly off-limits.
- `claude/.claude/hooks/architect-guard.py` is a `PreToolUse` Bash hook wired in `settings.json`. It tokenizes every command with `shlex`, splits pipelines and command lists, and requires every segment to match an explicit allowlist: read-only files/text tools (`cat`, `head`, `tail`, `wc`, `sort`, `uniq`, `diff`, `jq`, `yq`, `file`, `stat`, `ls`, `tree`, `pwd`, `which`, `basename`, `dirname`, `realpath`, `readlink`, `du`, `df`, `cut`, `tr`, `column`, `nl`, `comm`, `rg`, `date`, safe `sed`/`awk`/`find`), read-only Git (`status`, `diff`, `log`, `show`, `blame`, branch listing, tag listing, `remote -v`/`show`, `ls-files`, `ls-tree`, `cat-file`, `rev-parse`, `rev-list`, `merge-base`, `describe`, `shortlog`, `reflog show`, `grep`, `worktree list`, `stash list`/`show`, `config --get` for safe keys), read-only `gh` (`pr`/`issue`/`run`/`workflow`/`release`/`repo` `view`/`list`/`status`/`checks`/`diff`, `search`, `auth status`, GET-only `gh api` without fields/input/GraphQL), read-only cluster commands (`kubectl get`/`describe`/`logs`/`top`/`explain`/`api-resources`/`version`/`config view` without `--raw`/`get-contexts`/`current-context`, `helm list`/`status`/`history`/`show`/`get notes`/`get metadata`, `flux get`/`stats`/`version`/`logs`, `talosctl get`/`logs`/`version`/`health`/`dmesg`/`services`/`containers`), read-only `tofu`/`terraform` (`plan` without `-out`, `show` without `-json`, `validate`, `version`, `providers`, `output` without `-json`/`-raw`, `fmt -check`), read-only `hc`/`herdr`/`herdr-app`, scoped `opencode run`, and agent worktree management. Secrets and credential files stay blocked (`kubectl get`/`describe` of secrets or `all`, `kubectl config view --raw`, `helm get values`/`all`/`manifest`, `talosctl get` resources containing `secret` or machine configs, `.env`/`.ENV`, `.tfstate`, `.tfvars`, kube/talos configs, `~/.ssh`, `~/.netrc`, `~/.docker/config.json`, `~/.aws`, sops/age keys, `~/.config/gh/hosts`, and `op`). Output redirection to files (`>`, `>>`, `tee`) is denied; in-place writes (`sed -i`, `yq -i`, `sort -o`, `uniq` output file) and destructive flags are denied. Shell expansion outside single quotes, unparseable input, write-capable flags, and anything unexpected are denied (fail closed). Single-segment pushes, PR creation, worktree removal, and runner commands return `ask` for a user permission prompt; merges are always denied. Known limit: git reads may still run programs set in git config (`diff.external`, `core.fsmonitor`).
- `claude/.claude/hooks/test_architect_guard.py` tests the guard with `unittest` across allow, ask, and deny command lists.
- OpenCode agents live in `opencode/.config/opencode/agents`: `builder` and `debugger` can edit and run checks but deny pushing, branch switching, `git rebase`, `git reset --hard`, `gh`, live cluster/infrastructure mutations (`tofu`/`terraform` apply/destroy/import/state, destructive `kubectl`/`helm`/`talosctl`/`flux`), `sudo`, `rm -rf`, `op`, and `cat` on `.env` files; `runner` is user-approved and may run any command or edit, but its `bash` deny rules block merging and routes to main/master: `git *merge*` (except `git merge-base*`), pushes to main/master (`git push* main*`, `git push*:main*`, `git push* master*`, `git push*:master*`, `git push*refs/heads/main*`, `git push*refs/heads/master*`), `*--no-verify*`, `git commit -n*`, `git commit* -n *`, `*ALLOW_MAIN*`, `git -c*`, `git config*hooksPath*`, `*core.hooksPath*`, `*hookspath*`, `*HOOKSPATH*`, `gh *merge*`/`gh *Merge*` (followed by allows for `gh pr view*`, `gh pr status*`, `gh pr checks*`), `gh alias*`, `gh extension*`, `gh auth token*`, `curl *merge*`/`curl *Merge*`, shell wrappers (`bash -c*`, `sh -c*`, `zsh -c*`, `eval*`, `env *`, `command *`, `xargs*`; known limit: this blocks `command` and `xargs` wrappers too), plus `op`, `webfetch`, and `cat` on `.env` files. GitHub branch protection on `main` is the only backstop that cannot be talked around and is the user's choice.
- `claude/.claude/agents/reviewer.md` defines the read-only Claude reviewer: it inspects the branch diff and plan with `Read`, `Grep`, `Glob`, and `Bash`, has `Edit`, `Write`, and `NotebookEdit` disallowed, is instructed not to run checks or start other agents, returns ranked findings and a verdict, and its Bash calls pass through the same `PreToolUse` guard in `settings.json`.
- One git worktree per task is a workflow rule in `architect.md`; the guard permits `git worktree add` only for `~/.herdr/worktrees/REPO/SLUG` on a `<type>/<slug>` branch from `main` or `master`.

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

Prerequisites referenced by the configuration: Git, GNU Stow, Python 3 (the Claude hook is `/usr/bin/python3 -I` and the guard tests use `python3`), Claude Code (`claude`), OpenCode (`opencode`), `hc`/Herdr.app, and Node (`node`) running the Claude statusline script `~/.claude/statusline/limits.mjs`, which is not in this repo. The configured tools are zsh, tmux, Ghostty, Starship, fzf, fd, bat, eza, zoxide, and nvim; optional mise and nvm are loaded if present, and zinit is auto-cloned on first shell start. Homebrew paths appear in the zsh, tmux, and Claude statusline configs.

From the repository root:

```sh
stow --target="$HOME" stow
stow claude ghostty git herdr-app opencode starship tmux zsh
```

After the first command, `~/.stowrc` supplies the `$HOME` target for later `stow` runs. Use `-R` to restow after files are added or removed in a package.

## Design principles

- **Guardrails over trust:** global Git hooks enforce branch and commit conventions; the agent hook fails closed on unparseable or unexpected commands.
- **Least privilege:** the planner cannot edit files, the reviewer cannot edit, the runner acts only on user-approved commands and edits (never merges), and a deny-list blocks common OpenTofu/Terraform, kubectl, helm, talosctl and flux mutations for builder and debugger; live infrastructure changes go only through an approved runner command.
- **Small reviewable changes:** one branch per task, one worktree per task, Conventional Commits, and no commits on `main`/`master`.
- **No secrets in the repo:** shell history, completion cache, OpenCode runtime state, and the local secrets folder are git-ignored; `.zshrc` sources the git-ignored `$ZDOTDIR/.secrets.d/secrets.zsh`; Claude settings deny `Read` on `.env`, `.env.*`, `*.tfstate`, and `*.tfstate.*` files, while the OpenCode builder, debugger, and runner deny `cat` on `.env` files.
