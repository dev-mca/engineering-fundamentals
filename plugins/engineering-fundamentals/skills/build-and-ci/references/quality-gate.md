# A quality gate in your ecosystem

Use what the project already has. These are starting points; check the tool's
current documentation for options and versions.

| Ecosystem | Format / lint | Types / bug patterns | Tests + branch coverage | Dependency audit |
|---|---|---|---|---|
| JS / TypeScript | Prettier, ESLint or Biome | `tsc --noEmit` | Vitest or Jest with `--coverage` and thresholds | `npm audit` |
| Python | `ruff format --check`, `ruff check` | mypy or pyright | `pytest --cov --cov-branch --cov-fail-under=N` | `pip-audit` |
| Java / Kotlin | Checkstyle, ktlint | PMD, SpotBugs | JaCoCo with `check` rules | OWASP Dependency-Check |
| Go | `gofmt -l`, golangci-lint | `go vet` | `go test -race -cover ./...` (statement coverage only) | `govulncheck` |
| Rust | `cargo fmt --check`, `cargo clippy -- -D warnings` | compiler | `cargo test`, cargo-llvm-cov | `cargo audit` |
| C# / .NET | `dotnet format --verify-no-changes` | analyzers with warnings as errors | `dotnet test` with coverlet | `dotnet list package --vulnerable` |
| C / C++ | clang-format | clang-tidy, sanitizers | CTest, gcov/llvm-cov | project-specific |

`gofmt -l` exits successfully even when files need formatting: fail the step if it
prints anything.

## Make it one command

```json
{ "scripts": { "verify": "prettier --check . && eslint . && tsc --noEmit && vitest run --coverage" } }
```

```makefile
verify:
	ruff format --check . && ruff check . && mypy src && pytest --cov --cov-branch --cov-fail-under=70
```

CI runs the same command, so local and pipeline results cannot drift apart.

## Complexity and boundaries

ESLint `complexity`, Ruff `C901`, Checkstyle `CyclomaticComplexity`, golangci-lint
`gocyclo`. Module boundaries: dependency-cruiser (JS/TS), import-linter (Python),
ArchUnit (Java), `internal/` packages (Go), crate visibility (Rust).

## Introducing a gate into existing code

Don't fail the build on thousands of old findings. Gate new and changed code, or
record a baseline that may only shrink.

Full Maven example: `maven-quality-gate.md`.
