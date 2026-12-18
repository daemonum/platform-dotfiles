#!/usr/bin/python3 -I
"""PreToolUse guard for the Facilitator session.

Claude may only READ, hand work to agents as visible hc terminals
(`hc run ... -- opencode ...` / `claude ...`), manage the worktrees those agents
run in (`git worktree add/remove`), use read-only hc/herdr commands, and, with
the user's approval, ship a branch. Every Bash command is parsed with shlex;
each pipeline segment must match the allowlist below or the call is denied.
A single-segment `git push -u origin <branch>`, `gh pr create --base
<main|master> --head <branch> ...`, `git worktree remove ...` or an hc runner
command returns "ask" so the user gets a permission prompt. Anything
unparseable or unexpected is denied (fail closed). Merging is always denied.
"""
import json
import os
import re
import shlex
import sys

SEPARATORS = {"|", "&&", "||", ";"}

GIT_READ = {"status", "diff", "log", "show", "rev-parse", "rev-list",
            "merge-base", "ls-files", "ls-tree", "blame", "shortlog",
            "describe", "cat-file", "grep"}
GIT_BRANCH_FLAGS = {"--show-current", "--list", "-a", "-r", "-v", "-vv", "--all"}

# Branch names: <type>/<kebab-slug>, never agent/. Always checked with fullmatch.
BRANCH_RE = re.compile(r"\A(feature|fix|chore|refactor|docs)/[a-z0-9]+(-[a-z0-9]+)*\Z")
BASES = {"main", "master"}

# Agents that run as visible hc terminals. hc names are unique across live terminals:
# ROLE or ROLE-SLUG, the role matching the command.
AGENT_NAME_RE = re.compile(
    r"\A(builder|debugger|runner|reviewer)(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?\Z")
# Claude flags that would skip prompts or pick a session: never allowed here.
REVIEWER_DENY = {"--dangerously-skip-permissions", "--permission-mode", "-p", "--print"}


# A path component that cannot escape, or hide, the allowed location.
def seg_ok(seg, chars=r"[A-Za-z0-9._-]+"):
    return bool(re.fullmatch(chars, seg)) and seg not in (".", "..")


def is_flag(text):
    """True when a token reads as a flag after any leading whitespace."""
    return text.lstrip().startswith("-")


HOME = os.path.expanduser("~")


def home_rest(path):
    """Path below the real HOME (``~`` or its absolute form), or None."""
    if path.startswith("~/"):
        return path[2:]
    if path.startswith(HOME + "/"):
        return path[len(HOME) + 1:]
    return None


def agent_role(name):
    """ROLE from an hc agent name (ROLE or ROLE-SLUG, at most 32 chars), else None."""
    if len(name) > 32:
        return None
    match = AGENT_NAME_RE.fullmatch(name)
    return match.group(1) if match else None


def is_worktree_path(path):
    """HOME/.herdr/worktrees/REPO/SLUG, REPO and SLUG of [a-z0-9._-]."""
    rest = home_rest(path)
    if rest is None:
        return False
    parts = rest.split("/")
    return (len(parts) == 4 and parts[0] == ".herdr" and parts[1] == "worktrees"
            and all(seg_ok(p, r"[a-z0-9._-]+") for p in parts[2:]))


def is_cwd(path):
    """HOME/Code/... or HOME/.herdr/worktrees/..., no .. components.

    Symlinks are not resolved: cwd is not a write, so a lexical check is enough.
    """
    rest = home_rest(path)
    if rest is None:
        return False
    parts = rest.split("/")
    if parts[0] == "Code":
        tail = parts[1:]
    elif parts[:2] == [".herdr", "worktrees"]:
        tail = parts[2:]
    else:
        return False
    return bool(tail) and all(seg_ok(p) for p in tail)


def is_shot_path(path):
    """/private/tmp/claude-DIGITS/... ending in .png, no .. components."""
    match = re.fullmatch(r"/private/tmp/claude-[0-9]+/(.+)", path)
    if not match:
        return False
    parts = match.group(1).split("/")
    if not all(seg_ok(p) for p in parts):
        return False
    return parts[-1].endswith(".png") and len(parts[-1]) > 4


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
             "date", "which", "basename", "dirname", "realpath", "readlink",
             "du", "df", "cut", "tr", "column", "nl", "comm", "diff", "stat",
             "cd", "true", "echo"}
BAD_FLAGS = ("--pre", "--fix", "--report-path")

