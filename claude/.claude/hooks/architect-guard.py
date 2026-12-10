#!/usr/bin/python3 -I
"""PreToolUse guard for the Architect/Reviewer session.

Claude may only READ, hand work to OpenCode agents (`opencode run`), use read-only
hc/herdr/herdr-app commands, and, with the user's approval, ship a branch.
Every Bash command is parsed with shlex; each pipeline segment must match the
allowlist below or the call is denied. A single-segment `git push -u origin
<branch>`, `gh pr create --base <main|master> --head <branch> ...` or
`opencode run --agent runner ...` returns "ask" so the user gets a permission prompt. Anything unparseable or unexpected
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

# opencode run: only these agents, flags and exactly one prompt. The runner
# always needs the user's approval; builder/debugger run on an approved plan.
# --auto/--model/--file/--worktree/--continue/--fork are denied: they skip
# approvals, swap the model, attach files or pick an unknown session/tree.
OPENCODE_AGENTS = {"builder", "debugger", "runner"}
OPENCODE_VALUE_FLAGS = {"--agent", "--title", "--session", "-s", "--format"}
OPENCODE_FORMATS = {"default", "json"}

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
        " You are read-only. Delegate the work to an OpenCode agent via opencode run."}}))
    sys.exit(0)


def ask():
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason":
            "architect-guard: user approval required (push, PR, runner command)."}}))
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
    if sub == "switch":
        # create or resume a <type>/<slug> branch; never main/master or other flags
        rest = args[2:] if args[1:2] == ["-c"] else args[1:]
        if len(rest) == 1 and BRANCH_RE.fullmatch(rest[0]):
            return None
        return "git switch is only allowed as: git switch [-c] <type>/<slug>"
    return "git %s is not read-only" % sub


def check_opencode_run(args):
    agent, prompts = None, 0
    i = 0
    while i < len(args):
        a = args[i]
        name, sep, value = a.partition("=")
        if name in OPENCODE_VALUE_FLAGS:
            if not sep:
                if i + 1 >= len(args):
                    return "opencode run %s needs a value" % name
                value = args[i + 1]
                i += 1
            if name == "--agent":
                if agent is not None:
                    return "opencode run --agent given twice"
                agent = value
            elif name == "--format" and value not in OPENCODE_FORMATS:
                return "opencode run --format must be default or json"
        elif a.startswith("-"):
            return "opencode run %s is not allowed" % a
        else:
            prompts += 1
        i += 1
    if agent not in OPENCODE_AGENTS:
        return "opencode run needs --agent builder, debugger or runner"
    if prompts != 1:
        return "opencode run needs exactly one quoted prompt argument"
    return ASK if agent == "runner" else None


def check_opencode(args):
    if args in (["--version"], ["-v"], ["debug", "agents"], ["reload"]):
        return None
    if args[:1] == ["run"]:
        return check_opencode_run(args[1:])
    return "opencode: only run (builder/debugger/runner), reload, --version and debug agents"


# Read-only helper CLIs. Only the exact shapes below are allowed: help for the
# bare tool or one single subcommand, --skill, and the listed read subcommands
# with a small set of flags. Everything else (run, send, keys, kill, extra
# positionals, unknown flags) is denied.
HC_READ_FLAGS = {"--table", "--all", "--json"}
HERDR_SOURCES = {"visible", "recent", "recent-unwrapped", "detection"}


def scan(args, value_flags=(), bool_flags=()):
    """Return (positionals, flags) or None on an unknown/duplicated/malformed flag."""
    positional, flags = [], {}
    i = 0
    while i < len(args):
        a = args[i]
        if a in bool_flags:
            if a in flags:
                return None
            flags[a] = True
            i += 1
        elif a in value_flags:
            if a in flags or i + 1 >= len(args) or args[i + 1].startswith("-"):
                return None
            flags[a] = args[i + 1]
            i += 2
        elif a.startswith("-"):
            return None
        else:
            positional.append(a)
            i += 1
    return positional, flags


def help_only(args):
    """Allow `tool --help` and `tool <single subcommand> --help`, nothing else."""
    return args[-1:] == ["--help"] and (len(args) == 1 or
                                        (len(args) == 2 and not args[0].startswith("-")))


def check_hc(args):
    if help_only(args) or args == ["--skill"]:
        return None
    pos = flags = None
    if args[:1] in (["ls"], ["templates"]):
        pos, flags = scan(args[1:], bool_flags=HC_READ_FLAGS if args[0] == "ls" else {"--json"})
        ok = pos == []
    elif args[:2] == ["machine", "ls"]:
        pos, flags = scan(args[2:], bool_flags={"--json"})
        ok = pos == []
    elif args[:1] == ["get"]:
        pos, flags = scan(args[1:], bool_flags={"--json"})
        ok = pos is not None and len(pos) == 1
    elif args[:1] == ["read"]:
        pos, flags = scan(args[1:], value_flags={"--lines"}, bool_flags={"--json"})
        ok = pos is not None and len(pos) == 1 and re.fullmatch(r"[0-9]+", flags.get("--lines", "0"))
    else:
        ok = False
    return None if ok else "hc: only read-only subcommands are allowed"


def check_herdr_app(args):
    if help_only(args) or args in (["--skill"], ["ls"], ["status"], ["commands"]):
        return None
    return "herdr-app: only read-only subcommands are allowed"


def check_herdr(args):
    if help_only(args) or args in (["--skill"], ["status"]):
        return None
    sub = args[:2]
    if sub in (["agent", "list"], ["pane", "list"]):
        pos, flags = scan(args[2:], value_flags={"--workspace"})
        ok = pos == []
    elif sub == ["agent", "get"]:
        pos, flags = scan(args[2:], value_flags={"--workspace"})
        ok = pos is not None and len(pos) == 1
    elif sub in (["agent", "read"], ["pane", "read"]):
        pos, flags = scan(args[2:], value_flags={"--lines", "--source"})
        ok = (pos is not None and len(pos) == 1
              and re.fullmatch(r"[0-9]+", flags.get("--lines", "0"))
              and flags.get("--source", "visible") in HERDR_SOURCES)
    else:
        ok = False
    return None if ok else "herdr: only read-only subcommands are allowed"


def check(seg):
    """Return None to allow, ASK to prompt, or a deny reason string."""
    head, args = seg[0], seg[1:]
    if any(a.startswith(BAD_FLAGS) for a in args):
        return "write-capable flag in %s" % head
    if any(".env" in a and not a.endswith(".example") for a in args):
        return "reading .env files is forbidden"
    if head == "git":
        return check_git(args)
    if head == "opencode":
        return check_opencode(args)
    if head == "gh":
        return check_gh(args)
    if head == "hc":
        return check_hc(args)
    if head == "herdr-app":
        return check_herdr_app(args)
    if head == "herdr":
        return check_herdr(args)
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
                deny("a push, PR-create or runner command must run alone, without pipes, && or ;.")
            ask()
    except SystemExit:
        raise
    except Exception as e:  # fail closed
        deny("could not parse command (%s)." % e)
    sys.exit(0)


if __name__ == "__main__":
    main()
