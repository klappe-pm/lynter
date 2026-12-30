# Changelog

All notable changes to this project are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

## 0.2.0 (2026-12-30)

### Added

- `identifier-case` takes a list of styles for a language, and a `jsx-components` option, on by default, that accepts PascalCase names in `.tsx` and `.jsx` files.

### Fixed

- The Obsidian plugin and the browser playground honor the `ignore` block of `lynter.yaml`, as the command line does.
- `identifier-case` no longer reports every private JavaScript method because of its `#`.
- `syntax-error`, and every other code rule, reads `export type * from` and a call to a function named `using` after `await`. The released grammars take both for errors.

### Changed

- The release workflow checks versions with the release kit's `version_check.py` (MIT), copied unchanged into `vendor/release-kit` with a SHA-256 record and a CI test. The places are in `release-kit.json`. The CLI crate's version is now read from its `[package]` table, and a failure names each place with both values.

## 0.1.0 (2026-11-22)

### Added

- A Rust core (`lynter-core`) that loads and validates `lynter.yaml` and runs the note rules: frontmatter, headings, lists, spacing and wording. Loading is fail closed, so an invalid config is reported in full and never applied in part.
- Scopes and profiles that match files by path, extension, frontmatter, tag or age, and note types that describe the frontmatter a kind of note must carry.
- Code and data linting (`lynter-code`) for fenced code blocks, JSON and YAML files, and Rust, Python, TypeScript and TSX, JavaScript, Go, Java and C# files. SQL is behind the `lang-sql` build feature and is off in the default build.
- Optional ruff and Biome adapters for Python, TypeScript and JavaScript, run only by the command line.
- The `lynter` command line with `check`, `fix` (including `fix --stdin` for editors and hooks), `explain`, `init` and `rules`, and `--json` output in output version 1.
- An Obsidian plugin that runs the same core compiled to WebAssembly (`lynter-wasm`).
- A browser playground and a config builder on [lynter.dev](https://lynter.dev), with the builder also shipped as one offline HTML file.
- A GitHub Action that installs a release binary and runs `lynter check`, and a pre-commit hook configuration with `lynter-check` and `lynter-fix`.
- Release binaries for Linux (x86_64 and arm64), macOS (x86_64 and arm64) and Windows (x86_64), with a `SHA256SUMS` file.
