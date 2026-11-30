"""Find the simple commands a Bash command line would run, and where it runs them.

This is a heuristic reader, not a shell: variables, aliases, command
substitution inside quotes and scripts are not expanded.
"""

from __future__ import annotations

import os
import re
from typing import Iterator

SEPARATORS = ";&|\n()`"
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Words that may precede the command they run.
PREFIXES = {"env", "command", "exec", "nohup", "time", "nice", "sudo", "timeout", "then", "do",
            "else", "elif", "if", "while", "until", "!", "{"}
PREFIX_OPTIONS_WITH_VALUE = {"-u", "-g", "-n", "-k", "-s"}
DURATION_RE = re.compile(r"^\d+(\.\d+)?[smhd]?$")
ASSIGNMENT_RE = re.compile(r"^[A-Za-z_]\w*\+?=")
HEREDOC_RE = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_]\w*)\1")
REDIRECT_RE = re.compile(r"^(\d*|&)(>>|>\||>&|<&|>|<)(.*)$")
MAX_DEPTH = 3


def tokenize(text: str) -> list[str | tuple[str]]:
    """Split into words; each separator is returned as a one-element tuple.

    Raises ValueError on an unterminated quote.
    """
    tokens: list = []
    word: list[str] | None = None
    heredocs: list[str] = []
    i, end = 0, len(text)

    def flush() -> None:
        nonlocal word
        if word is not None:
            tokens.append("".join(word))
            word = None

    while i < end:
        char = text[i]
        heredoc = HEREDOC_RE.match(text, i) if char == "<" else None
        if heredoc and not text.startswith("<<<", i - 1):
            flush()
            heredocs.append(heredoc.group(2))
            i = heredoc.end()
        elif char in "'\"":
            closing = _closing_quote(text, i)
            body = text[i + 1:closing]
            if char == '"':
                body = re.sub(r'\\(["\\$`])', r"\1", body.replace("\\\n", ""))
            word = (word or []) + [body]
            i = closing + 1
        elif char == "\\":
            if text[i + 1:i + 2] != "\n":
                word = (word or []) + [text[i + 1:i + 2]]
            i += 2
        elif char == "#" and word is None:
            newline = text.find("\n", i)
            i = end if newline < 0 else newline
        elif char == "&" and (text[i - 1:i] in (">", "<") or text[i + 1:i + 2] == ">"):
            word = (word or []) + [char]
            i += 1
        elif char in SEPARATORS:
            flush()
            tokens.append((char,))
            i += 1
            if char == "\n" and heredocs:
                i = _skip_heredoc_bodies(text, i, heredocs)
        elif char.isspace():
            flush()
            i += 1
        else:
            word = (word or []) + [char]
            i += 1
    flush()
    return tokens


def _closing_quote(text: str, start: int) -> int:
    quote, i = text[start], start + 1
    while i < len(text):
        if text[i] == "\\" and quote == '"':
            i += 2
            continue
        if text[i] == quote:
            return i
        i += 1
    raise ValueError("unterminated quote")


def _skip_heredoc_bodies(text: str, i: int, markers: list[str]) -> int:
    while markers and i < len(text):
        newline = text.find("\n", i)
        stop = len(text) if newline < 0 else newline
        if text[i:stop].strip() == markers[0]:
            markers.pop(0)
        i = stop + 1
    return i


def _strip_redirects(words: list[str]) -> list[str]:
    kept, skip_target = [], False
    for word in words:
        match = REDIRECT_RE.match(word)
        if skip_target:
            skip_target = False
        elif match:
            skip_target = not match.group(3)
        else:
            kept.append(word)
    return kept


def _strip_prefixes(words: list[str]) -> list[str]:
    i, after_prefix = 0, False
    while i < len(words):
        word = words[i]
        if word in PREFIXES:
            after_prefix = True
        elif after_prefix and word.startswith("-"):
            i += word in PREFIX_OPTIONS_WITH_VALUE
        elif not (ASSIGNMENT_RE.match(word) or after_prefix and DURATION_RE.match(word)):
            break
        i += 1
    return words[i:]


def _shell_script(words: list[str]) -> str | None:
    """The script of `bash -c SCRIPT` or `eval SCRIPT`, else None."""
    name = os.path.basename(words[0])
    if name == "eval":
        return " ".join(words[1:])
    if name in SHELLS:
        for i, word in enumerate(words[1:-1], start=1):
            if re.fullmatch(r"-[a-z]*c[a-z]*", word):
                return words[i + 1]
    return None


def _change_directory(words: list[str], cwd: str) -> str:
    targets = [w for w in words[1:] if w == "-" or not w.startswith("-")]
    target = os.path.expanduser(targets[0] if targets else "~")
    path = os.path.normpath(os.path.join(cwd, target))
    return path if os.path.isdir(path) else cwd


def commands(text: str, cwd: str, depth: int = 0) -> Iterator[tuple[list[str], str]]:
    """Yield (words, working directory) for every simple command in `text`."""
    outer_directories: list[str] = []
    words: list[str] = []
    for token in tokenize(text) + [("\n",)]:
        if isinstance(token, str):
            words.append(token)
            continue
        command = _strip_prefixes(_strip_redirects(words))
        words = []
        if command:
            script = _shell_script(command)
            if command[0] in ("cd", "pushd"):
                cwd = _change_directory(command, cwd)
            elif script is not None and depth < MAX_DEPTH:
                yield from commands(script, cwd, depth + 1)
            else:
                yield command, cwd
        if token == ("(",):
            outer_directories.append(cwd)
        elif token == (")",) and outer_directories:
            cwd = outer_directories.pop()
