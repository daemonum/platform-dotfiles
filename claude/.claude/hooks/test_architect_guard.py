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
    return "deny" if out.strip() else "allow"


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
]


class GuardTest(unittest.TestCase):
    def test_allowed(self):
        for cmd in ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(decide(cmd), "allow")

    def test_denied(self):
        for cmd in DENY:
            with self.subTest(cmd=cmd):
                self.assertEqual(decide(cmd), "deny")


if __name__ == "__main__":
    unittest.main()
