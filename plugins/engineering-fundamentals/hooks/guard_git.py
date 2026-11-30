#!/usr/bin/env python3
"""PreToolUse guard for Bash commands that run git.

Blocks (exit code 2, reason on stderr) when a command would:
  1. stage or commit files that look like secrets, by name (.env, private keys,
     ...) or by content (well-known API key formats),
  2. force-push to, delete or mirror over a shared branch (--force-with-lease is
     allowed),
  3. commit with a message that breaks Conventional Commits, if the repository
     uses that convention (or has too little history to tell).

This is a safety net against accidents, not a security boundary: it reads the
command text, so scripts, aliases and variables can get past it.

Everything else passes (exit code 0). Any internal error also passes, so the
guard can never break a session.

Opt-outs (environment variables):
  EF_CONVENTIONAL_COMMITS=off   do not check commit message format
  EF_GIT_GUARD=off              disable this guard completely
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys

from shell_commands import commands

PROTECTED_BRANCHES = {"main", "master", "develop", "trunk", "production", "release"}
PROTECTED_PREFIXES = ("release/",)

# Only formats that are unambiguous enough to block on.
SECRET_CONTENT_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{36}"
    r"|\bgithub_pat_[A-Za-z0-9_]{60}"
    r"|\b[sr]k[-_]live[-_][A-Za-z0-9]{20}"
    r"|\bsk-ant-[A-Za-z0-9_-]{20}"
    r"|\bxox[baprs]-\d{10}"
    r"|\bAIza[0-9A-Za-z_-]{35}"
)
MAX_SCANNED_BYTES = 1_000_000

SECRET_PATTERNS = [
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
    "service-account*.json",
    ".npmrc",
    ".pypirc",
    "*.tfstate",
]
SECRET_ALLOWLIST = [".env.example", ".env.sample", ".env.template", ".env.dist"]

CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(\([\w\-./ ,]+\))?!?: \S"
)
ALWAYS_OK_SUBJECT_RE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! |Initial commit)")


def block(reason: str) -> None:
    sys.stderr.write(reason.strip() + "\n")
    sys.exit(2)


def run_git(args: list[str], cwd: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=5,
            stdin=subprocess.DEVNULL, errors="replace",
        )
        return result.stdout if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def looks_like_secret(path: str) -> bool:
    name = os.path.basename(path.strip().strip('"'))
    if name in SECRET_ALLOWLIST:
        return False
    return any(fnmatch.fnmatch(name, pattern) for pattern in SECRET_PATTERNS)


def git_invocation(words: list[str], cwd: str) -> tuple[str, list[str], str, list[str]] | None:
    """Return (subcommand, args, directory, global options) for a git command."""
    if os.path.basename(words[0]) not in ("git", "git.exe"):
        return None
    options: list[str] = []
    i = 1
    while i < len(words):
        word = words[i]
        if word == "-C" and i + 1 < len(words):
            cwd = os.path.join(cwd, os.path.expanduser(words[i + 1]))
            i += 2
        elif word in ("-c", "--git-dir", "--work-tree"):
            options += words[i:i + 2]
            i += 2
        elif word.startswith("-"):
            options.append(word)
            i += 1
        else:
            return word, words[i + 1:], cwd, options
    return None


def contains_secret(text: str) -> bool:
    return SECRET_CONTENT_RE.search(text) is not None


def file_contains_secret(path: str) -> bool:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return contains_secret(handle.read(MAX_SCANNED_BYTES))
    except OSError:
        return False


def files_git_would_add(args: list[str], cwd: str, options: list[str]) -> list[str]:
    """Ask git itself, so that -u, pathspecs and .gitignore behave exactly as for real."""
    interactive = {"-p", "--patch", "-i", "--interactive", "-e", "--edit"}
    if interactive & set(args):
        args = ["-u", *(a for a in args if a not in interactive)]
    output = run_git([*options, "add", "--dry-run", *args], cwd)
    return [line[5:-1] for line in output.splitlines() if line.startswith("add '")]


def check_secrets_on_add(args: list[str], cwd: str, options: list[str]) -> None:
    explicit = [a for a in args if not a.startswith("-") and looks_like_secret(a)]
    if explicit:
        block(
            "Blocked by engineering-fundamentals: refusing to stage files that look "
            f"like secrets: {', '.join(explicit)}.\nSecrets must never be committed. "
            "Add them to .gitignore and load them from the environment or a secret "
            "store. If the file is truly safe, the user can stage it manually."
        )
    added = files_git_would_add(args, cwd, options)
    top = run_git([*options, "rev-parse", "--show-toplevel"], cwd).strip() or cwd
    risky = [
        path for path in added
        if looks_like_secret(path) or file_contains_secret(os.path.join(top, path))
    ]
    if risky:
        block(
            "Blocked by engineering-fundamentals: this `git add` would stage files "
            f"that look like secrets (by name or content): {', '.join(risky)}.\n"
            "Move the secret to the environment or a secret store, add secret files "
            "to .gitignore, then stage the intended files explicitly."
        )


def check_secrets_on_commit(args: list[str], cwd: str, options: list[str]) -> None:
    commits_all_tracked = any(
        a == "--all" or (re.fullmatch(r"-[a-zA-Z]+", a) is not None and "a" in a[1:])
        for a in args
    )
    diffs = [["--cached"], []] if commits_all_tracked else [["--cached"]]
    risky = set()
    for diff in diffs:
        # Deletions are excluded: removing a committed secret must stay possible.
        base = [*options, "diff", *diff, "--diff-filter=d", "--no-ext-diff"]
        names = run_git([*base, "--name-only"], cwd).splitlines()
        risky.update(p for p in names if looks_like_secret(p))
        patch = run_git([*base, "--unified=0", "--no-color"], cwd)
        added_lines = "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+"))
        if contains_secret(added_lines):
            risky.add("a line containing an API key or private key")
    if risky:
        block(
            "Blocked by engineering-fundamentals: the commit would include secrets: "
            f"{', '.join(sorted(risky))}.\nUnstage them with "
            "`git restore --staged <file>`, remove the secret, and rotate it if it "
            "was ever pushed."
        )


def extract_message(args: list[str]) -> str | None:
    for i, arg in enumerate(args):
        if arg in ("-m", "--message") and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--message="):
            return arg.split("=", 1)[1]
        if arg.startswith("-m") and len(arg) > 2 and not arg.startswith("--"):
            return arg[2:]
        if re.fullmatch(r"-[a-zA-Z]*m", arg) and i + 1 < len(args):
            return args[i + 1]
    return None


def unwrap_heredoc(message: str) -> str:
    """Turn "$(cat <<'EOF'\\nsubject\\n...\\nEOF\\n)" into the message text."""
    match = re.match(r"^\$\(\s*cat\s+<<-?\s*['\"]?(\w+)['\"]?\s*\n(.*)", message, re.S)
    if not match:
        return message
    marker, rest = match.group(1), match.group(2)
    lines = []
    for line in rest.splitlines():
        if line.strip() == marker:
            break
        lines.append(line)
    return "\n".join(lines)


def repo_uses_conventional_commits(cwd: str) -> bool:
    subjects = [s for s in run_git(["log", "-30", "--format=%s"], cwd).splitlines() if s]
    relevant = [s for s in subjects if not ALWAYS_OK_SUBJECT_RE.match(s)]
    if len(relevant) < 5:
        return True  # too little history to tell: default to the convention
    matching = sum(1 for s in relevant if CONVENTIONAL_RE.match(s))
    return matching / len(relevant) >= 0.5


def check_commit_message(args: list[str], cwd: str) -> None:
    if os.environ.get("EF_CONVENTIONAL_COMMITS", "").lower() in ("off", "false", "0", "no"):
        return
    message = extract_message(args)
    if message is None:
        return
    message = unwrap_heredoc(message).strip()
    if not message or message.startswith("$("):
        return
    subject = message.splitlines()[0].strip()
    if ALWAYS_OK_SUBJECT_RE.match(subject) or CONVENTIONAL_RE.match(subject):
        if len(subject) > 72:
            block(
                f"Blocked by engineering-fundamentals: commit subject is {len(subject)} "
                "characters; keep it at most 72 (ideally ~50). Put details in the body."
            )
        return
    if not repo_uses_conventional_commits(cwd):
        return
    block(
        "Blocked by engineering-fundamentals: the commit subject does not follow "
        "Conventional Commits:\n"
        f"  {subject}\n"
        "Expected: <type>(<optional scope>): <imperative summary>, e.g.\n"
        "  feat(rental): show total fee including discounts\n"
        "Types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert.\n"
        "Explain the why in the body. (Opt out with EF_CONVENTIONAL_COMMITS=off.)"
    )


def is_protected(branch: str) -> bool:
    return branch in PROTECTED_BRANCHES or branch.startswith(PROTECTED_PREFIXES)


def has_flag(args: list[str], short: str, *long: str) -> bool:
    return any(
        a in long or re.fullmatch(rf"-[a-zA-Z]*{short}[a-zA-Z]*", a) is not None
        for a in args
    )


def check_push(args: list[str], cwd: str, options: list[str]) -> None:
    force = has_flag(args, "f", "--force")
    delete = has_flag(args, "d", "--delete")
    lease = any(a.startswith(("--force-with-lease", "--force-if-includes")) for a in args)
    refspecs = [a for a in args if not a.startswith("-")][1:]
    if "--mirror" in args:
        block_push("`git push --mirror` overwrites and deletes remote branches.")
    if force and not lease and {"--all", "--branches"} & set(args):
        block_push("force-push of all branches.")
    current = run_git([*options, "rev-parse", "--abbrev-ref", "HEAD"], cwd).strip()
    targets = set()
    for ref in refspecs or [current]:
        rewrites = (force and not lease) or ref.startswith("+")
        removes = delete or ref.startswith(":")
        if rewrites or removes:
            target = ref.lstrip("+").split(":")[-1].replace("refs/heads/", "")
            targets.add(current if target == "HEAD" else target)
    if "" in targets:
        block_push("force-push to an unknown branch.")
    protected = sorted(t for t in targets if is_protected(t))
    if protected:
        block_push(f"force-push to or deletion of {', '.join(protected)}.")


def block_push(what: str) -> None:
    block(
        f"Blocked by engineering-fundamentals: {what}\n"
        "Rewriting or removing shared history breaks everyone who already pulled "
        "it. Use a new commit (e.g. git revert) instead. If the user explicitly "
        "wants this, they can run the command themselves."
    )


def main() -> None:
    if os.environ.get("EF_GIT_GUARD", "").lower() in ("off", "false", "0", "no"):
        return
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    if payload.get("tool_name") != "Bash":
        return
    command = (payload.get("tool_input") or {}).get("command") or ""
    if "git" not in command:
        return
    cwd = payload.get("cwd") or os.getcwd()

    for words, directory in commands(command, cwd):
        parsed = git_invocation(words, directory)
        if not parsed:
            continue
        sub, args, repo, options = parsed
        if sub in ("add", "stage"):
            check_secrets_on_add(args, repo, options)
        elif sub == "commit":
            check_secrets_on_commit(args, repo, options)
            check_commit_message(args, repo)
        elif sub == "push":
            check_push(args, repo, options)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # never break the session because of the guard itself
        sys.exit(0)
