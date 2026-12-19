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


def secret_path(arg):
    """Deny arguments that name credential or secret files (case-insensitive)."""
    low = arg.lower()
    if ".env" in low and not low.endswith(".example"):
        return "reading .env files is forbidden"
    if ".tfstate" in low:
        return "reading state files is forbidden"
    if ".tfvars" in low:
        return "reading tfvars files is forbidden"
    parts = [p for p in low.replace("=", "/").split("/") if p]
    base = parts[-1] if parts else low

    def has_path(*seq):
        n = len(seq)
        return any(tuple(parts[i:i + n]) == seq
                   for i in range(len(parts) - n + 1))

    if has_path(".config", "opencode"):
        i = next(k for k in range(len(parts) - 1)
                 if parts[k:k + 2] == [".config", "opencode"])
        tail = parts[i + 2:]
        allowed = (".." not in parts
                   and (tail[:1] == ["agents"]
                        or tail in (["agents.md"], ["opencode.json"])))
        if not allowed:
            return "reading opencode config is forbidden"
    if ".git-credentials" in parts or has_path(".config", "git", "credentials"):
        return "reading git credentials is forbidden"
    if has_path(".local", "share", "opencode"):
        return "reading opencode data is forbidden"
    if has_path(".claude", ".credentials.json") or ".claude.json" in parts:
        return "reading Claude credentials is forbidden"
    if ".terraform.d" in parts:
        return "reading Terraform config is forbidden"
    if any(p in (".npmrc", ".pypirc", ".vault-token") for p in parts):
        return "reading credential files is forbidden"
    if ".gnupg" in parts:
        return "reading GPG keys is forbidden"
    if any(p == ".kube" or p.lstrip("-").startswith("kubeconfig") for p in parts):
        return "reading kube config is forbidden"
    if any(p == ".talos" or p.lstrip("-").startswith("talosconfig") for p in parts):
        return "reading Talos config is forbidden"
    if any(p == ".ssh" for p in parts):
        return "reading SSH keys is forbidden"
    if any(p in (".netrc", "_netrc") for p in parts):
        return "reading netrc is forbidden"
    if ".docker" in parts:
        return "reading Docker config is forbidden"
    if "sops/age" in low or ".config/sops" in low or "sops" in parts:
        return "reading SOPS/age keys is forbidden"
    if (base.startswith(("age-key", "age_key", "age.key", "agekey"))
            or base.endswith((".agekey", ".age-key"))):
        return "reading age keys is forbidden"
    if base == "keys.txt" and any(p in (".age", "age", "sops") for p in parts):
        return "reading age keys is forbidden"
    if any(p == ".aws" for p in parts):
        return "reading AWS config is forbidden"
    if ".config" in parts and "gh" in parts:
        return "reading gh hosts config is forbidden"
    return None


ENV_ACCESS_RE = re.compile(r"(?i)(?<![A-Za-z0-9_])\$?(?:strenv|env)\b")


def env_access(text):
    return "environ" in text.lower() or bool(ENV_ACCESS_RE.search(text))


def parse_flags(args, tool, short_bool="", short_value="",
                long_bool=(), long_value=()):
    """Parse args against a strict allowlist; return (positionals, values) or reason."""
    long_bool, long_value = set(long_bool), set(long_value)
    pos, values = [], []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return "%s -- is not allowed" % tool
        if a.startswith("--"):
            name, sep, value = a.partition("=")
            if name in long_bool:
                if sep:
                    return "%s %s does not take a value" % (tool, name)
                i += 1
            elif name in long_value:
                if not sep:
                    if i + 1 >= len(args):
                        return "%s %s needs a value" % (tool, name)
                    value = args[i + 1]
                    i += 2
                else:
                    i += 1
                values.append((name, value))
            else:
                return "%s %s is not allowed" % (tool, a)
        elif a.startswith("-") and a != "-":
            j = 1
            while j < len(a):
                c = a[j]
                if c in short_bool:
                    j += 1
                elif c in short_value:
                    rest = a[j + 1:]
                    if rest:
                        value = rest
                    else:
                        if i + 1 >= len(args):
                            return "%s -%s needs a value" % (tool, c)
                        value = args[i + 1]
                        i += 1
                    values.append(("-" + c, value))
                    j = len(a)
                else:
                    return "%s -%s is not allowed" % (tool, c)
            i += 1
        else:
            pos.append(a)
            i += 1
    return pos, values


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


