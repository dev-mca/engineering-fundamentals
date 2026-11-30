"""Black-box tests for the git guard hook: real temporary repositories, real git.

Run: python3 -m unittest discover -s tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "plugins/engineering-fundamentals/hooks/guard_git.py"
BLOCKED, ALLOWED = 2, 0
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "EF_"))},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}
# Assembled at run time so that this file contains nothing a secret scanner flags.
FAKE_KEYS = {
    "stripe": "sk_" + "live_" + "a1B2c3D4" * 3,
    "stripe-dashed": "sk-" + "live-" + "a1B2c3D4" * 3,
    "aws": "AKIA" + "ABCDEFGHIJKLMNOP",
    "github": "ghp_" + "a1B2c3D4e5F6" * 3,
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
}


class GuardTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def git(self, repo, *args):
        return subprocess.run(
            ["git", *args], cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True
        ).stdout

    def repo(self, name="repo", branch="main"):
        path = self.root / name
        path.mkdir(parents=True)
        self.git(path, "init", "-q", "-b", branch)
        self.git(path, "commit", "-q", "--allow-empty", "-m", "chore: init")
        return path

    def repo_with_secret(self, name="repo"):
        repo = self.repo(name)
        (repo / ".env").write_text("TOKEN=1\n")
        return repo

    def guard(self, command, cwd, **env):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        return subprocess.run(
            [sys.executable, str(GUARD)],
            input=json.dumps(payload),
            env={**GIT_ENV, **env},
            capture_output=True,
            text=True,
        ).returncode

    def assert_all(self, expected, commands, cwd):
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(expected, self.guard(command, cwd))


class SecretFileNames(GuardTestCase):
    def test_blocks_staging_however_the_command_is_written(self):
        self.assert_all(
            BLOCKED,
            [
                "git add .env",
                "git add .",
                "git add -f .env",
                "echo hi; git add .env",
                "echo hi\ngit add .env",
                "echo hi\ngit add .",
                "# it's a comment\ngit add .env",
                "git add \\\n  .env",
                "(git add .env)",
                "X=1 git add .env",
                "env git add .env",
                "env X=1 git add .env",
                "command git add .env",
                "bash -c 'git add .env'",
                'sh -lc "cd . && git add ."',
                "if true; then git add .env; fi",
                "git stage .env",
                "timeout 5 git add .env",
                "timeout -k 1 5s git add .env",
                "echo `git add .env`",
                "git add . 2>&1",
                "cat <<EOF\nit's text\nEOF\ngit add .env",
            ],
            self.repo_with_secret(),
        )

    def test_allows_commands_that_would_not_stage_the_secret(self):
        repo = self.repo_with_secret()
        (repo / "app.py").write_text("print(1)\n")
        self.assert_all(
            ALLOWED,
            [
                "git add -u",
                "git add app.py",
                "git status",
                "echo 'git add .env'",
                "echo hi # git add .env",
                "cat > notes.md <<'EOF'\ngit add .env\nEOF",
            ],
            repo,
        )

    def test_follows_cd_and_dash_c_into_another_repository(self):
        outer = self.repo("outer")
        self.repo_with_secret("outer/other")
        self.assert_all(
            BLOCKED,
            ["cd other && git add .", "git -C other add .", "(cd other; git add -A)"],
            outer,
        )

    def test_judges_the_target_repository_not_the_starting_one(self):
        dirty = self.repo_with_secret("dirty")
        self.repo("clean")
        self.assert_all(ALLOWED, ["cd ../clean && git add .", "git -C ../clean add ."], dirty)

    def test_a_cd_inside_a_subshell_does_not_leak(self):
        dirty = self.repo_with_secret("dirty")
        self.repo("clean")
        self.assertEqual(BLOCKED, self.guard("(cd ../clean) && git add .", dirty))

    def test_blocks_committing_a_staged_secret_in_a_multi_line_command(self):
        repo = self.repo_with_secret()
        self.git(repo, "add", "-f", ".env")
        self.assertEqual(BLOCKED, self.guard("echo\ngit commit -m 'feat: x'", repo))

    def test_allows_removing_a_secret_that_was_committed_earlier(self):
        repo = self.repo_with_secret()
        self.git(repo, "add", "-f", ".env")
        self.git(repo, "commit", "-q", "-m", "chore: oops")
        self.git(repo, "rm", "-q", "--cached", ".env")
        self.assertEqual(ALLOWED, self.guard("git commit -m 'fix: untrack env file'", repo))


class SecretContent(GuardTestCase):
    def test_blocks_adding_a_file_that_contains_a_key(self):
        for kind, key in FAKE_KEYS.items():
            with self.subTest(kind=kind):
                repo = self.repo(kind.replace(" ", "-"))
                (repo / "config.js").write_text(f'const key = "{key}";\n')
                self.assertEqual(BLOCKED, self.guard("git add config.js", repo))
                self.assertEqual(BLOCKED, self.guard("git add .", repo))

    def test_blocks_committing_a_staged_key(self):
        repo = self.repo()
        (repo / "config.js").write_text(FAKE_KEYS["aws"] + "\n")
        self.git(repo, "add", "config.js")
        self.assertEqual(BLOCKED, self.guard("git commit -m 'feat: x'", repo))

    def test_finds_the_file_when_run_from_a_subdirectory(self):
        repo = self.repo()
        (repo / "src").mkdir()
        (repo / "src/config.py").write_text(f'KEY = "{FAKE_KEYS["aws"]}"\n')
        self.assertEqual(BLOCKED, self.guard("git add config.py", repo / "src"))

    def test_allows_ordinary_code_and_placeholders(self):
        repo = self.repo()
        (repo / "config.js").write_text(
            "const key = process.env.API_KEY; // e.g. sk_live_...\nconst task = 'risk-live-feed';\n"
        )
        self.assertEqual(ALLOWED, self.guard("git add .", repo))


class Pushes(GuardTestCase):
    def test_blocks_rewriting_or_deleting_shared_branches(self):
        self.assert_all(
            BLOCKED,
            [
                "git push --force origin main",
                "git push -f origin release",
                "git push -f origin release/1.0",
                "git push origin +main",
                "git push --mirror",
                "git push --mirror origin",
                "git push origin :main",
                "git push origin --delete main",
                "git push -d origin release/1.0",
                "git push --force --all origin",
                "echo\ngit push -f origin main",
            ],
            self.repo(branch="feature/x"),
        )

    def test_allows_normal_work_on_own_branches(self):
        self.assert_all(
            ALLOWED,
            [
                "git push",
                "git push -u origin feature/x",
                "git push -f origin feature/x",
                "git push --force-with-lease origin main",
                "git push origin --delete feature/old",
                "git push origin :feature/old",
            ],
            self.repo(branch="feature/x"),
        )


class CommitMessages(GuardTestCase):
    def test_blocks_non_conventional_subject_in_new_repository(self):
        self.assertEqual(BLOCKED, self.guard("git commit -m 'fix stuff'", self.repo()))

    def test_accepts_conventional_subject_from_heredoc(self):
        command = "git commit -m \"$(cat <<'EOF'\nfeat: add fee\n\nit's done\nEOF\n)\""
        self.assertEqual(ALLOWED, self.guard(command, self.repo()))

    def test_message_check_can_be_switched_off(self):
        repo = self.repo()
        self.assertEqual(
            ALLOWED, self.guard("git commit -m 'fix stuff'", repo, EF_CONVENTIONAL_COMMITS="off")
        )


class FailOpen(GuardTestCase):
    def test_unparseable_command_does_not_break_the_session(self):
        self.assertEqual(ALLOWED, self.guard("git commit -m 'unterminated", self.repo()))


if __name__ == "__main__":
    unittest.main()
