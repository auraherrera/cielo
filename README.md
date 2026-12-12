[![Quality gate status](https://sonarcloud.io/api/project_badges/measure?project=auraherrera_cielo&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=auraherrera_cielo)

# Cielo

Cielo is a repeatable setup project for a new personal Mac with work development tools. The first supported target is Apple Silicon macOS after Apple ID sign-in, with administrator access.

## Profile

- iTerm2, Oh My Zsh, Antigen, GitHub CLI, AWS CLI v2, AWS CDK v2, Node.js LTS, `kubectl`, `kind`, and Podman Desktop.
- A local `kind` cluster backed by Podman, with `tmux` installed for the configured Antigen plugin.
- Cielo-managed iTerm2 Dynamic Profiles for the default and floating windows.
- GitHub SSH setup and recovery guidance for a future Mac.
- Credentials and private keys stay outside this repository.

`tiquicia` is a reference for preferences only. Cielo does not run its installer or copy its old configuration bundle. The [specification](docs/specification.md) records reference candidates separately from confirmed choices.

## Python environment

Cielo's runner is split into small Python modules by responsibility, and the project environment is declared in `pyproject.toml`; use [uv](https://docs.astral.sh/uv/) to select Python and manage Python dependencies. Python 3.11 is the minimum supported version, not a runtime pin; without `--python`, uv uses a compatible interpreter or downloads one when needed. Native macOS applications and command line tools remain in the Homebrew manifest, and AWS CDK remains an npm package because it is a Node.js CLI.

The package is organized around small responsibilities: `cli` for commands, `journal` for durable run state, `system` for Homebrew and subprocess access, `packages`, `shell`, and `iterm` for installs and configuration, `containers` for Podman/kind, and separate `runner`, `verification`, and `rollback` workflows.

On a fresh Mac, install uv using Astral's official installer, then run Cielo through uv:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
uv run --locked cielo plan
uv run --locked cielo bootstrap
uv run --locked cielo preflight
uv run --locked cielo apply
uv run --locked cielo resume
uv run --locked cielo verify
uv run --locked cielo rollback RUN_ID
```

`--locked` makes uv use the committed `uv.lock` and fail if it needs updating. `bootstrap` checks for Apple Command Line Tools and Homebrew. macOS requires you to finish the interactive Command Line Tools installer before continuing. `preflight` is read-only. `apply` records a durable run journal and stops at interactive macOS steps. `resume` rechecks machine state before continuing. `rollback` previews its actions and reverses only changes attributed to that run; it keeps Homebrew dependencies and Podman VM data.

The iTerm2 profiles are stored in `config/iterm2/dynamic_profiles.json` and installed under `~/Library/Application Support/iTerm2/DynamicProfiles/`. iTerm2 loads Dynamic Profiles while it is running; select **Cielo Default** or **Cielo Floating** from its profile menu. The profiles leave working directory unset so iTerm2 uses the current Mac user's home directory. The floating window keeps its exported hotkey. Edit the project JSON to change the profiles; setup backs up an existing Cielo-owned copy, and rollback restores that backup. The Roboto Mono Powerline font used by the profiles is installed as a Homebrew cask.

Cielo uses the Catppuccin Macchiato style for `zsh-syntax-highlighting`. It stores the upstream style file in `config/zsh/`, installs a managed copy under `~/.config/cielo/`, and sources it before Antigen activates the highlighting plugin. See the [upstream Catppuccin instructions](https://github.com/catppuccin/zsh-syntax-highlighting#usage); the vendored style is covered by its included MIT license.

The VS Code setup is a versioned profile at `config/vscode/cielo.code-profile`. It installs the Catppuccin VS Code theme and icon extensions and selects their Mocha variants, with recommended semantic highlighting and terminal contrast settings. Import it from VS Code's Profiles editor to keep these preferences separate from existing settings; see [manual steps](docs/manual-steps.md#catppuccin-for-vs-code).

For Cielo's Python development dependency, run `uv sync --locked --group dev`; then run checks with `uv run --locked --group dev pytest`.

Read [manual steps](docs/manual-steps.md) before signing into GitHub or AWS.

## Current status

The Cielo files are a first implementation draft. A preflight was completed on the target Mac. An apply attempt stopped at Homebrew's nested sandbox before installing Antigen or changing shell configuration; the run journal recorded and compensated the failed task. No Cielo packages or user configuration were installed by that run. See the [specification](docs/specification.md) for the execution, resume, rollback, testing, and remaining inventory decisions.
