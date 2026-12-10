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
    "git switch -c fix/zsh-completions",
    "git switch chore/opencode-facilitator",
    "opencode --version",
    "opencode debug agents",
    "opencode reload",
    "opencode run --agent builder --title fix/x 'Implement the plan. Commit on the branch.'",
    "opencode run --agent=debugger --session ses_123 --format json 'Builder is stuck: fix the failing test.'",
    "opencode run --format=json --agent builder -s ses_9 'Fix: the review found X.'",
    "gh pr view 1",
    # read-only helper CLIs
    "hc ls",
    "hc machine ls",
    "hc run --help",
    "hc --skill",
    "hc ls --table",
    "hc ls --all",
    "hc read t1 --lines 100",
    "hc read t1 --json",
    "herdr-app status",
    "herdr agent list",
    "herdr pane read pane-1",
    "herdr pane read p1 --lines 50 --source recent-unwrapped",
    "herdr --help",
]

# Pushing a branch or opening a PR only after the user accepts the prompt.
ASK = [
    "git push -u origin feature/login-page",
    "git push --set-upstream origin fix/login-redirect",
    "gh pr create --base main --head fix/x --fill",
    "gh pr create --base main --head docs/y --title t --body b",
    "gh pr create --base=main --head=feature/x --fill",
    "gh pr create --base master --head feature/login --draft -t t -b b",
    # the runner always runs with the user's approval
    "opencode run --agent runner 'Run: kubectl get ns. Report the output.'",
    "opencode run --agent runner --format json --title ns 'Run: talosctl kubeconfig'",
]

DENY = [
    # writes / history
    "git commit -m x", "git push", "git switch main", "touch x", "rm -rf /",
    "echo hi > file", "cat <(ls)", "echo $(whoami)", "echo `id`",
    # git switch only to a <type>/<slug> branch
    "git switch -c agent/thing", "git switch -c Feature/Thing", "git switch main",
    "git switch -c fix/x main", "git switch --detach fix/x", "git switch -",
    "git switch -c 'fix/x\n'",
    # destructive branch flags and forced/reset switches
    "git branch -D x", "git branch -d x", "git branch --delete x",
    "git branch -m x", "git branch -f main HEAD",
    "git switch -f fix/x", "git switch --discard-changes fix/x", "git switch -C fix/x",
    # helper CLIs: only read-only subcommands
    "hc run x", "hc send t1 hi", "herdr-app do tab.new", "herdr", "herdr-app",
    # help only for the bare tool or one subcommand; flags/positionals are validated
    "hc run x --help", "hc exec touch x --help", "hc file write p --help",
    "hc read t1 && hc kill t1", "hc ls --bogus", "hc read t1 --lines abc",
    "herdr pane read p1 --source bad", "herdr-app ls extra", "hc get t1 2",
    # opencode: only run with a known agent, allowed flags and one prompt
    "opencode run 'do it'", "opencode run --agent build 'do it'",
    "opencode run --agent builder", "opencode run --agent builder a b",
    "opencode run --agent builder --agent runner 'x'",
    "opencode run --agent builder --auto 'do it'",
    "opencode run --agent runner --auto 'kubectl get ns'",
    "opencode run --agent builder --model x/y 'do it'",
    "opencode run --agent builder --file secrets.txt 'do it'",
    "opencode run --agent builder --worktree 'do it'",
    "opencode run --agent builder --continue 'do it'",
    "opencode run --agent builder --fork -s ses_1 'do it'",
    "opencode run --agent builder --format xml 'do it'",
    "opencode run --agent 'builder\n' 'do it'",
    "opencode run --agent runner 'kubectl get ns' && rm x",
    "opencode", "opencode reload x", "opencode serve", "opencode plugin add x", "opencode auth login",
    "opencode --auto", "opencode mcp add x",
    # environment / secrets / retired orchestrators
    "printenv", "printenv TMUX", "printenv AWS_SECRET_ACCESS_KEY", "cat .env",
    "herdr workspace list", "workmux list", "tmux list-panes",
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
