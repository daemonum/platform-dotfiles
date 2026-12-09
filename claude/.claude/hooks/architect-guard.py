#!/usr/bin/python3 -I
"""PreToolUse guard for the Architect/Reviewer session.

Claude may only READ, ORCHESTRATE and, with the user's approval, ship a branch.
Every Bash command is parsed with shlex; each pipeline segment must match the
allowlist below or the call is denied. A single-segment `git push -u origin
<branch>` or `gh pr create --base <main|master> --head <branch> ...` returns
"ask" so the user gets a permission prompt. Anything unparseable or unexpected
is denied (fail closed). Merging is always denied.
"""
import json
import re
import shlex
import sys

SEPARATORS = {"|", "&&", "||", ";"}

GIT_READ = {"status", "diff", "log", "show", "rev-parse", "merge-base",
            "ls-files", "blame", "shortlog", "describe", "cat-file"}
GIT_BRANCH_FLAGS = {"--show-current", "--list", "-a", "-r", "-v", "-vv", "--all"}

# Branch names: <type>/<kebab-slug>, never agent/. Always checked with fullmatch.
BRANCH_RE = re.compile(r"\A(feature|fix|chore|refactor|docs)/[a-z0-9]+(-[a-z0-9]+)*\Z")
BASES = {"main", "master"}
PANE_RE = re.compile(r"\A%[0-9]+\Z")

# workmux <sub>: read-only subcommands take any arguments.
# merge/remove/rebase/rename/run/setup/config/update/sandbox/claude/... are denied:
# they merge, delete, rewrite history, run arbitrary shell or change config.
WORKMUX_READ = {"status", "list", "ls", "path", "capture", "wait"}
# Flags `workmux add` may use. -p/-P/-e would inject the task into BOTH agent
# panes, --with-changes moves files, --config/--agent/--remote swap the setup.
# (-o is blocked globally by BAD_FLAGS; use --open-if-exists.)
WORKMUX_ADD_FLAGS = {"-b", "--background", "--open-if-exists", "--dry-run"}
WORKMUX_SEND_FLAGS = {"--wait"}
WORKMUX_SEND_VALUE_FLAGS = {"--until", "--timeout"}

# tmux: list panes (to find builder/debugger pane ids) and interrupt a worker.
TMUX_SAFE_KEYS = {"Escape", "C-c"}

# git push: always denied, whatever else the command looks like.
PUSH_DENY_FLAGS = {"-f", "--force", "--force-with-lease", "--delete", "-d",
                   "--mirror", "--all", "--tags", "--prune"}

# gh pr create: the only flags the user is ever prompted for.
GH_PR_READ = {"view", "list", "diff", "checks", "status"}
GH_CREATE_VALUE_FLAGS = {"--title", "-t", "--body", "-b"}
GH_CREATE_BOOL_FLAGS = {"--fill", "--draft"}

READ_ONLY = {"ls", "pwd", "head", "tail", "wc", "cat", "jq", "rg", "tree",
             "date", "which", "basename", "dirname", "realpath",
             "cd", "true", "echo"}
BAD_FLAGS = ("--output", "--pre", "--fix", "--report-path", "-o")

# Sentinel returned by check_* when the command needs a permission prompt.
ASK = object()


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "architect-guard: " + reason +
        " You are read-only. Delegate changes to the builder/debugger via workmux send."}}))
    sys.exit(0)


def ask():
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason":
            "architect-guard: user approval required to push a branch / open a PR."}}))
    sys.exit(0)