RECURSIVE_HIDDEN_OK = {".claude", ".herdr", ".github", ".git"}


def recursive_path_ok(path):
    """None when a recursive tool path stays in an allowed tree and names no hidden folder."""
    if not path:
        return "recursive tools need a non-empty path"
    if path.startswith("~") or path.startswith("/"):
        if not is_cwd(path):
            return "recursive tools may only search inside ~/Code or ~/.herdr/worktrees"
    elif ".." in path.split("/"):
        return "recursive paths may not contain .."
    for part in path.split("/"):
        if (part.startswith(".") and part not in (".", "..")
                and part not in RECURSIVE_HIDDEN_OK):
            return "recursive tools may not search hidden paths (%s)" % part
    return None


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

# Returned by check_* when the command needs a permission prompt.
class Ask:
    def __init__(self, reason=None):
        self.reason = reason or "needs your approval before it runs."


def runner_reason(prompt):
    text = " ".join(prompt.split())
    if len(text) > 600:
        text = text[:600] + " (shortened; read the full command above)"
    return "starts a runner agent with this task: " + text


def make_ask(build):
    """Build an Ask reason; any failure still asks with the generic message."""
    try:
        return Ask(build())
    except Exception:
        return Ask()


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "architect-guard: " + reason +
        " You are read-only. Delegate the work to an agent via hc run."}}))
    sys.exit(0)


def ask(reason=None):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason":
            "architect-guard: " + (reason or "needs your approval before it runs.")}}))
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


def strip_allowed_redirects(tokens):
    """Drop only exact 2>&1 and 2>/dev/null redirection token triples."""
    out = []
    i = 0
    while i < len(tokens):
        if (i > 0 and tokens[i - 1] not in SEPARATORS and tokens[i] == "2"
                and i + 2 < len(tokens)
                and ((tokens[i + 1] == ">&" and tokens[i + 2] == "1")
                     or (tokens[i + 1] == ">" and tokens[i + 2] == "/dev/null"))):
            i += 3
            continue
        out.append(tokens[i])
        i += 1
    return out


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
    remote = "" if args[1] == "origin" else " via " + args[1]
    return make_ask(lambda: "uploads branch %s to GitHub%s." % (branch, remote))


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
    if head:
        return make_ask(
            lambda: "opens a pull request from %s into %s on GitHub." % (head, base))
    return make_ask(lambda: "opens a pull request into %s on GitHub." % base)


GH_READ_GROUPS = {"pr", "issue", "run", "workflow", "release", "repo"}
GH_READ_SUBS = {"view", "list", "status", "checks", "diff"}


def accept_header_ok(value):
    return value.lower().startswith("accept:")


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
        if a == "-H" or a == "--header":
            if i + 1 >= len(args) or is_flag(args[i + 1]):
                return "gh api %s needs a value" % a
            if not accept_header_ok(args[i + 1]):
                return "gh api headers are only allowed for Accept:"
            i += 1
        elif a.startswith("--header="):
            if not accept_header_ok(a.partition("=")[2]):
                return "gh api headers are only allowed for Accept:"
        elif a.startswith("-H") and not a.startswith("--"):
            if not accept_header_ok(a[2:].lstrip("=")):
                return "gh api headers are only allowed for Accept:"
        elif a.startswith("-") and not a.startswith("--") and "H" in a[1:]:
            idx = a.index("H", 1)
            rest = a[idx + 1:].lstrip("=")
            if not rest:
                if i + 1 >= len(args) or is_flag(args[i + 1]):
                    return "gh api -H needs a value"
                rest = args[i + 1]
                i += 1
            if not accept_header_ok(rest):
                return "gh api headers are only allowed for Accept:"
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


