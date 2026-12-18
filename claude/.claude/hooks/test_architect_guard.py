"""Tests for architect-guard.py: run with
python3 -I -m unittest discover -s claude/.claude/hooks -p 'test_*.py'
"""
import json
import os
import pathlib
import subprocess
import sys
import unittest

GUARD = pathlib.Path(__file__).with_name("architect-guard.py")
HOME = os.path.expanduser("~")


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
    # one worktree per task
    "git worktree add ~/.herdr/worktrees/platform-dotfiles/fix-x -b fix/x main",
    f"git worktree add {HOME}/.herdr/worktrees/app/slug -b docs/y master",
    # agents as visible hc terminals, labelled with their branch
    "hc run --bg --name builder --cwd ~/Code/github/app --label branch=feature/x -- opencode run --agent builder 'Implement the plan.'",
    "hc run --bg --no-notify --name builder --cwd ~/.herdr/worktrees/app/feature-x --label branch=feature/x -- opencode run --agent builder 'Fix it.'",
    "hc run --bg --name debugger --cwd ~/Code/github/app --label branch=fix/x -- opencode run --agent debugger 'Builder is stuck.'",
    "hc run --bg --name debugger --cwd ~/Code/github/app --label branch=fix/x -- opencode run --agent debugger --format json 'Stuck.'",
    "hc run --bg --name debugger --cwd ~/Code/github/app --label branch=fix/x -- opencode run --agent=debugger --format=json 'Stuck.'",
    "hc run --bg --name reviewer --cwd ~/.herdr/worktrees/app/feature-x --label branch=feature/x -- claude --agent reviewer 'Review the diff.'",
    # ROLE-SLUG names keep parallel tasks apart; the role must match the command
    "hc run --bg --name builder-login-fix --cwd ~/Code/github/app --label branch=feature/x -- opencode run --agent builder 'Implement the plan.'",
    "hc run --bg --name debugger-login-fix --cwd ~/Code/github/app --label branch=fix/x -- opencode run --agent debugger 'Stuck.'",
    "hc run --bg --name reviewer-login-fix --cwd ~/Code/github/app --label branch=fix/x -- claude --agent reviewer 'Review the diff.'",
    "hc wait builder-login-fix",
    "hc wait debugger-login-fix --timeout 60",
    "hc wait builder-abcdefghijklmnopqrstuvwx",
    "hc send builder-login-fix 'Keep going.'",
    "hc kill builder-login-fix",
    "hc rm reviewer-login-fix",
    # single-quoted prompts are literal: braces, globs and dollars stay inside them
    "opencode run --agent builder 'Fix {this} [that] * ? $HOME'",
    "hc run --bg --name builder-shell-chars --cwd ~/Code/github/app --label branch=fix/x -- opencode run --agent builder 'Use {a,b} [x] * ? $IFS and `ticks`'",
    "opencode run --agent builder 'Fix issue #42 first'",
    "opencode run --agent builder 'Use C:\\tmp\\file and \\{braces\\}'",
    "hc run --bg --name builder-login-fix --cwd ~/Code/x --label branch=fix/y -- opencode run --agent builder 'Fix #7 with {a,b} and \\backslash'",
    "hc wait builder",
    "hc wait builder --timeout 60",
    "hc wait --children all",
    "hc wait --children any --timeout 30",
    "hc send builder 'Keep going.'",
    "hc send --wait --if working --timeout 30 builder 'Recheck.'",
    "hc kill builder",
    "hc rm reviewer",
    "herdr-app shot /private/tmp/claude-123/agents/reviewer.png",
    "herdr-app shot /private/tmp/claude-9/shot.png",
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
    # safe-looking runner commands still ask rather than being blocked
    "opencode run --agent runner 'git push -u origin fix/x'",
    "opencode run --agent runner 'gh pr create --fill'",
    "opencode run --agent runner 'git merge-base main HEAD'",
    "opencode run --agent runner 'git switch main'",
    "opencode run --agent runner 'git pull --ff-only'",
    "opencode run --agent runner 'gh pr view 5 --json mergeable'",
    # the runner still asks first, now inside an hc terminal
    "hc run --bg --name runner --cwd ~/Code/github/app --label branch=fix/y -- opencode run --agent runner 'kubectl get ns'",
    "hc run --bg --no-notify --name runner --cwd ~/.herdr/worktrees/app/fix-y --label branch=fix/y -- opencode run --agent runner --format json 'talosctl kubeconfig'",
    # the runner needs no --label and may run in the main checkout
    "hc run --bg --name runner --cwd ~/Code/github/app -- opencode run --agent runner 'kubectl get ns'",
    # removing a worktree is never silent
    "git worktree remove ~/.herdr/worktrees/app/fix-x",
    f"git worktree remove {HOME}/.herdr/worktrees/app/slug",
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
    "opencode run --agent builder --title --auto 'x'",
    "opencode run --agent builder -s --auto 'x'",
    "opencode run --agent builder --session --auto 'x'",
    "opencode run --agent 'builder\n' 'do it'",
    "opencode run --agent runner 'kubectl get ns' && rm x",
    "opencode", "opencode reload x", "opencode serve", "opencode plugin add x", "opencode auth login",
    "opencode --auto", "opencode mcp add x",
    # shell expansion outside single quotes can turn one word into extra arguments
    "opencode run --agent builder {x,--auto}",
    "opencode run --agent builder 'do it' [-]-auto",
    "opencode run --agent builder 'do it' ?-auto",
    "opencode run --agent builder 'do it' $IFS--auto",
    "opencode run --agent builder \"cost $IFS\"",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer {hi,--dangerously-skip-permissions}",
    "hc send builder {x,--force}",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt {x,--auto}",
    # a trailing newline is an operator, not whitespace
    "git status\n",
    "cd /tmp && hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    # comments swallow the rest of the line for shlex but not for the shell
    "git status #\nrm -rf ~/x",
    "git status x#; rm -rf ~/x",
    # carriage returns are whitespace to shlex but not to the shell
    "git status\r",
    "opencode run --agent builder 'a\rb'",
    # backslash-newline is a line continuation: it joins the next word, flag and all
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer \\\n--dangerously-skip-permissions",
    "hc run --bg --name debugger --cwd ~/Code/x --label branch=fix/y -- opencode run --agent debugger \\\n--auto",
    "hc send builder-x \\\n--force",
    "opencode run --agent builder \"do \\\n--auto\"",
    # ANSI-C quoting and escapes must not hide a flag or an expansion
    "opencode run --agent builder $'\\x2d\\x2dauto'",
    "opencode run --agent builder $\"--auto\"",
    "opencode run --agent builder \\\"x\\\" {a,b}",
    "opencode run --agent builder \\{a,b\\} {c,d}",
    "opencode run --agent builder \\{a,b}",
    # unterminated quotes are unparseable
    "opencode run --agent builder 'do it",
    "opencode run --agent builder \"do it",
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
    "git push origin HEAD:refs/heads/main",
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
    # the runner never merges, even when its prompt asks
    "opencode run --agent runner 'Run: gh pr merge 5'",
    "hc run --bg --name runner --cwd ~/Code/github/app -- opencode run --agent runner 'git merge main'",
    "hc run --bg --name runner --cwd ~/Code/github/app -- opencode run --agent runner 'GH API repos/o/r/pulls/1/merge'",
    "opencode run --agent runner 'Git Merge fix/x into main'",
    "opencode run --agent runner 'git -C . merge fix/x'",
    "opencode run --agent runner 'ALLOW_MAIN=1 git push origin fix/x:main'",
    "opencode run --agent runner 'git push --no-verify origin HEAD:main'",
    "opencode run --agent runner 'git -c core.hooksPath=/dev/null push origin HEAD:main'",
    "opencode run --agent runner 'gh alias set m pr-merge'",
    "opencode run --agent runner 'curl -X PUT api.github.com/repos/o/r/pulls/1/merge'",
    "opencode run --agent runner 'do not merge'",
    # push and PR creation must be two separate runner prompts, never bundled
    "opencode run --agent runner 'git push -u origin fix/x && gh pr create --base main'",
    "gh pr reopen 3", "gh pr comment 3", "gh pr review 3", "gh repo delete x",
    # an ask command must stand alone
    "git push -u origin feature/x && rm x",
    "gh pr create --base main --head feature/x --fill | tee out",
    "git worktree remove ~/.herdr/worktrees/app/x && rm x",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x' && git status",
    "hc run --bg --name runner --cwd ~/Code/x --label branch=fix/y -- opencode run --agent runner 'x' | tee out",
    # worktrees only in the Herdr folder, one branch, no extra flags
    "git worktree add /tmp/x -b fix/x main",
    "git worktree add ~/Code/app/fix-x -b fix/x main",
    "git worktree add ~/.herdr/worktrees/../app/fix-x -b fix/x main",
    "git worktree add ~/.herdr/worktrees/app/fix-x main",
    "git worktree add ~/.herdr/worktrees/app/fix-x -b agent/x main",
    "git worktree add ~/.herdr/worktrees/app/fix-x -b Feature/X main",
    "git worktree add ~/.herdr/worktrees/app/fix-x -b fix/x develop",
    "git worktree add ~/.herdr/worktrees/app/fix-x -b fix/x main --force",
    "git worktree add -f ~/.herdr/worktrees/app/fix-x -b fix/x main",
    "git worktree add ~/.herdr/worktrees/App/fix-x -b fix/x main",
    "git worktree remove ~/.herdr/worktrees/app/fix-x --force",
    "git worktree remove -f ~/.herdr/worktrees/app/fix-x",
    "git worktree remove /tmp/fix-x",
    "git worktree remove ~/.herdr/worktrees/../app/x",
    "git worktree remove ~/.herdr/worktrees/app/x extra",
    # hc run: only the four agents, their exact command, worktree cwd and branch label
    "hc run --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name build --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd /tmp/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd /Users/someoneelse/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder-login-fix --cwd /Users/someoneelse/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/Code/../x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/other/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/.herdr/worktrees/app/x -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=main -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=agent/x -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y --label branch=fix/z -- opencode --prompt 'x'",
    "hc run --bg --name builder --name debugger --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --parent t1 --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --rm --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x' --auto",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x' 'y'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode --prompt -x",
    # -p is not a verified alias of --prompt; only --prompt is allowed
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y -- opencode -p 'x'",
    # role-slug names: role must match the command and the slug must be lowercase kebab
    "hc run --bg --name builder-Login --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder- --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder_login --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name build-login --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder-abcdefghijklmnopqrstuvwxy --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name builder-login-fix --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer 'x'",
    "hc run --bg --name reviewer-login-fix --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name debugger --cwd ~/Code/x --label branch=fix/y -- opencode run --agent builder 'x'",
    "hc run --bg --name debugger --cwd ~/Code/x --label branch=fix/y -- opencode run --agent debugger --auto 'x'",
    "hc run --bg --name debugger --cwd ~/Code/x --label branch=fix/y -- opencode run --agent debugger --title t 'x'",
    "hc run --bg --name runner --cwd ~/Code/x --label branch=fix/y -- opencode run --agent runner --session ses_1 'x'",
    "hc run --bg --name runner --cwd ~/Code/x --label branch=fix/y -- opencode run --agent runner --model a/b 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- opencode --prompt 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer --dangerously-skip-permissions 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer --permission-mode plan 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer -p 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer --print 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x --label branch=fix/y -- claude --agent reviewer 'x' 'y'",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y --",
    "hc run --bg --name builder --cwd ~/Code/x --label branch=fix/y",
    # builder, debugger and reviewer still need a valid branch label; a given runner label is checked
    "hc run --bg --name builder --cwd ~/Code/x -- opencode run --agent builder 'x'",
    "hc run --bg --name debugger --cwd ~/Code/x -- opencode run --agent debugger 'x'",
    "hc run --bg --name reviewer --cwd ~/Code/x -- claude --agent reviewer 'x'",
    "hc run --bg --name runner --cwd ~/Code/x -- opencode run --agent builder x",
    "hc run --bg --name runner --cwd ~/Code/x --label foo -- opencode run --agent runner 'x'",
    # hc wait / send / kill / rm: only ROLE or ROLE-SLUG names and their flags
    "hc wait",
    "hc wait t1",
    "hc wait builder-",
    "hc wait Builder-login",
    "hc wait builder_login",
    "hc wait builder --timeout abc",
    "hc wait builder --timeout -1",
    "hc wait builder --timeout 5 extra",
    "hc wait builder --timeout 5 --timeout 6",
    "hc wait --children some",
    "hc wait --children all extra",
    "hc send t1 hi",
    "hc send builder_login hi",
    "hc send --force builder hi",
    "hc send builder",
    "hc send builder a b",
    "hc send --if ready builder hi",
    "hc send --timeout soon builder hi",
    "hc kill t1", "hc rm t1", "hc kill builder extra", "hc kill --force builder",
    "hc kill debugger--x", "hc rm reviewer-x-",
    # shots only in the session's scratch folder
    "herdr-app shot /tmp/shot.png",
    "herdr-app shot /private/tmp/claude-12/a/../b.png",
    "herdr-app shot /private/tmp/claude-x/a.png",
    "herdr-app shot /private/tmp/claude-12/a.jpg",
    "herdr-app shot /private/tmp/claude-12/",
    "herdr-app shot /private/tmp/claude-12/a.png extra",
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
