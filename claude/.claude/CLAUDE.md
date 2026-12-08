# Global Engineering Preferences & Memory

## Global Rules
- Never guess CLI flags, provider attributes, or API schemas—verify against installed docs, `--help`, or live schemas first.
- When we uncover and resolve a non-obvious infrastructure, shell, or tool bug, append a concise 1–2 line rule to `~/.claude/LESSONS.md` so we never repeat it.

## Working style
- Plan before coding on anything touching more than one file; show the plan first.
- Ask before deleting files, rewriting history, or changing CI/deploy config.
- Keep answers short; explain why, not just what.

## Git
- Never commit to main/master. Always work on a branch named <type>/<slug>,
  with type one of feature, fix, chore, refactor, docs and a short kebab-case slug
  (e.g. fix/login-redirect). Never use an agent/ prefix.
- Conventional Commits. Small, focused commits.
- Don't push or open a PR unless I ask.

## Safety
- Never run rm -rf, force-push, or drop/reset databases without explicit confirmation.
- Never print, log, or commit secrets or .env contents.

## Verification
- Run the project's tests and linter before saying a task is done. If you can't, say so.
- If a project file contradicts this one, follow the project file.

## Tools
- Use gh for GitHub, rg for search.