def check_gh_auth_status(args):
    if any(a.startswith("--show-token") or (
            a.startswith("-") and not a.startswith("--") and "t" in a[1:])
           for a in args):
        return "gh auth status --show-token is not allowed"
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            name, sep, value = a.partition("=")
            if name == "--hostname":
                if not sep:
                    if i + 1 >= len(args) or is_flag(args[i + 1]):
                        return "gh auth status --hostname needs a value"
                    i += 1
            elif name == "--active":
                if sep:
                    return "gh auth status --active does not take a value"
            elif name == "--json":
                if not sep:
                    if i + 1 >= len(args) or is_flag(args[i + 1]):
                        return "gh auth status --json needs a value"
                    value = args[i + 1]
                    i += 1
                if value != "hosts":
                    return "gh auth status --json only allows hosts"
            else:
                return "gh auth status %s is not allowed" % a
        elif a.startswith("-") and a != "-":
            j = 1
            while j < len(a):
                c = a[j]
                if c == "h":
                    if j + 1 < len(a):
                        j = len(a)
                    else:
                        if i + 1 >= len(args) or is_flag(args[i + 1]):
                            return "gh auth status -h needs a value"
                        i += 1
                        j = len(a)
                else:
                    return "gh auth status -%s is not allowed" % c
        else:
            return "gh auth status %s is not allowed" % a
        i += 1
    return None


def check_gh_filter_args(args):
    """Deny env access in gh --jq/-q and --template/-t values."""
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            name, sep, value = a.partition("=")
            if name in ("--jq", "--template"):
                if not sep:
                    if i + 1 >= len(args):
                        return "gh %s needs a value" % name
                    value = args[i + 1]
                    i += 2
                else:
                    i += 1
                if env_access(value):
                    return "gh filter program may not access environment variables"
                continue
            i += 1
            continue
        if a.startswith("-") and a != "-":
            j = 1
            consumed_next = False
            while j < len(a):
                c = a[j]
                if c in "qt":
                    if j + 1 < len(a):
                        value = a[j + 1:].lstrip("=")
                    else:
                        if i + 1 >= len(args):
                            return "gh -%s needs a value" % c
                        value = args[i + 1]
                        consumed_next = True
                    if env_access(value):
                        return "gh filter program may not access environment variables"
                    j = len(a)
                else:
                    j += 1
            i += 2 if consumed_next else 1
            continue
        i += 1
    return None


def check_gh_read(sub, rest):
    return check_gh_filter_args(rest)


def check_gh(args):
    for a in args:
        if a == "--web" or a.startswith("--web="):
            return "gh --web is not allowed"
        if re.fullmatch(r"-[A-Za-z]*w[A-Za-z]*", a):
            return "gh -w is not allowed"
    if args[:1] == ["pr"] and args[1:2] and args[1] in GH_PR_READ:
        return check_gh_read(args[1], args[2:])
    if args[:2] == ["pr", "create"]:
        return check_gh_pr_create(args[2:])
    if args[:1] == ["api"]:
        bad = check_gh_api(args[1:])
        if bad:
            return bad
        return check_gh_filter_args(args[1:])
    if args[:2] == ["auth", "status"]:
        return check_gh_auth_status(args[2:])
    if args[:1] == ["search"] and len(args) >= 2 and not is_flag(args[1]):
        return check_gh_filter_args(args[1:])
    if (args[:1] and args[0] in GH_READ_GROUPS and args[1:2]
            and args[1] in GH_READ_SUBS):
        return check_gh_read(args[1], args[2:])
    return "gh: only read subcommands, a guarded pr create and GET-only api"


GIT_CONFIG_SCOPE = {"--local", "--global", "--system", "--worktree"}


GIT_CONFIG_KEYS = {"user.name", "user.email", "init.defaultbranch",
                   "core.editor", "pull.rebase", "push.default"}
BRANCH_CONFIG_RE = re.compile(
    r"\Abranch\.[A-Za-z0-9._/-]+\.(remote|merge)\Z", re.IGNORECASE)


def check_git_config(args):
    rest = list(args)
    while rest and rest[0] in GIT_CONFIG_SCOPE:
        rest.pop(0)
    if (len(rest) == 2 and rest[0] == "--get"
            and not is_flag(rest[1])
            and (rest[1].lower() in GIT_CONFIG_KEYS
                 or BRANCH_CONFIG_RE.fullmatch(rest[1]))):
        return None
    return "git config is only allowed as --get with a safe key"


