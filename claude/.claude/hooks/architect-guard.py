#!/usr/bin/python3 -I
"""PreToolUse guard for the Architect/Reviewer session.

Claude may only READ and ORCHESTRATE. Every Bash command is parsed with shlex;
each pipeline segment must match the allowlist below or the call is denied.
Anything unparseable or unexpected is denied (fail closed).
"""
import json
import shlex
import sys

SEPARATORS = {"|", "&&", "||", ";"}

GIT_READ = {"status", "diff", "log", "show", "rev-parse", "merge-base",
            "ls-files", "blame", "shortlog", "describe", "cat-file"}
GIT_BRANCH_FLAGS = {"--show-current", "--list", "-a", "-r", "-v", "-vv", "--all"}

# herdr <group> <sub>: allowed. pane run/send-text/send-keys are NOT here:
# they type arbitrary shell into a pane, which would let Claude write files.
HERDR = {
    "workspace": {"list", "get", "focus", "rename"},
    "worktree": {"list", "create", "open"},
    "tab": {"list", "get", "create", "focus", "rename", "close"},
    "pane": {"list", "get", "current", "layout", "read", "split", "close",
             "rename", "wait-output", "process-info", "zoom", "focus"},
    "agent": {"list", "get", "read", "start", "prompt", "wait", "rename",
              "explain", "focus", "send-keys"},
    "notification": None,  # any subcommand
    "status": None,
}
HERDR_AGENT_KINDS = {"opencode"}
# Pane env may only pick which opencode agent runs; never loosen its permissions.
ALLOWED_ENV = {'OPENCODE_CONFIG_CONTENT={"default_agent":"%s"}' % a
               for a in ("builder", "debugger")}
# send-keys to an agent: only keys that interrupt/dismiss, never text.
HERDR_SAFE_KEYS = {"esc", "ctrl+c"}

READ_ONLY = {"ls", "pwd", "head", "tail", "wc", "cat", "jq", "rg", "tree",
             "date", "which", "basename", "dirname", "realpath",
             "shellcheck", "actionlint", "kubeconform", "cd", "true", "echo"}
BAD_FLAGS = ("--output", "--pre", "--fix", "--report-path", "-o")


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "architect-guard: " + reason +
        " You are read-only. Delegate changes to the builder/debugger via herdr."}}))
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


def check_git(args):
    if not args:
        return "bare git"
    sub = args[0]
    if sub in GIT_READ:
        return None
    if sub == "branch" and all(a in GIT_BRANCH_FLAGS for a in args[1:]):
        return None
    if sub == "worktree" and args[1:2] == ["list"]:
        return None
    return "git %s is not read-only" % sub


def check_herdr(args):
    if not args or args[0] not in HERDR:
        return "herdr %s not allowed" % (args[0] if args else "")
    allowed = HERDR[args[0]]
    if allowed is not None and (len(args) < 2 or args[1] not in allowed):
        return "herdr %s %s not allowed" % (args[0], args[1] if len(args) > 1 else "")
    for i, a in enumerate(args):
        if a == "--env" or a.startswith("--env="):
            val = a[6:] if a.startswith("--env=") else (args[i + 1] if i + 1 < len(args) else "")
            if val not in ALLOWED_ENV:
                return "--env may only select the builder/debugger agent"
    if "--trust-repository" in args:
        return "--trust-repository needs the user's explicit approval"
    if args[:2] == ["agent", "start"]:
        if "--kind" not in args or args[args.index("--kind") + 1] not in HERDR_AGENT_KINDS:
            return "agent start only for --kind opencode"
    if args[:2] == ["agent", "send-keys"] and not set(args[3:]) <= HERDR_SAFE_KEYS:
        return "agent send-keys only allows esc/ctrl+c"
    return None


def check(seg):
    head, args = seg[0], seg[1:]
    if any(a.startswith(BAD_FLAGS) for a in args):
        return "write-capable flag in %s" % head
    if any(".env" in a and not a.endswith(".example") for a in args):
        return "reading .env files is forbidden"
    if head == "git":
        return check_git(args)
    if head == "herdr":
        return check_herdr(args)
    if head == "gh":
        return None if args[:1] == ["pr"] and args[1:2] and args[1] in {"view", "list", "diff", "checks", "status"} else "gh: only pr view/list/diff/checks/status"
    if head == "tofu":
        if args[:1] == ["validate"] or (args[:1] == ["fmt"] and "-check" in args):
            return None
        return "tofu: only validate and fmt -check"
    if head == "tflint":
        return None
    if head == "gitleaks":
        return None if args[:1] in (["git"], ["detect"], ["dir"]) else "gitleaks: scan subcommands only"
    if head in READ_ONLY:
        return None
    return "%s is not on the architect allowlist" % head


def main():
    try:
        data = json.load(sys.stdin)
        cmd = data["tool_input"]["command"]
        if "`" in cmd or "$(" in cmd or "<(" in cmd or ">(" in cmd:
            deny("command substitution is not allowed.")
        for seg in segments(tokenize(cmd)):
            reason = check(seg)
            if reason:
                deny(reason + ".")
    except SystemExit:
        raise
    except Exception as e:  # fail closed
        deny("could not parse command (%s)." % e)
    sys.exit(0)


if __name__ == "__main__":
    main()
