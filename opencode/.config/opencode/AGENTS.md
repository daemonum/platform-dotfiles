# Shared agent rules

- Never commit to main/master. Work on `<type>/<slug>` branches: feature, fix, chore, refactor, docs. Never use an `agent/` prefix.
- Conventional Commits. Small, focused commits.
- Ask before deleting files, rewriting history, or changing CI/deploy config.
- Builder and debugger never push; the runner may push only when its approved prompt says so. Nobody merges; only the user merges.
- Never guess CLI flags, provider attributes, or API schemas; verify with --help or official docs first.
- Never run rm -rf, force-push, or drop/reset databases without explicit confirmation.
- Never print, log, or commit secrets or .env contents.
- When asked to record a lesson, append one concise 1-2 line rule to `~/.claude/LESSONS.md`. Check first that your own permissions allow writing that path; if an external_directory deny blocks it, say so in your report instead of changing permissions.
- A task is not done until the project tests and linters have run and pass. If they couldn't run, say so.
- If a project file contradicts these rules, follow the project file.
- Use `rg` to search and `gh` for GitHub.
