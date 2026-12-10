# Shared agent rules

- Never commit to main/master. Work on `<type>/<slug>` branches: feature, fix, chore, refactor, docs.
- Conventional Commits. Small, focused commits.
- Never push or merge; only the user does that.
- Never run rm -rf, force-push, or drop/reset databases without explicit confirmation.
- Never print, log, or commit secrets or .env contents.
- A task is not done until the project tests and linters have run and pass. If they couldn't run, say so.
- If a project file contradicts these rules, follow the project file.
- Use `rg` to search and `gh` for GitHub.