# Sentinel returned by check_* when the command needs a permission prompt.
ASK = object()


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "architect-guard: " + reason +
        " You are read-only. Delegate the work to an agent via hc run."}}))
    sys.exit(0)


def ask():
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason":
            "architect-guard: user approval required (push, PR, worktree remove, runner command)."}}))
    sys.exit(0)


def tokenize(cmd):
    lex = shlex.shlex(cmd, posix=True, punctuation_chars="();<>|&\n")
    lex.commenters = ""
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    return list(lex)


EXPAND_DENY = set("{}*?[]$`")


def expansion_denied(cmd):
    """Deny shell expansion outside single quotes: braces, globs, ``$`` and backticks.

    Tilde stays allowed (worktree paths use it). Quotes and backslash escapes are
    tracked so a single-quoted prompt such as ``'a {b} $c'`` stays literal. An
    unquoted ``#`` starts a comment, and a backslash-newline is a line continuation.
    """
    quote = None
    i = 0
    while i < len(cmd):
        c = cmd[i]
        if c == "\r":
            return "carriage returns are not allowed"
        if quote == "'":
            if c == "'":
                quote = None
            i += 1
            continue
        if c == "\\":
            if i + 1 < len(cmd) and cmd[i + 1] == "\n":
                return "line continuation (backslash-newline) is not allowed"
            i += 2
            continue
        if c == "'" and quote is None:
            quote = "'"
        elif c == '"':
            quote = None if quote == '"' else '"'
        elif quote is None and c == "#":
            return "comments (#) are not allowed outside quotes"
        elif c in EXPAND_DENY:
            return "shell expansion (%s) is not allowed outside single quotes" % c
        i += 1
    return None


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
            if i + 1 >= len(args) or is_flag(args[i + 1]):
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


GH_READ_GROUPS = {"pr", "issue", "run", "workflow", "release", "repo"}
GH_READ_SUBS = {"view", "list", "status", "checks", "diff"}


def check_gh_api(args):
    """gh api stays read-only: GET only, no fields/input and no graphql."""
    i = 0
    while i < len(args):
        a = args[i]
        low = a.lower()
        if "graphql" in low:
            return "gh api graphql is not allowed"
        if a in ("-f", "-F", "--field", "--raw-field", "--input") or a.startswith(
                ("-f", "-F", "--field", "--raw-field", "--input")):
            return "gh api write fields are not allowed"
        if a in ("-X", "--method") or a.startswith(("-X", "--method=")):
            if a in ("-X", "--method"):
                if i + 1 >= len(args) or is_flag(args[i + 1]):
                    return "gh api %s needs a value" % a
                method = args[i + 1]
                i += 1
            elif a.startswith("--method="):
                method = a.partition("=")[2]
            else:
                method = a[2:].lstrip("=")
            if method.upper() != "GET":
                return "gh api only allows GET"
        i += 1
    return None


def check_gh(args):
    if args[:1] == ["pr"] and args[1:2] and args[1] in GH_PR_READ:
        return None
    if args[:2] == ["pr", "create"]:
        return check_gh_pr_create(args[2:])
    if args[:1] == ["api"]:
        return check_gh_api(args[1:])
    if args[:2] == ["auth", "status"]:
        if any(a in ("-t", "--show-token") or a.startswith("--show-token=")
               for a in args[2:]):
            return "gh auth status --show-token is not allowed"
        return None
    if args[:1] == ["search"] and len(args) >= 2 and not is_flag(args[1]):
        return None
    if (args[:1] and args[0] in GH_READ_GROUPS and args[1:2]
            and args[1] in GH_READ_SUBS):
        return None
    return "gh: only read subcommands, a guarded pr create and GET-only api"


GIT_CONFIG_SCOPE = {"--local", "--global", "--system", "--worktree"}


def check_git_config(args):
    rest = list(args)
    while rest and rest[0] in GIT_CONFIG_SCOPE:
        rest.pop(0)
    if rest == ["--list"]:
        return None
    if len(rest) == 2 and rest[0] == "--get" and not is_flag(rest[1]):
        return None
    return "git config is only allowed as --get <key> or --list"


