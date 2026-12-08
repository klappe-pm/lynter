<p align="center">
  <a href="https://lynter.dev">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="packages/site/public/brand/lockup-dark.svg">
      <img src="packages/site/public/brand/lockup.svg" alt="Lynter" width="196" height="48">
    </picture>
  </a>
</p>

<h1 align="center">Lynter</h1>

<p align="center">
  One lynter.yaml for notes and code.
</p>

<p align="center">
  <a href="https://github.com/klappe-pm/lynter/actions/workflows/ci.yml"><img src="https://github.com/klappe-pm/lynter/actions/workflows/ci.yml/badge.svg?branch=master" alt="CI status"></a>
  <a href="https://github.com/klappe-pm/lynter/actions/workflows/site.yml"><img src="https://github.com/klappe-pm/lynter/actions/workflows/site.yml/badge.svg?branch=master" alt="Site deploy status"></a>
  <a href="https://github.com/klappe-pm/lynter/releases/latest"><img src="https://img.shields.io/github/v/release/klappe-pm/lynter?style=flat-square&color=3ddc84&labelColor=162233&label=release" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/klappe-pm/lynter?style=flat-square&color=5aa9ff&labelColor=162233&label=license" alt="MIT license"></a>
  <a href="https://lynter.dev/playground/"><img src="https://img.shields.io/badge/playground-lynter.dev-5aa9ff?style=flat-square&labelColor=162233" alt="Playground at lynter.dev"></a>
</p>

<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#contributing">Contributing</a> ·
  <a href="#security">Security</a>
</p>

---

