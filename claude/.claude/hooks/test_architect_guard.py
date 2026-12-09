"""Tests for architect-guard.py: run with
python3 -I -m unittest discover -s claude/.claude/hooks -p 'test_*.py'
"""
import json
import pathlib
import subprocess
import sys
import unittest

GUARD = pathlib.Path(__file__).with_name("architect-guard.py")


def decide(cmd):
    out = subprocess.run(
        [sys.executable, "-I", str(GUARD)],
        input=json.dumps({"tool_input": {"command": cmd}}),
        capture_output=True, text=True, check=True).stdout
    if not out.strip():
        return "allow"
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


ALLOW = [
    "git status",
    "git diff main...HEAD --stat",
    "git worktree list",
    "printenv TMUX",
    "workmux add feature/login-page --base main -b",
    "workmux add fix/x --base=main --background --open-if-exists",
    "workmux add docs/readme-typo --base main --dry-run",
    "workmux send %12 --wait --until done --timeout 540 'Implement the plan. Commit on the branch.'",
    "workmux send %3 --timeout=60 'run the tests'",
    "workmux capture %12 -n 200",
    "workmux wait feature-login-page --status done --timeout 540",
    "workmux status --json",
    "workmux list",
    "workmux path feature-login-page",
    "workmux open feature-login-page",
    "workmux close feature-login-page",
    "tmux list-panes -t WORKERS-feature-login-page -F '#{pane_index} #{pane_id}'",
    "tmux send-keys -t %12 Escape",
    "tmux send-keys -t %12 C-c",
    "gh pr view 1",
]

# Pushing a branch or opening a PR only after the user accepts the prompt.
ASK = [
    "git push -u origin feature/login-page",
    "git push --set-upstream origin fix/login-redirect",
    "gh pr create --base main --head fix/x --fill",
    "gh pr create --base main --head docs/y --title t --body b",
    "gh pr create --base=main --head=feature/x --fill",
    "gh pr create --base master --head feature/login --draft -t t -b b",
]

DENY = [
    # writes / history
    "git commit -m x", "git push", "git switch main", "touch x", "rm -rf /",
    "echo hi > file", "cat <(ls)", "echo $(whoami)", "echo `id`",
    # branch naming and base
    "workmux add agent/thing", "workmux add Feature/Thing", "workmux add login-page",
    "workmux add feature/x --base develop", "workmux add feature/x feature/y",
    # add flags that inject prompts into both panes, move files or swap config
    "workmux add feature/x -p 'do it'", "workmux add feature/x -P task.md",
    "workmux add feature/x -e", "workmux add feature/x --with-changes",
    "workmux add feature/x --config other.yaml", "workmux add feature/x -a claude",
    "workmux add feature/x -o",
    # send must target a pane id with one prompt
    "workmux send feature-x 'do it'", "workmux send %12",
    "workmux send %12 a b", "workmux send %12 --file task.md",
    "workmux send %12 --skill worktree x",
    # pane ids are matched exactly: a stray newline inside quotes is a different token
    "workmux send '%12\n' 'do it'", "workmux send '%12\n'",
    "tmux send-keys -t '%12\n' Escape",
    # destructive or arbitrary-shell workmux subcommands
    "workmux merge feature-x", "workmux remove feature-x", "workmux rebase feature-x",
    "workmux run feature-x -- rm -rf .", "workmux setup", "workmux config edit",
    "workmux update", "workmux", "workmux open a b",
    # tmux typing text or anything else
    "tmux send-keys -t %12 'rm -rf .' Enter", "tmux kill-server", "tmux new-window",
    "tmux send-keys -t main Escape",
    # environment / secrets / herdr is gone
    "printenv", "printenv AWS_SECRET_ACCESS_KEY", "cat .env",
    "herdr workspace list",
    # pushing is never allowed outside the single-segment -u origin <branch> form
    "git push origin main", "git push -u origin main", "git push -u origin master",
    "git push --force -u origin feature/x", "git push -f origin feature/x",
    "git push -u origin feature/x:main", "git push -u upstream feature/x",
    "git push -u origin agent/x", "git push -u origin feature/x extra",
    "git push -u origin feature/x --tags", "git push --mirror origin",
    "git push -u origin +feature/x",
    "git push --force-with-lease=x -u origin feature/x",
    "cd /x && git push -u origin feature/x",
    "git push -u origin 'feature/x\n'",
    # branch matching is exact: no stray newline can smuggle a branch through
    "gh pr create --base main --head o:feature/x",
    "gh pr create --base main --head 'feature/x\n' --fill",
    # PRs may only be created into main/master with a sanctioned branch
    "gh pr create --base develop --head feature/x",
    "gh pr create --base main --head main",
    "gh pr create --base main --head agent/x", "gh pr create --web",
    "gh pr create --base main --head feature/x --repo o/r",
    "gh pr create --base main --head feature/x -R o/r",
    "gh pr create --base main --head feature/x --body-file b.md",
    "gh pr create --base main --head feature/x --title=t",
    "gh pr create --base main --head feature/x --",
    # merging/closing/etc. stay denied
    "gh pr merge 3", "gh pr close 3", "gh pr edit 3",
    "gh pr reopen 3", "gh pr comment 3", "gh pr review 3", "gh repo delete x",
    # an ask command must stand alone
    "git push -u origin feature/x && rm x",
    "gh pr create --base main --head feature/x --fill | tee out",
]


class GuardTest(unittest.TestCase):
    def test_allowed(self):
        for cmd in ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(decide(cmd), "allow")

    def test_asked(self):
        for cmd in ASK:
            with self.subTest(cmd=cmd):
                self.assertEqual(decide(cmd), "ask")

    def test_denied(self):
        for cmd in DENY:
            with self.subTest(cmd=cmd):
                self.assertEqual(decide(cmd), "deny")


if __name__ == "__main__":
    unittest.main()