def tokenize(cmd):
    lex = shlex.shlex(cmd, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    return list(lex)


def segments(tokens):
    seg = []
    for t in tokens:
        if t in SEPARATORS:
            if not seg:
                raise ValueError("empty segment")
            yield seg
            seg = []
        elif t and set(t) <= set("();<>|&\n"):
            raise ValueError("operator %r not allowed" % t)
        else:
            seg.append(t)
    if seg:
        yield seg


def check_git_push(args):
    for a in args:
        if a in PUSH_DENY_FLAGS or a.startswith(("--force-with-lease=", "--force=")):
            return "git push %s is never allowed" % a
    if len(args) != 3 or args[0] not in {"-u", "--set-upstream"}:
        return "git push is only allowed as: git push -u origin <type>/<slug>"
    if args[1] != "origin":
        return "git push is only allowed to origin"
    branch = args[2]
    if ":" in branch:
        return "git push refspecs containing ':' are not allowed"
    if branch in BASES:
        return "pushing to %s is not allowed" % branch
    if not BRANCH_RE.fullmatch(branch):
        return "git push needs a branch named <feature|fix|chore|refactor|docs>/<kebab-slug>"
    return ASK


def check_gh_pr_create(args):
    base = head = None
    i = 0
    while i < len(args):
        a = args[i]
        name, sep, value = a.partition("=")
        if name in {"--base", "--head"}:
            if not sep:
                if i + 1 >= len(args):
                    return "gh pr create %s needs a value" % name
                value = args[i + 1]
                i += 1
            if name == "--base":
                if base is not None:
                    return "gh pr create --base given twice"
                base = value
            else:
                if head is not None:
                    return "gh pr create --head given twice"
                head = value
        elif a in GH_CREATE_VALUE_FLAGS:
            if i + 1 >= len(args) or args[i + 1].startswith("-"):
                return "gh pr create %s needs a value" % a
            i += 1
        elif a in GH_CREATE_BOOL_FLAGS:
            pass
        else:
            return "gh pr create %s is not allowed" % a
        i += 1
    if base not in BASES:
        return "gh pr create --base must be main or master"
    if head is None or not BRANCH_RE.fullmatch(head):
        return "gh pr create --head needs a branch named <feature|fix|chore|refactor|docs>/<kebab-slug>"
    return ASK


def check_gh(args):
    if args[:1] == ["pr"] and args[1:2] and args[1] in GH_PR_READ:
        return None
    if args[:2] == ["pr", "create"]:
        return check_gh_pr_create(args[2:])
    return "gh: only pr view/list/diff/checks/status and a guarded pr create"


def check_git(args):
    if not args:
        return "bare git"
    sub = args[0]
    if sub in GIT_READ:
        return None
    if sub == "push":
        return check_git_push(args[1:])
    if sub == "branch" and all(a in GIT_BRANCH_FLAGS for a in args[1:]):
        return None
    if sub == "worktree" and args[1:2] == ["list"]:
        return None
    return "git %s is not read-only" % sub


def check_workmux_add(args):
    branch = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--base":
            if i + 1 >= len(args) or args[i + 1] not in BASES:
                return "workmux add --base must be main or master"
            i += 2
            continue
        if a.startswith("--base="):
            if a[len("--base="):] not in BASES:
                return "workmux add --base must be main or master"
        elif a.startswith("-"):
            if a not in WORKMUX_ADD_FLAGS:
                return "workmux add %s not allowed" % a
        elif branch is None:
            branch = a
        else:
            return "workmux add takes one branch"
        i += 1
    if branch is None or not BRANCH_RE.fullmatch(branch):
        return "workmux add needs a branch named <feature|fix|chore|refactor|docs>/<kebab-slug>"
    return None


def check_workmux_send(args):
    target = None
    text = 0
    i = 0
    while i < len(args):
        a = args[i]
        if a in WORKMUX_SEND_VALUE_FLAGS:
            i += 2
            continue
        if a.split("=", 1)[0] in WORKMUX_SEND_VALUE_FLAGS:
            pass
        elif a.startswith("-"):
            if a not in WORKMUX_SEND_FLAGS:
                return "workmux send %s not allowed" % a
        elif target is None:
            target = a
        else:
            text += 1
        i += 1
    if target is None or not PANE_RE.fullmatch(target):
        return "workmux send must target a worker pane id like %12 (from tmux list-panes)"
    if text != 1:
        return "workmux send needs exactly one quoted prompt argument"
    return None


def check_workmux(args):
    if not args:
        return "bare workmux"
    sub, rest = args[0], args[1:]
    if sub in WORKMUX_READ:
        return None
    if sub == "add":
        return check_workmux_add(rest)
    if sub == "send":
        return check_workmux_send(rest)
    if sub in {"open", "close"}:
        return None if len(rest) == 1 and not rest[0].startswith("-") else \
            "workmux %s takes exactly one worktree name" % sub
    return "workmux %s not allowed" % sub


def check_tmux(args):
    if args[:1] == ["list-panes"]:
        return None
    if args[:1] == ["send-keys"]:
        rest = args[1:]
        if len(rest) >= 3 and rest[0] == "-t" and PANE_RE.fullmatch(rest[1]) \
                and set(rest[2:]) <= TMUX_SAFE_KEYS:
            return None
        return "tmux send-keys only allows -t <%pane> Escape/C-c"
    return "tmux %s not allowed" % (args[0] if args else "")


def check(seg):
    """Return None to allow, ASK to prompt, or a deny reason string."""
    head, args = seg[0], seg[1:]
    if any(a.startswith(BAD_FLAGS) for a in args):
        return "write-capable flag in %s" % head
    if any(".env" in a and not a.endswith(".example") for a in args):
        return "reading .env files is forbidden"
    if head == "git":
        return check_git(args)
    if head == "workmux":
        return check_workmux(args)
    if head == "tmux":
        return check_tmux(args)
    if head == "printenv":
        return None if args and set(args) <= {"TMUX", "TMUX_PANE"} else \
            "printenv only for TMUX/TMUX_PANE"
    if head == "gh":
        return check_gh(args)
    if head in READ_ONLY:
        return None
    return "%s is not on the architect allowlist" % head


def main():
    try:
        data = json.load(sys.stdin)
        cmd = data["tool_input"]["command"]
        if "`" in cmd or "$(" in cmd or "<(" in cmd or ">(" in cmd:
            deny("command substitution is not allowed.")
        segs = list(segments(tokenize(cmd)))
        asking = False
        for seg in segs:
            decision = check(seg)
            if decision is ASK:
                asking = True
            elif decision:
                deny(decision + ".")
        if asking:
            if len(segs) != 1:
                deny("a push or PR-create command must run alone, without pipes, && or ;.")
            ask()
    except SystemExit:
        raise
    except Exception as e:  # fail closed
        deny("could not parse command (%s)." % e)
    sys.exit(0)


if __name__ == "__main__":
    main()