Lynter lints and fixes notes and code from one `lynter.yaml`. Markdown notes get consistent frontmatter, headings, lists, spacing and wording. Fenced code and source files get declarative checks, with optional adapters for ruff and Biome. The same Rust core runs in a command line tool, in an Obsidian plugin (compiled to WebAssembly), and in the playground on [lynter.dev](https://lynter.dev).

Rules are scoped. Profiles match files by path, extension, frontmatter, tag or age, and each profile overrides the defaults key by key. Note types describe the frontmatter a kind of note must carry. Loading is fail closed: an invalid `lynter.yaml` is reported in full and never applied in part.

## Installation

### Obsidian plugin

Download `main.js`, `manifest.json` and `styles.css` from the [latest release](https://github.com/klappe-pm/lynter/releases/latest) into a folder named `lynter` in the vault's plugin directory (`.obsidian/plugins/lynter`), then enable Lynter under Settings, Community plugins.

To build it yourself, the plugin lives in `plugin/`. Build it, then copy `main.js`, `manifest.json` and `styles.css` into a folder named `lynter` in the vault's plugin directory and enable Lynter under Settings, Community plugins. You need Node.js 20 or later.

```bash
cd plugin && npm ci && npm run build
mkdir -p /path/to/vault/.obsidian/plugins/lynter
cp main.js manifest.json styles.css /path/to/vault/.obsidian/plugins/lynter/
```

### Command line

Each [release](https://github.com/klappe-pm/lynter/releases/latest) has a `lynter` binary for Linux and macOS (x86_64 and arm64) and Windows (x86_64), with a `SHA256SUMS` file. Unpack the archive for your platform and put `lynter` on your `PATH`.

To build from source, the CLI is the `lynter-cli` crate. You need a stable Rust toolchain.

```bash
cargo install --git https://github.com/klappe-pm/lynter.git lynter-cli
cd /path/to/notes && lynter init
cd /path/to/notes && lynter check .
cd /path/to/notes && lynter fix .
```

## Configuration

`lynter init` writes a commented starter, and the [config builder](https://lynter.dev/configure/) builds the file from a form with every rule, option and section. Each release also carries the builder as `lynter-config-builder.html`, one file that runs offline. A small file looks like this:

```yaml
version: 1
defaults:
  rules:
    yaml-key-sort:
      enabled: true
      priority-keys: [title, status, tags]
    paragraph-spacing:
      enabled: true
      blank-lines: 1
    replace-em-dash:
      enabled: true
profiles:
  journal:
    match:
      path: ["journal/**"]
    rules:
      replace-em-dash:
        enabled: false
  python:
    match:
      extension: [py]
    adapters:
      ruff: {enabled: true, select: [E, F]}
```

The full key reference is [docs/lynter-yaml.md](docs/lynter-yaml.md). `lynter check` warns about unknown keys and misspelled rule ids in the config itself.

## How It Works

Lynter reads one `lynter.yaml`, and the Rust core turns it into a validated config or a list of errors. The command line and the WebAssembly build both run that core. The command line runs in CI, in pre-commit and in agent hooks. The Obsidian plugin and the playground run the WebAssembly build.

```mermaid
flowchart LR
  yaml["lynter.yaml"] --> core["Rust rule engine (lynter-core)"]
  core --> cli["CLI (lynter-cli)"]
  core --> wasm["WebAssembly build (lynter-wasm)"]
  cli --> ci["CI and pre-commit hooks"]
  cli --> agents["Agent hooks (fix --stdin)"]
  wasm --> plugin["Obsidian plugin"]
  wasm --> playground["Playground at lynter.dev"]
```

The command line lints Markdown, plain text, and code and data files. The plugin and the playground lint Markdown and the fenced code checks. The code and data rules and the ruff and Biome adapters run only in the command line.

## Commands

| Command | What it does |
| --- | --- |
| `lynter check PATH` | Reports violations without changing files. Exits 1 when it finds any. |
| `lynter fix PATH` | Applies fixes in place and prints each changed file. |
| `lynter fix --stdin` | Reads text from standard input and writes the fixed text to standard output, for editors and hooks. |
| `lynter explain PATH` | Shows the governing config, profile chain and rules for a file. |
| `lynter init` | Writes a commented starter `lynter.yaml` to the current directory. |
| `lynter rules` | Lists every rule with its group and description. With `--json`, it also prints the default options. |

`check` and `fix` also take `--changed` to target files that git reports as changed, and `--json` for one line per file. The [command line reference](https://lynter.dev/docs/cli/) lists every flag and exit code.

## Documentation

The docs at [lynter.dev/docs](https://lynter.dev/docs/) explain each part from the source:

- [Architecture](https://lynter.dev/docs/architecture/): the crates and how a document moves through them.
- [Scopes and profiles](https://lynter.dev/docs/scopes-and-profiles/) and [note types](https://lynter.dev/docs/note-types/).
- [Rules](https://lynter.dev/docs/rules-overview/): every rule with its options and a before and after example.
- [Code and data linting](https://lynter.dev/docs/code-linting/), the [command line](https://lynter.dev/docs/cli/), and the [Obsidian plugin](https://lynter.dev/docs/obsidian-plugin/).

The [playground](https://lynter.dev/playground/) runs the real engine in your browser.

## Roadmap

Lynter 0.1 ships the Rust core, the command line, the Obsidian plugin and the site. Next, in order:

- **Now:** the Obsidian community directory listing, `npm` and Homebrew installs for the command line, and the GitHub Action.
- **Next:** task formatting, tag rules, and source file linting in the plugin and the playground (the command line already lints Rust, Python, TypeScript, JavaScript, Go, Java, C#, JSON and YAML files).
- **Later:** a VS Code extension, a JetBrains plugin, more languages, presets, and team checks on pull requests.

The full list is on [lynter.dev/roadmap](https://lynter.dev/roadmap/). To ask for a rule, an option, a language or an integration, [open a feature request](https://github.com/klappe-pm/lynter/issues/new?template=feature_request.md).

## Repository layout

| Path | What it holds |
| --- | --- |
| `crates/lynter-core` | Rules, scope engine, config loader and note types. |
| `crates/lynter-code` | Code rules and the ruff and Biome adapters. |
| `crates/lynter-cli` | The `lynter` command. |
| `crates/lynter-wasm` | The WebAssembly build used by the plugin and the site. |
| `plugin/` | The Obsidian plugin. |
| `packages/site` | The lynter.dev site. |
| `examples/` | Sample vaults with a `lynter.yaml` each. |
| `docs/` | The `lynter.yaml` key reference. |
| `packaging/` | Homebrew and npm packaging files, and the bundled license texts. |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) to run the checks. Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md), and [SUPPORT.md](SUPPORT.md) says where to ask for help.

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md) rather than opening a public issue.

## License

MIT. See [LICENSE](LICENSE). Third-party material and its licenses are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