def external_diff_flag(arg):
    """True for --ext-diff/--textconv or a long-option abbreviation of either."""
    name = arg.partition("=")[0]
    if name == "--text":
        return False
    if len(name) < 3:
        return False
    return "--ext-diff".startswith(name) or "--textconv".startswith(name)


def check_git(args):
    if not args:
        return "bare git"
    if any(a.startswith("--out") for a in args[1:]):
        return "git --output is not allowed"
    sub = args[0]
    if sub in GIT_READ:
        for a in args[1:]:
            if external_diff_flag(a):
                return "git %s %s is not allowed" % (sub, a.partition("=")[0])
        if sub == "grep":
            for a in args[1:]:
                if a.startswith("--o"):
                    return "git grep %s is not allowed" % a
                if (a.startswith("-") and not a.startswith("--") and a != "-"
                        and "O" in a[1:]):
                    return "git grep -O is not allowed"
        if sub == "diff":
            for a in args[1:]:
                name = a.partition("=")[0]
                if (name.startswith("--no-") and "--no-index".startswith(name)) \
                        or name.startswith("--no-index"):
                    return "git diff --no-index is not allowed"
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
            return make_ask(
                lambda: "deletes the working copy at %s (the branch stays)." % rest[0])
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
    return make_ask(lambda: runner_reason(prompts[0])) if agent == "runner" else None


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
        if decision is not None and not isinstance(decision, Ask):
            return decision
        if not only_flags(cmd[2:], {"--agent", "--format"}):
            return "%s only takes --agent and --format" % name
        if not agent_named(cmd[2:], name):
            return "hc run --name %s must run opencode run --agent %s" % (name, name)
        if name == "runner":
            return decision if isinstance(decision, Ask) else Ask()
        return None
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
    if agent_role(pos[0]) == "runner":
        return "the architect may never message the runner"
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
        if any(bad in low for bad in ("system", ">", "|", "getline", "@", "environ")):
            return "awk program may run commands, write files, load extensions or read the environment"
    return None


def flag_check(args, tool, spec):
    result = parse_flags(args, tool, spec[0], spec[1], spec[2], spec[3])
    return result if isinstance(result, str) else None


def check_sort(args):
    return flag_check(args, "sort", ("bdfghiMnrsuVz", "kt", (), ()))


def check_uniq(args):
    result = parse_flags(
        args, "uniq", "cdDiuz", "fsw",
        {"--count", "--repeated", "--all-repeated", "--ignore-case",
         "--unique", "--zero-terminated"},
        {"--skip-fields", "--skip-chars", "--check-chars"})
    if isinstance(result, str):
        return result
    if len(result[0]) > 1:
        return "uniq output file is not allowed"
    return None


def check_find(args):
    if any(a.startswith(FIND_DENY) for a in args):
        return "find delete/exec/output actions are not allowed"
    for a in args:
        if is_flag(a):
            continue
        bad = recursive_path_ok(a)
        if bad:
            return bad
    return None


def check_file(args):
    return flag_check(args, "file", ("biL", "", ("--mime-type",), ()))


def check_tree(args):
    result = parse_flags(args, "tree", "adfC", "LIP",
                         ("--noreport", "--dirsfirst"), ())
    if isinstance(result, str):
        return result
    for p in result[0]:
        bad = recursive_path_ok(p)
        if bad:
            return bad
    return None


def check_du(args):
    result = parse_flags(args, "du", "shackmgbx", "d",
                         ("--summarize", "--human-readable", "--total",
                          "--all", "--apparent-size"),
                         ("--max-depth", "--exclude"))
    if isinstance(result, str):
        return result
    for p in result[0]:
        bad = recursive_path_ok(p)
        if bad:
            return bad
    return None