def check_git(args):
    if not args:
        return "bare git"
    if any(a.startswith("--output") for a in args[1:]):
        return "git --output is not allowed"
    sub = args[0]
    if sub in GIT_READ:
        if sub == "grep" and any(
                a.startswith(("-O", "--open-files-in-pager")) for a in args[1:]):
            return "git grep --open-files-in-pager is not allowed"
        return None
    if sub == "push":
        return check_git_push(args[1:])
    if sub == "branch" and all(a in GIT_BRANCH_FLAGS for a in args[1:]):
        return None
    if sub == "tag":
        rest = args[1:]
        if not rest or (rest[0] in ("-l", "--list")
                        and all(not is_flag(a) for a in rest[1:])):
            return None
        return "git tag is only allowed for listing"
    if sub == "remote":
        rest = args[1:]
        if not rest or all(a in ("-v", "--verbose") for a in rest):
            return None
        if (rest[0] == "show" and len(rest) <= 2
                and all(not is_flag(a) for a in rest[1:])):
            return None
        return "git remote is only allowed as -v or show"
    if sub == "reflog":
        return None if args[1:2] == ["show"] else "git reflog is only allowed with show"
    if sub == "stash":
        if args[1:2] in (["list"], ["show"]):
            return None
        return "git stash is only allowed with list or show"
    if sub == "config":
        return check_git_config(args[1:])
    if sub == "worktree" and args[1:2] == ["list"]:
        return None
    if sub == "worktree" and args[1:2] == ["add"]:
        # One worktree per agent task: add PATH -b BRANCH BASE, nothing else.
        rest = args[2:]
        if (len(rest) == 4 and rest[1] == "-b" and is_worktree_path(rest[0])
                and BRANCH_RE.fullmatch(rest[2]) and rest[3] in BASES):
            return None
        return "git worktree add is only allowed as: git worktree add <HOME>/.herdr/worktrees/REPO/SLUG -b <type>/<slug> <main|master>"
    if sub == "worktree" and args[1:2] == ["remove"]:
        rest = args[2:]
        if len(rest) == 1 and is_worktree_path(rest[0]):
            return ASK
        return "git worktree remove is only allowed as: git worktree remove <HOME>/.herdr/worktrees/REPO/SLUG"
    if sub == "switch":
        # create or resume a <type>/<slug> branch; never main/master or other flags
        rest = args[2:] if args[1:2] == ["-c"] else args[1:]
        if len(rest) == 1 and BRANCH_RE.fullmatch(rest[0]):
            return None
        return "git switch is only allowed as: git switch [-c] <type>/<slug>"
    return "git %s is not read-only" % sub


def prompt_merges(text):
    """True when a runner prompt asks to merge or land work on main/master.

    Fails closed: a negated mention such as "do not merge" is denied too.
    """
    low = text.lower()
    return bool(re.search(
        r"\bmerge(?!-base)\b"
        r"|\bpush\b.*(?:\s|:)(?:main|master)\b"
        r"|\bpush\b.*refs/heads/(?:main|master)\b"
        r"|--no-verify"
        r"|\ballow_main\b"
        r"|hookspath"
        r"|\bgh\s+(?:alias|extension)\b",
        low))


def check_opencode_run(args):
    agent, prompts = None, []
    i = 0
    while i < len(args):
        a = args[i]
        name, sep, value = a.partition("=")
        if name in OPENCODE_VALUE_FLAGS:
            if not sep:
                if i + 1 >= len(args) or is_flag(args[i + 1]):
                    return "opencode run %s needs a value" % name
                value = args[i + 1]
                i += 1
            if name == "--agent":
                if agent is not None:
                    return "opencode run --agent given twice"
                agent = value
            elif name == "--format" and value not in OPENCODE_FORMATS:
                return "opencode run --format must be default or json"
        elif is_flag(a):
            return "opencode run %s is not allowed" % a
        else:
            prompts.append(a)
        i += 1
    if agent not in OPENCODE_AGENTS:
        return "opencode run needs --agent builder, debugger or runner"
    if len(prompts) != 1:
        return "opencode run needs exactly one quoted prompt argument"
    if agent == "runner" and prompt_merges(prompts[0]):
        return "runner prompts may not merge (git merge, gh pr merge, gh api merge)"
    return ASK if agent == "runner" else None


def check_opencode(args):
    if args in (["--version"], ["-v"], ["debug", "agents"], ["reload"]):
        return None
    if args[:1] == ["run"]:
        return check_opencode_run(args[1:])
    return "opencode: only run (builder/debugger/runner), reload, --version and debug agents"


