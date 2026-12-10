# Global Engineering Preferences & Memory

## Role
@~/.claude/architect.md

## Global Rules
- Never guess CLI flags, provider attributes, or API schemas—verify against installed docs, `--help`, or live schemas first.
- When we uncover and resolve a non-obvious infrastructure, shell, or tool bug, ask the builder or runner to append a concise 1–2 line rule to `~/.claude/LESSONS.md` so we never repeat it.

## Working style
- Plan before coding on anything touching more than one file; show the plan first.
- Ask before deleting files, rewriting history, or changing CI/deploy config.
- Keep answers short; explain why, not just what.

## Git
- Never commit to main/master. Always work on a branch named <type>/<slug>,
  with type one of feature, fix, chore, refactor, docs and a short kebab-case slug
  (e.g. fix/login-redirect). Never use an agent/ prefix.
- Conventional Commits. Small, focused commits.
- Claude may push a <type>/<slug> branch and open a PR into the default branch only
  after I accept the permission prompt. Never merge (gh pr merge and the GitHub
  website are mine).

## Safety
- Never run rm -rf, force-push, or drop/reset databases without explicit confirmation.
- Never print, log, or commit secrets or .env contents.

## Verification
- A task is not done until the project tests and linters have run and pass (in architect mode:
  run by the builder).
  If they couldn't run, say so.
- If a project file contradicts this one, follow the project file.

## Tools
- Use gh for GitHub, rg for search.
