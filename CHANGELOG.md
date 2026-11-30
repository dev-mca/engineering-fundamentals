# Changelog

All notable changes to this project are documented here. The project follows
[Semantic Versioning](https://semver.org/) and
[Conventional Commits](https://www.conventionalcommits.org/).

## [0.2.0] – 2026-11-30

### Added
- Skills: security, databases, frontend, performance-and-concurrency.
- Quality-gate reference for JS/TS, Python, Java, Go, Rust, .NET and C/C++.
- Guard detects well-known API key formats in file contents.
- Guard tests, CI workflow and first eval cases.

### Changed
- Effort scales with the size of a change; scope and clean-up rules agree.
- Main skill examples are no longer Java-only.
- README states the guard's limits and no longer implies measured results.

### Fixed
- Guard bypasses: multi-line commands, `env`/`bash -c` wrappers, `git stage`,
  `cd` and `git -C`, mirror and delete pushes, `release/*` branches.
- Guard false positives: `git add -u`, untracking a committed secret.
- Cyclomatic complexity is an upper bound on tests for branch coverage, not the
  minimum.

## [0.1.0] – 2026-11-18

### Added
- Twelve skills: engineering-core, clean-code, software-design, testing,
  feature-to-code, understanding-code, git-workflow, build-and-ci,
  architecture-and-docs, logging, agentic-workflow, code-review.
- `code-reviewer` subagent for independent reviews.
- Session-start reminder hook.
- Git guard hook: blocks committing secrets, force-pushing to shared branches and
  non-conventional commit messages in repositories that use Conventional Commits.
- Copy-paste `CLAUDE.md` snippet for projects.