def agent_named(args, name):
    """Is --agent NAME (or --agent=NAME) in an `opencode run` argument list?"""
    for i, a in enumerate(args):
        if a == "--agent" and i + 1 < len(args) and args[i + 1] == name:
            return True
        if a == "--agent=" + name:
            return True
    return False


def prompt_ok(text):
    """One non-empty prompt that opencode/claude will not read as a flag."""
    return bool(text) and not is_flag(text)


def only_flags(args, value_flags):
    """True when args use just these flags, each with a value, and a prompt."""
    i = 0
    while i < len(args):
        name, sep, _ = args[i].partition("=")
        if name in value_flags:
            i += 1 if sep else 2
        elif is_flag(args[i]):
            return False
        else:
            i += 1
    return True


def check_hc_agent(name, cmd):
    """The command after `hc run ... --` must match the agent's name."""
    if not cmd:
        return "hc run needs a command after --"
    if name in ("builder", "debugger", "runner"):
        if cmd[:2] != ["opencode", "run"]:
            return "%s must run: opencode run --agent %s <prompt>" % (name, name)
        decision = check_opencode_run(cmd[2:])
        if decision is not None and decision is not ASK:
            return decision
        if not only_flags(cmd[2:], {"--agent", "--format"}):
            return "%s only takes --agent and --format" % name
        if not agent_named(cmd[2:], name):
            return "hc run --name %s must run opencode run --agent %s" % (name, name)
        return ASK if name == "runner" else None
    # reviewer: claude --agent reviewer PROMPT, with no other flags at all.
    if (len(cmd) == 4 and cmd[:3] == ["claude", "--agent", "reviewer"]
            and prompt_ok(cmd[3]) and not any(a in REVIEWER_DENY for a in cmd)):
        return None
    return "reviewer must run: claude --agent reviewer <prompt>"


def check_hc_run(args):
    """hc run, one visible agent terminal: worktree, and a branch label except for the runner."""
    i, values, seen = 0, {}, set()
    while i < len(args) and args[i] != "--":
        a = args[i]
        if a == "--bg":
            if a in seen:
                return "hc run --bg given twice"
            seen.add(a)
            i += 1
        elif a == "--no-notify":
            if a in seen:
                return "hc run --no-notify given twice"
            seen.add(a)
            i += 1
        elif a in ("--name", "--cwd", "--label"):
            if a in seen or i + 1 >= len(args) or not prompt_ok(args[i + 1]):
                return "hc run %s needs one value" % a
            seen.add(a)
            values[a] = args[i + 1]
            i += 2
        else:
            return "hc run %s is not allowed" % a
    if i >= len(args) or args[i] != "--":
        return "hc run needs -- before the agent command"
    if "--bg" not in seen:
        return "hc run --bg is required for agents"
    name = values.get("--name")
    role = agent_role(name) if name else None
    required = {"--name", "--cwd"} if role == "runner" else {"--name", "--cwd", "--label"}
    if not required <= seen:
        return "hc run needs --name and --cwd, plus --label branch=<branch> for builder, debugger and reviewer"
    if role is None:
        return "hc run --name must be ROLE or ROLE-SLUG (builder, debugger, runner or reviewer; lowercase kebab slug, at most 32 chars)"
    if not is_cwd(values["--cwd"]):
        return "hc run --cwd must be under ~/Code/ or ~/.herdr/worktrees/"
    label = values.get("--label")
    if label is not None and (not label.startswith("branch=")
                              or not BRANCH_RE.fullmatch(label[len("branch="):])):
        return "hc run --label must be branch=<type>/<slug>"
    return check_hc_agent(role, args[i + 1:])


def check_hc_wait(args):
    if args[:1] == ["--children"]:
        if len(args) < 2 or args[1] not in ("all", "any"):
            return "hc wait --children needs all or any"
        rest = args[2:]
    else:
        if not args or agent_role(args[0]) is None:
            return "hc wait needs builder, debugger, runner or reviewer (ROLE or ROLE-SLUG) or --children"
        rest = args[1:]
    if rest and (len(rest) != 2 or rest[0] != "--timeout"
                 or not re.fullmatch(r"[0-9]+", rest[1])):
        return "hc wait only takes --timeout <seconds>"
    return None