def check_grep(args):
    return flag_check(args, "grep", (
        "ivnwxclLhHEFPqsoaIzb", "emABC",
        {"--ignore-case", "--invert-match", "--line-number", "--word-regexp",
         "--line-regexp", "--count", "--files-with-matches",
         "--files-without-match", "--no-filename", "--with-filename",
         "--extended-regexp", "--fixed-strings", "--perl-regexp", "--quiet",
         "--silent", "--only-matching", "--text", "--byte-offset"},
        {"--regexp", "--max-count", "--after-context", "--before-context",
         "--context", "--include", "--exclude", "--exclude-dir"}))


def check_diff(args):
    return flag_check(args, "diff", (
        "ucqwbiEZysadHNpt", "UCIL",
        {"--brief", "--stat", "--side-by-side", "--ignore-case",
         "--ignore-all-space", "--ignore-space-change", "--ignore-blank-lines",
         "--text", "--normal", "--no-dereference", "--expand-tabs"},
        {"--label"}))


def check_rg(args):
    result = parse_flags(
        args, "rg", "cFHilnoqsSvwx", "ABCegmtT",
        {"--line-number", "--ignore-case", "--case-sensitive", "--smart-case",
         "--fixed-strings", "--word-regexp", "--line-regexp", "--invert-match",
         "--count", "--count-matches", "--files-with-matches",
         "--files-without-match", "--files", "--only-matching", "--quiet",
         "--with-filename", "--no-filename", "--heading", "--no-heading",
         "--json", "--vimgrep"},
        {"--regexp", "--glob", "--iglob", "--max-count", "--after-context",
         "--before-context", "--context", "--type", "--type-not"})
    if isinstance(result, str):
        return result
    pos, values = result
    if any(name in ("-g", "--glob", "--iglob") and not value.startswith("!")
           for name, value in values):
        return "rg globs may only exclude files (!pattern)"
    has_regexp = any(name in ("-e", "--regexp") for name, _ in values)
    paths = pos if (has_regexp or "--files" in args) else pos[1:]
    for p in paths:
        bad = recursive_path_ok(p)
        if bad:
            return bad
    return None


def check_filter_tool(tool, args, short_bool, short_value,
                      long_bool, long_value, long_two):
    long_bool, long_value, long_two = set(long_bool), set(long_value), set(long_two)
    pos = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return "%s -- is not allowed" % tool
        if a.startswith("--"):
            name, sep, value = a.partition("=")
            if name in long_bool:
                if sep:
                    return "%s %s does not take a value" % (tool, name)
                i += 1
            elif name in long_value:
                if not sep:
                    if i + 1 >= len(args):
                        return "%s %s needs a value" % (tool, name)
                    i += 2
                else:
                    i += 1
            elif name in long_two:
                if sep:
                    if i + 1 >= len(args):
                        return "%s %s needs two values" % (tool, name)
                    i += 2
                else:
                    if i + 2 >= len(args):
                        return "%s %s needs two values" % (tool, name)
                    i += 3
            else:
                return "%s %s is not allowed" % (tool, a)
        elif a.startswith("-") and a != "-":
            j = 1
            while j < len(a):
                c = a[j]
                if c in short_bool:
                    j += 1
                elif c in short_value:
                    if j + 1 < len(a):
                        j = len(a)
                    else:
                        if i + 1 >= len(args):
                            return "%s -%s needs a value" % (tool, c)
                        i += 1
                        j = len(a)
                else:
                    return "%s -%s is not allowed" % (tool, c)
            i += 1
        else:
            pos.append(a)
            i += 1
    for p in pos:
        if env_access(p):
            return "%s program may not access environment variables" % tool
    return None


def check_jq(args):
    return check_filter_tool(
        "jq", args, "nrcejsSaMCtRu", "",
        {"--raw-output", "--compact-output", "--join-output", "--exit-status",
         "--null-input", "--slurp", "--sort-keys", "--ascii-output",
         "--monochrome-output", "--color-output", "--tab", "--raw-input",
         "--unbuffered", "--stream", "--seq"},
        {"--indent"},
        {"--arg", "--argjson", "--slurpfile", "--rawfile", "--argfile"})