def check_hc_send(args):
    pos, flags = scan(args, value_flags={"--if", "--timeout"}, bool_flags={"--wait"})
    if pos is None or len(pos) != 2 or agent_role(pos[0]) is None:
        return "hc send needs <agent> <text> and no --force"
    if not pos[1] or is_flag(pos[1]):
        return "hc send needs exactly one text argument"
    if flags.get("--if", "idle") not in ("idle", "working"):
        return "hc send --if must be idle or working"
    if not re.fullmatch(r"[0-9]+", flags.get("--timeout", "0")):
        return "hc send --timeout needs digits"
    return None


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
            if a in flags or i + 1 >= len(args) or is_flag(args[i + 1]):
                return None
            flags[a] = args[i + 1]
            i += 2
        elif is_flag(a):
            return None
        else:
            positional.append(a)
            i += 1
    return positional, flags


def help_only(args):
    """Allow `tool --help` and `tool <single subcommand> --help`, nothing else."""
    return args[-1:] == ["--help"] and (len(args) == 1 or
                                        (len(args) == 2 and not is_flag(args[0])))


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
    elif args[:1] == ["run"]:
        return check_hc_run(args[1:])
    elif args[:1] == ["wait"]:
        return check_hc_wait(args[1:])
    elif args[:1] == ["send"]:
        return check_hc_send(args[1:])
    elif args[:1] in (["kill"], ["rm"]):
        ok = len(args) == 2 and agent_role(args[1]) is not None
    else:
        ok = False
    return None if ok else "hc: only read-only subcommands are allowed"


def check_herdr_app(args):
    if help_only(args) or args in (["--skill"], ["ls"], ["status"], ["commands"]):
        return None
    if args[:1] == ["shot"] and len(args) == 2 and is_shot_path(args[1]):
        return None
    return "herdr-app: only read-only subcommands and a scratch-folder shot are allowed"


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


SED_BOOL_FLAGS = {"-n", "-E", "-r", "-u", "-z", "-s", "--quiet", "--silent",
                  "--regexp-extended", "--unbuffered", "--zero-terminated",
                  "--separate", "--sandbox", "--posix", "--debug",
                  "--follow-symlinks"}
FIND_DENY = ("-delete", "-exec", "-ok", "-fprint", "-fls")
AWK_BOOL_FLAGS = {"--posix", "--traditional", "--re-interval", "--sandbox",
                  "--csv", "--lint", "--lint-old", "--bignum",
                  "--characters-as-bytes", "--use-lc-numeric",
                  "--non-decimal-data", "--version", "--help"}


def sed_script_unsafe(script):
    """True when a sed script uses w/W/e or cannot be parsed (fail closed)."""
    i, n = 0, len(script)
    while i < n:
        c = script[i]
        if c in " \t\n;{}":
            i += 1
        elif c == "#":
            while i < n and script[i] != "\n":
                i += 1
        elif c.isdigit():
            while i < n and script[i].isdigit():
                i += 1
        elif c in "$~+!,":
            i += 1
        elif c == "/":
            i += 1
            while i < n and script[i] != "/":
                if script[i] == "\\":
                    i += 1
                i += 1
            if i >= n:
                return True
            i += 1
        elif c == "\\":
            if i + 1 >= n:
                return True
            delim = script[i + 1]
            i += 2
            while i < n and script[i] != delim:
                if script[i] == "\\":
                    i += 1
                i += 1
            if i >= n:
                return True
            i += 1
        elif c in "wWe":
            return True
        elif c in "sy":
            if i + 1 >= n:
                return True
            delim = script[i + 1]
            if delim in ("\\", "\n", ""):
                return True
            i += 2
            for _ in range(2):
                while i < n and script[i] != delim:
                    if script[i] == "\\":
                        i += 1
                    i += 1
                if i >= n:
                    return True
                i += 1
            if c == "s":
                while i < n and script[i] not in ";\n \t}":
                    if script[i] in "wWe":
                        return True
                    i += 1
        elif c in "aic":
            while i < n and script[i] != "\n":
                i += 1
        elif c in ":btT":
            while i < n and script[i] not in ";\n":
                i += 1
        elif c.isalpha() or c in "={}":
            i += 1
        else:
            return True
    return False


def check_sed(args):
    scripts, positionals = [], []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            positionals.extend(args[i + 1:])
            break
        if a.startswith("--"):
            name, sep, val = a.partition("=")
            if name == "--in-place":
                return "sed --in-place is not allowed"
            if name == "--file":
                return "sed --file is not allowed"
            if name == "--expression":
                if sep:
                    scripts.append(val)
                elif i + 1 >= len(args):
                    return "sed --expression needs a script"
                else:
                    i += 1
                    scripts.append(args[i])
            elif name == "--line-length":
                if not sep:
                    if i + 1 >= len(args):
                        return "sed --line-length needs a value"
                    i += 1
            elif a in SED_BOOL_FLAGS:
                pass
            else:
                return "sed %s is not allowed" % a
        elif a.startswith("-") and a != "-":
            j = 1
            while j < len(a):
                c = a[j]
                if c == "i":
                    return "sed -i is not allowed"
                if c == "f":
                    return "sed -f is not allowed"
                if c == "e":
                    rest = a[j + 1:]
                    if rest:
                        scripts.append(rest)
                    else:
                        if i + 1 >= len(args):
                            return "sed -e needs a script"
                        i += 1
                        scripts.append(args[i])
                    break
                if c == "l":
                    if j + 1 < len(a):
                        break
                    if i + 1 >= len(args):
                        return "sed -l needs a value"
                    i += 1
                    break
                if c in "nErsuz":
                    j += 1
                    continue
                return "sed -%s is not allowed" % c
        else:
            positionals.append(a)
        i += 1
    if not scripts:
        if not positionals:
            return "sed needs a script"
        scripts.append(positionals[0])
        positionals = positionals[1:]
    if any(sed_script_unsafe(s) for s in scripts):
        return "sed script may write files or run commands"
    return None


def check_awk(args):
    programs, positionals = [], []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            positionals.extend(args[i + 1:])
            break
        if a.startswith("--"):
            name, sep, val = a.partition("=")
            if name == "--file":
                return "awk --file is not allowed"
            if name in ("--field-separator", "--assign"):
                if not sep:
                    if i + 1 >= len(args) or is_flag(args[i + 1]):
                        return "awk %s needs a value" % name
                    i += 1
            elif a in AWK_BOOL_FLAGS:
                pass
            else:
                return "awk %s is not allowed" % a
        elif a.startswith("-") and a != "-":
            c = a[1]
            if c == "f":
                return "awk -f is not allowed"
            if c in "Fv":
                if len(a) == 2:
                    if i + 1 >= len(args) or is_flag(args[i + 1]):
                        return "awk -%s needs a value" % c
                    i += 1
            else:
                return "awk %s is not allowed" % a
        else:
            positionals.append(a)
        i += 1
    if not programs:
        if not positionals:
            return "awk needs a program"
        programs.append(positionals[0])
    for program in programs:
        low = program.lower()
        if any(bad in low for bad in ("system", ">", "|", "getline")):
            return "awk program may run commands or write files"
    return None


def check_sort(args):
    if any(a.startswith(("-o", "--output")) for a in args):
        return "sort output file is not allowed"
    return None


def check_uniq(args):
    positionals = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-f", "-s", "-w", "--skip-fields", "--skip-chars", "--check-chars"):
            if i + 1 >= len(args) or is_flag(args[i + 1]):
                return "uniq %s needs a value" % a
            i += 2
            continue
        if a.startswith("-") and a != "-":
            i += 1
            continue
        positionals.append(a)
        i += 1
    if len(positionals) > 1:
        return "uniq output file is not allowed"
    return None


def check_find(args):
    if any(a.startswith(FIND_DENY) for a in args):
        return "find delete/exec/output actions are not allowed"
    return None


def check_file(args):
    if any(a in ("-C", "--compile") or a.startswith("--compile=") for a in args):
        return "file --compile writes a magic file"
    return None


def check_tree(args):
    if any(a.startswith(("-o", "--output")) for a in args):
        return "tree output file is not allowed"
    return None


def check_kubectl(args):
    if not args:
        return "bare kubectl"
    sub, rest = args[0], args[1:]
    if any(a == "--raw" or a.startswith("--raw=") for a in rest):
        return "kubectl --raw is not allowed"
    if sub in ("get", "describe"):
        for a in rest:
            low = a.lower()
            if "secret" in low:
                return "reading Kubernetes secrets is forbidden"
            if low == "all" or "all" in low.split(","):
                return "kubectl %s all is not allowed" % sub
        return None
    if sub in {"logs", "top", "explain", "api-resources", "version"}:
        return None
    if sub == "config":
        if rest[:1] == ["view"]:
            return None
        if rest[:1] in (["get-contexts"], ["current-context"]):
            return None
        return "kubectl config is only allowed as view, get-contexts or current-context"
    return "kubectl %s is not read-only" % sub