def check_yq(args):
    return check_filter_tool(
        "yq", args, "nreP", "Iop",
        {"--null-input", "--unwrapScalar", "--prettyPrint", "--exit-status"},
        {"--indent", "--output-format", "--input-format"},
        {"--arg", "--argjson", "--rawfile", "--slurpfile"})


TOOL_FLAGS = {
    "ls": ("aAhl1nFtrSdC", "", ("--all", "--almost-all", "--human-readable",
                                "--long", "--directory"), ()),
    "pwd": ("LP", "", ("--logical", "--physical"), ()),
    "head": ("qv", "nc", ("--quiet", "--silent", "--verbose"),
             ("--lines", "--bytes")),
    "tail": ("qv", "nc", ("--quiet", "--silent", "--verbose"),
             ("--lines", "--bytes")),
    "wc": ("lwcmL", "", ("--lines", "--words", "--bytes", "--chars",
                         "--max-line-length"), ()),
    "cat": ("nbsETvAetu", "", ("--number", "--number-nonblank",
                               "--squeeze-blank", "--show-ends", "--show-tabs",
                               "--show-all", "--show-nonprinting",
                               "--unbuffered"), ()),
    "which": ("as", "", ("--all", "--silent"), ()),
    "basename": ("az", "s", ("--multiple", "--zero"), ("--suffix",)),
    "dirname": ("z", "", ("--zero",), ()),
    "realpath": ("emqsLP", "", (
        "--canonicalize-existing", "--canonicalize-missing", "--quiet",
        "--strip", "--no-symlinks", "--physical", "--logical"), ()),
    "readlink": ("femnqsv", "", (
        "--canonicalize", "--canonicalize-existing", "--canonicalize-missing",
        "--no-newline", "--quiet", "--silent", "--verbose"), ()),
    "du": ("shackmgbx", "d", ("--summarize", "--human-readable", "--total",
                              "--all", "--apparent-size"),
           ("--max-depth", "--exclude")),
    "df": ("hHkmgPailT", "", ("--human-readable", "--print-type", "--all",
                              "--inodes", "--local", "--portability", "--si"),
           ()),
    "cut": ("sn", "dfcb", ("--only-delimited", "--complement"),
            ("--delimiter", "--fields", "--characters", "--bytes",
             "--output-delimiter")),
    "tr": ("cCdstu", "", ("--complement", "--delete", "--squeeze-repeats",
                          "--truncate-set1"), ()),
    "column": ("tx", "sco", ("--table", "--fillrows"),
               ("--separator", "--output-separator")),
    "nl": ("p", "bnwsvilfhd", (), ()),
    "comm": ("123z", "", ("--check-order", "--nocheck-order", "--total",
                          "--zero-terminated"), ("--output-delimiter",)),
    "stat": ("Lft", "c", ("--dereference", "--file-system", "--terse"),
             ("--format", "--printf")),
    "true": ("", "", (), ()),
    "echo": ("neE", "", (), ()),
}


def check_cd(args):
    result = parse_flags(args, "cd", "", "", (), ())
    if isinstance(result, str):
        return result
    pos = result[0]
    if len(pos) != 1 or not is_cwd(pos[0]):
        return "cd is only allowed into ~/Code or ~/.herdr/worktrees paths"
    return None