def check_helm(args):
    if not args:
        return "bare helm"
    sub, rest = args[0], args[1:]
    if sub in {"list", "status", "history", "show"}:
        return None
    if sub == "get":
        if rest[:1] in (["notes"], ["metadata"]):
            return None
        return "helm get is only allowed for notes or metadata"
    return "helm %s is not read-only" % sub


def check_flux(args):
    if args[:1] and args[0] in {"get", "stats", "version", "logs"}:
        return None
    return "flux: only get, stats, version and logs are allowed"


def check_talosctl(args):
    if not args:
        return "bare talosctl"
    sub = args[0]
    if sub not in {"get", "logs", "version", "health", "dmesg", "services",
                   "containers"}:
        return "talosctl %s is not read-only" % sub
    if sub == "get" and any("secret" in a.lower() for a in args[1:]):
        return "reading Talos secrets is forbidden"
    return None


def check_terraform(tool, args):
    if not args:
        return "bare %s" % tool
    sub, rest = args[0], args[1:]
    if sub == "plan":
        if any(a.startswith(("-out", "--out")) for a in rest):
            return "%s plan -out is not allowed" % tool
        return None
    if sub == "show":
        if any(a.startswith(("-json", "--json")) for a in rest):
            return "%s show -json is not allowed" % tool
        return None
    if sub in {"validate", "version"}:
        return None
    if sub == "providers":
        if any(not is_flag(a) for a in rest):
            return "%s providers only lists providers" % tool
        return None
    if sub == "output":
        if any(a.startswith(("-json", "--json", "-raw", "--raw")) for a in rest):
            return "%s output -json/-raw is not allowed" % tool
        return None
    if sub == "fmt":
        if not any(a == "-check" for a in rest):
            return "%s fmt is only allowed with -check" % tool
        for a in rest:
            if a.startswith("-") and a not in (
                    "-check", "-diff", "-list", "-recursive", "-no-color",
                    "-compact-warnings", "-write=false"):
                return "%s fmt %s is not allowed" % (tool, a)
        return None
    return "%s %s is not read-only" % (tool, sub)


def check(seg):
    """Return None to allow, ASK to prompt, or a deny reason string."""
    head, args = seg[0], seg[1:]
    if any(a.lstrip().startswith(BAD_FLAGS) for a in args):
        return "write-capable flag in %s" % head
    if any(".env" in a and not a.endswith(".example") for a in args):
        return "reading .env files is forbidden"
    if any(".tfstate" in a for a in args):
        return "reading state files is forbidden"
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
    if head == "sed":
        return check_sed(args)
    if head == "awk":
        return check_awk(args)
    if head == "sort":
        return check_sort(args)
    if head == "uniq":
        return check_uniq(args)
    if head == "yq":
        if any(a == "-i" or a.startswith(("-i", "--inplace", "--in-place"))
               for a in args):
            return "yq in-place edit is not allowed"
        return None
    if head == "find":
        return check_find(args)
    if head == "file":
        return check_file(args)
    if head == "tree":
        return check_tree(args)
    if head == "kubectl":
        return check_kubectl(args)
    if head == "helm":
        return check_helm(args)
    if head == "flux":
        return check_flux(args)
    if head == "talosctl":
        return check_talosctl(args)
    if head in ("tofu", "terraform"):
        return check_terraform(head, args)
    if head in READ_ONLY:
        return None
    return "%s is not on the architect allowlist" % head


def main():
    try:
        data = json.load(sys.stdin)
        cmd = data["tool_input"]["command"]
        bad = expansion_denied(cmd)
        if bad:
            deny(bad + ".")
        segs = list(segments(tokenize(cmd)))
        asking = False
        for seg in segs:
            decision = check(seg)
            if decision is ASK:
                asking = True
            elif decision:
                deny(decision + ".")
        if any(seg[:2] == ["hc", "run"] for seg in segs) and len(segs) != 1:
            deny("hc run must be a single command, without pipes, && or ;.")
        if asking:
            if len(segs) != 1:
                deny("a push, PR-create, worktree-remove or runner command must run alone, without pipes, && or ;.")
            ask()
    except SystemExit:
        raise
    except Exception as e:  # fail closed
        deny("could not parse command (%s)." % e)
    sys.exit(0)


if __name__ == "__main__":
    main()