def check_date(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("+") or re.fullmatch(r"-[uR]+", a):
            i += 1
        elif a == "-r":
            if i + 1 >= len(args) or is_flag(args[i + 1]):
                return "date -r needs a file"
            i += 2
        else:
            return "date only allows +FORMAT, -u, -R or -r FILE"
    return None


def check_head_tail(tool, args):
    norm, expect_value = [], False
    for a in args:
        if expect_value:
            norm.append(a)
            expect_value = False
        elif a in ("-n", "--lines", "-c", "--bytes"):
            norm.append(a)
            expect_value = True
        elif re.fullmatch(r"-[0-9]+", a):
            norm.extend(["-n", a[1:]])
        else:
            norm.append(a)
    return flag_check(norm, tool, TOOL_FLAGS[tool])


def check_kubectl(args):
    if not args:
        return "bare kubectl"
    sub, rest = args[0], args[1:]
    if any(a == "--raw" or a.startswith("--raw=") for a in rest):
        return "kubectl --raw is not allowed"
    if sub in ("get", "describe"):
        for a in rest:
            low = a.lower()
            if a.startswith("--"):
                name = a.partition("=")[0]
                if name.startswith(("--filename", "--kustomize", "--raw")):
                    return "kubectl %s %s is not allowed" % (sub, name)
            elif a.startswith("-") and a != "-":
                if any(c in a[1:] for c in "fk"):
                    return "kubectl %s -f/-k is not allowed" % sub
            if "secret" in low:
                return "reading Kubernetes secrets is forbidden"
            if low == "all" or "all" in low.split(","):
                return "kubectl %s all is not allowed" % sub
        return None
    if sub in {"logs", "top", "explain", "api-resources", "version"}:
        return None
    if sub == "config":
        if rest[:1] == ["view"]:
            if all(a == "--minify" for a in rest[1:]):
                return None
            return "kubectl config view only allows --minify"
        if rest[:1] in (["get-contexts"], ["current-context"]):
            return None
        return "kubectl config is only allowed as view, get-contexts or current-context"
    return "kubectl %s is not read-only" % sub


def check_helm_status(rest):
    i = 0
    while i < len(rest):
        a = rest[i]
        value = None
        if a in ("-o", "--output"):
            if i + 1 >= len(rest):
                return "helm status %s needs a value" % a
            value = rest[i + 1]
            i += 2
        elif a.startswith("--output="):
            value = a.partition("=")[2]
            i += 1
        elif (a.startswith("-") and not a.startswith("--") and a != "-"
              and "o" in a[1:]):
            idx = a.index("o", 1)
            value = a[idx + 1:].lstrip("=")
            if value:
                i += 1
            else:
                if i + 1 >= len(rest):
                    return "helm status -o needs a value"
                value = rest[i + 1]
                i += 2
        else:
            i += 1
        if value is not None and value != "table":
            return "helm status only allows table output"
    return None


def check_helm(args):
    if not args:
        return "bare helm"
    sub, rest = args[0], args[1:]
    if sub == "status":
        return check_helm_status(rest)
    if sub in {"list", "history", "show"}:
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


TALOS_GET_RESOURCES = {
    "nodes", "node", "members", "member", "services", "service",
    "addresses", "address", "routes", "route", "links", "link",
    "nodenames", "nodename", "hostnames", "hostname", "machinestatus",
    "version", "staticpods", "staticpod", "etcdmembers", "etcdmember",
}


def check_talosctl(args):
    if not args:
        return "bare talosctl"
    sub = args[0]
    if sub not in {"get", "logs", "version", "health", "dmesg", "services",
                   "containers"}:
        return "talosctl %s is not read-only" % sub
    if sub == "get":
        resources = []
        for a in args[1:]:
            low = a.lower()
            if a == "-o" or a.startswith(("-o", "--output")):
                return "talosctl get output options are not allowed"
            if low in {"mc", "machineconfig"} or "secret" in low:
                return "reading Talos machine configs or secrets is forbidden"
            if is_flag(a):
                return "talosctl get %s is not allowed" % a
            if low not in TALOS_GET_RESOURCES:
                return "talosctl get %s is not an allowed resource" % a
            resources.append(low)
        if not resources:
            return "talosctl get needs an allowed resource type"
    return None


def tf_parse_flags(tool, sub, rest, exact, value_flags):
    pos = []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a.startswith("-chdir="):
            if not a[len("-chdir="):]:
                return "%s -chdir needs a path" % tool
            i += 1
            continue
        if a in exact:
            i += 1
            continue
        matched = False
        for flag in value_flags:
            if a == flag:
                if i + 1 >= len(rest) or not rest[i + 1] or is_flag(rest[i + 1]):
                    return "%s %s %s needs a value" % (tool, sub, flag)
                i += 2
                matched = True
                break
            if a.startswith(flag + "="):
                if not a[len(flag) + 1:]:
                    return "%s %s %s needs a value" % (tool, sub, flag)
                i += 1
                matched = True
                break
        if matched:
            continue
        if is_flag(a):
            return "%s %s %s is not allowed" % (tool, sub, a)
        pos.append(a)
        i += 1
    return pos


def check_terraform(tool, args):
    rest = list(args)
    while rest and rest[0].startswith("-chdir="):
        if not rest[0][len("-chdir="):]:
            return "%s -chdir needs a path" % tool
        rest.pop(0)
    if not rest:
        return "bare %s" % tool
    sub, rest = rest[0], rest[1:]
    if sub == "plan":
        pos = tf_parse_flags(
            tool, sub, rest,
            {"-no-color", "-refresh=false", "-lock=false",
             "-detailed-exitcode", "-compact-warnings", "-concise",
             "-input=false"},
            ("-var", "-var-file", "-target"))
        if isinstance(pos, str):
            return pos
        if pos:
            return "%s plan does not take positional arguments" % tool
        return None
    if sub == "show":
        pos = tf_parse_flags(tool, sub, rest,
                             {"-no-color", "-compact-warnings"}, ())
        if isinstance(pos, str):
            return pos
        if len(pos) > 1:
            return "%s show takes at most one plan file" % tool
        return None
    if sub == "validate":
        pos = tf_parse_flags(
            tool, sub, rest,
            {"-no-color", "-compact-warnings", "-concise", "-input=false"}, ())
        if isinstance(pos, str):
            return pos
        if pos:
            return "%s validate does not take positional arguments" % tool
        return None
    if sub == "version":
        pos = tf_parse_flags(tool, sub, rest, {"-no-color"}, ())
        if isinstance(pos, str):
            return pos
        if pos:
            return "%s version does not take positional arguments" % tool
        return None
    if sub == "providers":
        pos = tf_parse_flags(tool, sub, rest, {"-no-color"}, ())
        if isinstance(pos, str):
            return pos
        if pos:
            return "%s providers only lists providers" % tool
        return None
    if sub == "output":
        pos = tf_parse_flags(tool, sub, rest, {"-no-color"}, ())
        if isinstance(pos, str):
            return pos
        if pos:
            return "%s output takes no name" % tool
        return None
    if sub == "fmt":
        pos = tf_parse_flags(
            tool, sub, rest,
            {"-check", "-diff", "-list", "-recursive", "-no-color",
             "-compact-warnings", "-write=false"}, ())
        if isinstance(pos, str):
            return pos
        if not any(a == "-check" for a in rest):
            return "%s fmt is only allowed with -check" % tool
        return None
    return "%s %s is not read-only" % (tool, sub)


def check(seg):
    """Return None to allow, Ask to prompt, or a deny reason string."""
    head, args = seg[0], seg[1:]
    if any(a.lstrip().startswith(BAD_FLAGS) for a in args):
        return "write-capable flag in %s" % head
    for a in args:
        reason = secret_path(a)
        if reason:
            return reason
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
    if head == "jq":
        return check_jq(args)
    if head == "yq":
        return check_yq(args)
    if head == "grep":
        return check_grep(args)
    if head == "diff":
        return check_diff(args)
    if head == "rg":
        return check_rg(args)
    if head == "find":
        return check_find(args)
    if head == "du":
        return check_du(args)
    if head == "cd":
        return check_cd(args)
    if head == "date":
        return check_date(args)
    if head in ("head", "tail"):
        return check_head_tail(head, args)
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
    if head in TOOL_FLAGS:
        return flag_check(args, head, TOOL_FLAGS[head])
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
        segs = list(segments(strip_allowed_redirects(tokenize(cmd))))
        asking = None
        for seg in segs:
            decision = check(seg)
            if isinstance(decision, Ask):
                asking = decision.reason
            elif decision:
                deny(decision + ".")
        if any(seg[:2] == ["hc", "run"] for seg in segs) and len(segs) != 1:
            deny("hc run must be a single command, without pipes, && or ;.")
        if asking is not None:
            if len(segs) != 1:
                deny("a push, PR-create, worktree-remove or runner command must run alone, without pipes, && or ;.")
            ask(asking)
    except SystemExit:
        raise
    except Exception as e:  # fail closed
        deny("could not parse command (%s)." % e)
    sys.exit(0)


if __name__ == "__main__":
    main()
