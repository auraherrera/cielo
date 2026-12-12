# Cielo: Mac setup specification and plan

## Goal
Create a maintainable, version-controlled project that helps set up a new MacBook to match the owner's preferred working environment, including components that are easy to forget. This document defines what to discover before choosing tools or writing setup automation.

## Current status
- Project name: Cielo; repository target: `auraherrera/cielo`.
- First implementation draft exists under `config/`, `scripts/`, `docs/`, and `tests/`.
- The target Mac preflight ran. The first apply stopped at Homebrew sandbox initialization before installing packages or changing shell files; the run journal recorded the failure and compensation.
- The existing attempt is [auraherrera/tiquicia](https://github.com/auraherrera/tiquicia), a small shell and dotfiles repository. Its root contains `tiquicia.sh`, Zsh/Tmux configuration, and an `osx/` directory with macOS-specific dotfiles.
- The README lists Oh My Zsh, Antigen, Tmux, Powerline, Awesome Fonts, and the `zsh-256color` plugin.
- No local checkout is present in this workspace; the assessment below is from the public repository contents.

## Principles
1. Start from a clean Mac and explicitly cover prerequisites, including the first tools needed to bootstrap the rest.
2. Separate declarative inventories (apps, packages, preferences) from scripts that perform actions.
3. Make setup repeatable and safe to rerun; detect existing state and avoid destructive changes.
4. Keep secrets, credentials, recovery codes, and personal data out of the repository. Document secure manual steps instead.
5. Distinguish machine-wide defaults from optional, work-specific, and device-specific choices.
6. Explain each item, its source, and whether it is required or optional.
7. Prefer supported macOS interfaces and package sources; record manual steps where automation is brittle or needs interactive approval.

## Target Mac baseline

The v1 workflow targets a personally owned Apple Silicon Mac with admin rights, starting after Apple ID sign-in. The preflight is read-only and does not inspect credential or configuration file contents. Device-specific inventories such as the OS build, installed apps, home-directory paths, and current shell state are not stored in this public project. The clean-start workflow must not assume Homebrew or Apple Command Line Tools are already installed, and must not infer the desired inventory from apps that happen to be present.

## User-confirmed first profile and day-one inventory

Profile: **personal + work tools**. First setup starts after Apple ID sign-in on fresh macOS. Rollback preference: back up changed files and reverse only items installed by the setup run.

| Item | Status | Notes / verification |
| --- | --- | --- |
| iTerm2 | Required | Install and verify app launch; preserve an existing installation. |
| Conductor | Required | Install the `conductor` Homebrew cask; preserve an existing app in `/Applications` or `~/Applications`. |
| iTerm2 profiles | Required | Install the reviewed `Cielo Default` and `Cielo Floating` Dynamic Profiles from versioned JSON, keep the exported floating-window hotkey, leave working directory unset to use iTerm2's home-directory default, install the profile's Roboto Mono Powerline font, and back up/restore the Cielo-managed profile file. |
| Tmux | Required | Install the `tmux` executable because the configured Antigen tmux plugin checks for it during Zsh startup; include it in package verification and expose Homebrew's binary directory in the managed shell PATH. |
| Zsh syntax highlighting theme | Required | Use the Catppuccin Macchiato style from `catppuccin/zsh-syntax-highlighting`; source it before Antigen activates `zsh-syntax-highlighting`, and include the managed theme file in backup and rollback. |
| PyCharm (free core feature set) | Required | Install the current unified PyCharm cask; JetBrains discontinued the separate Community Edition and provides its core features in unified PyCharm for free. |
| Visual Studio Code | Required | Install the `visual-studio-code` Homebrew cask and preserve an existing app installation. |
| VS Code Catppuccin | Required | Keep a dedicated importable VS Code profile in `config/vscode/` with Catppuccin Macchiato color and icon themes, official extensions, and recommended settings; import through the Profiles editor so existing default settings remain intact. |
| Oh My Zsh | Required | Install after base Zsh is available; verify shell startup. |
| Antigen | Required | User specifically named it; verify plugin manager initializes. |
| GitHub CLI (`gh`) | Required | Install, verify `gh --version`; login remains interactive and must not be scripted with credentials. |
| AWS CLI v2 | Required | Install via Homebrew formula `awscli`, verify `aws --version` reports major version 2. AWS profile/SSO login remains interactive; never create or copy credentials. |
| AWS CDK v2 CLI | Required | Install global npm package `aws-cdk` under `~/.local`; verify `cdk --version` reports v2. |
| Node.js | Required dependency | Use Node.js 24 LTS via Homebrew `node@24` for the CDK CLI; review AWS CDK's current Node LTS support when updating this major version. |
| Kubernetes tooling | Required | Install `kubectl` and `kind`; user chose a local kind cluster using Podman. Keep kubeconfig and cluster credentials outside setup inventory and backups. |
| Podman Desktop and CLI | Required | Install `podman` and the Podman Desktop app through Homebrew for one package-managed setup. Podman Desktop machine creation still requires interactive onboarding; verify `podman info`, then create and verify the kind cluster using Podman. Preserve an existing Podman CLI installation. |
| Git and Apple Command Line Tools | Bootstrap prerequisite | Needed for source checkout/build and the GitHub workflow. On a fresh Mac, check/install Command Line Tools before depending on Git. |
| Homebrew | Selected v1 package manager | Present on observed machine; bootstrap must install it on a clean Mac and safely adopt it when already present. |

## Existing repository assessment

The repository captures real preferences that should inform the new inventory: Zsh with Oh My Zsh and Antigen, Git/AWS/Pip/Tmux shell plugins, the `af-magic`/`miloshadzic` themes, Tmux with a `Ctrl-A` prefix and Vim-like pane navigation, Vim with Powerline, and a Tmux session named `puravida`. These are candidate preferences, not yet confirmed as still wanted.

The current bootstrap script is explicitly Ubuntu-oriented: it uses `apt`, installs Zsh and Python 2-era Powerline packages, and downloads configuration through `git.io` short links. It does not provide a macOS bootstrap flow. The `osx/` dotfiles are a partial macOS-specific attempt, but they contain a hard-coded absolute home-directory path, assume Oh My Zsh/Antigen/Tmux/Powerline already exist, and reference Tmux status scripts under `~/.tmux_scripts` that are not in the repository root listing. This is a concrete example of the missing dependency inventory the new project should address.

The repository is mainly shell environment configuration. It does not currently describe or install a broader Mac setup such as GUI applications, developer runtimes, system preferences, security/recovery, accounts, or personal data. Those areas still need discovery. Treat `tiquicia` as a reference only: do not run its old installer or copy its config verbatim. Rebuild only selected preferences as new, reviewed, idempotent steps in the new setup project.

## `tiquicia` migration inventory

| Existing repo item | Current status | Notes for migration |
| --- | --- | --- |
| Oh My Zsh | Confirmed required | User named it for the new setup. |
| Antigen | Confirmed required | User named it for the new setup. |
| Zsh plugins: `aws`, `git`, `pip`, `tmux`, `command-not-found`, `zsh-syntax-highlighting`, `zsh-256color` | Candidate, not yet individually confirmed | Preserve in the inventory; choose which are still useful and supported before adding to shell config. |
| Themes: `af-magic` and `miloshadzic` | Candidate; repo has conflicting choices | Ask which theme to retain, if any. |
| Tmux with `Ctrl-A`, pane/window movement, synchronized panes, custom status bar | Candidate, not yet confirmed | Tmux settings exist in both root and `osx/`; review for current Tmux compatibility before migration. |
| Vim with Powerline | Candidate, not yet confirmed | Existing `.vimrc` hard-codes an old Python 2 path. Rebuild config without machine-specific paths if retained. |
| Powerline fonts / Awesome Fonts | Candidate, not yet confirmed | README mentions Awesome Fonts; Tmux status uses Powerline glyphs. Determine whether these are still wanted. |
| Tmux helper scripts | Present in `osx/tmux_scripts/` | `battery.sh` reads `pmset`; `uptime.sh` displays uptime; `music.sh` uses AppleScript to read the current Spotify track. The music script therefore requires Spotify and macOS Automation permission. |
| Auto-start Tmux session `puravida` | Candidate, not yet confirmed | Shell startup currently launches Tmux automatically; this should be opt-in if retained. |
| Tmux clipboard helper `reattach-to-user-namespace` | Candidate dependency | Tmux config references it for clipboard copy; confirm need on the target macOS/Tmux versions. |

The Tmux helper scripts do exist in the repository under `osx/tmux_scripts/`; they were missed in the first root-only listing. Use these files as references when defining new setup components; do not execute or copy them directly. The runnable project currently covers only the confirmed Oh My Zsh/Antigen baseline and the confirmed app/CLI stack. It does not yet install or apply the other `tiquicia` candidates.

## Discovery plan

### 1. Establish the baseline
Record supported Mac models/architectures, macOS versions, account type and permissions, whether setup starts before or after Apple ID sign-in, and whether the machine is personal, work-managed, or both. Identify network, VPN, and admin-password constraints.

### 2. Inventory what the user relies on
For each category below, list the desired item, purpose, required/optional status, installation source, setup steps, and verification method.
- Core tools: package manager, command line utilities, terminal, shell, editor/IDE, Git and credential flow.
- Applications: browsers, communication, productivity, development, media, utilities, menu bar tools.
- Developer runtimes and tools: languages, SDKs, containers/virtualization, databases, cloud CLIs, certificates.
- Preferences: Dock, Finder, keyboard, trackpad, screenshots, display, appearance, defaults, login items.
- Shell/editor configuration: dotfiles, plugins, fonts, themes, key bindings, aliases.
- Accounts and services: Apple ID, GitHub, password manager, cloud storage, work accounts, VPN.
- Security and recovery: FileVault, firewall, OS updates, backups, recovery methods, SSH keys and passkeys.
- Personal data: files/photos/music and migration source; do not put data itself in setup scripts.

### 3. Capture the working machine
Use read-only inventory and user walkthroughs to find installed apps, package-manager lists, shell/editor settings, and relevant macOS preferences. Compare against what is actually used. Exclude stale, licensed, employer-managed, or machine-specific items unless explicitly desired.

### 4. Resolve automation boundaries
For every item, decide whether it can be installed/configured unattended, needs a one-time interactive step, relies on a paid license/account, or should be left to Migration Assistant / MDM / manual setup. Define ordering and reboot/sign-in checkpoints.

### 5. Prioritize and validate the specification
Mark each item `required`, `optional`, `work-only`, or `deferred`. Confirm the clean-install path and the expected end state. Only then select implementation and create the new GitHub repository.

## Draft functional specification

### Inputs
- A supported Mac with a clean or newly created user account.
- Internet access and administrator access where required.
- The personal + work setup profile.
- User-provided interactive credentials when prompted; never stored by the project.

### Required outcomes
- A documented bootstrap path that does not assume a package manager, Git, or shell framework is already installed.
- A categorized, reviewable inventory of desired applications, packages, system settings, and manual account steps.
- A staged setup flow: prerequisites → core tooling → apps/runtimes → user configuration → manual sign-ins and final verification.
- Safe repeatability: re-running setup reports current state and does not overwrite user data or silently weaken security.
- Runtime plan/preview, durable run journal, postcondition verification, restart-safe resume, and a per-task automated rollback strategy; plus development-time tests that inject failures and exercise those behaviors.
- Clear logs/errors and instructions for resuming after interruption.
- A verification checklist showing the machine is ready for the owner's normal work.
- A way to skip optional components and to understand what each step changes.

### Non-goals for the first version
- Storing passwords, API keys, private keys, recovery codes, or tokens in Git.
- Replacing Apple Setup Assistant, Migration Assistant, employer MDM, or a password manager.
- Automatically copying personal files or making destructive disk/account changes.
- Assuming one Mac model, one architecture, or one macOS release until the baseline is confirmed.

### Project structure
- `README`: purpose, prerequisites, first-run steps, recovery and update instructions.
- `docs/inventory`: categorized setup inventory and decisions.
- `docs/manual-steps`: sign-ins, licenses, privacy prompts, and steps that require human action.
- `cielo/`: a small Python package with separate CLI, journal, system, task, verification, and rollback modules.
- `config`: package/app manifests and non-secret preferences.
- `scripts`: focused, idempotent setup and verification actions.
- `tests`: runner behavior and failure-recovery coverage, run in the uv-managed development environment.

## Automated run behavior: verify, resume, and roll back

These are requirements for the **installer's behavior while it is running**, not only for development-time tests.

### Execution model
- Run setup as a sequence of small, named phases and tasks, each with declared prerequisites, actions, verification, and recovery behavior.
- Maintain a run journal with a run ID, timestamps, task status (`pending`, `running`, `succeeded`, `failed`, `rolled_back`, `needs_manual_action`), outputs, and backup locations. Never store secrets in the journal.
- Mark a task succeeded only after its postcondition check passes. A command returning exit code 0 alone is not sufficient when the result can be checked directly.
- Before applying changes, show a plan of actions and identify the tasks requiring interactive login, privilege escalation, restart, or manual approval. Support a preview/dry-run mode where the underlying operation supports it.

### Failure and safe resume
- Stop at the first failed task by default; summarize the failure, completed tasks, partial changes, logs, and next recommended action.
- On resume, inspect actual machine state and the run journal. Re-verify completed tasks, skip only those whose desired postconditions still hold, and safely retry the failed task. Do not simply continue from a task number or trust stale journal entries.
- Make tasks idempotent where possible. For non-idempotent operations, use a guard, a precondition/postcondition pair, or an explicit recovery routine so a retry cannot duplicate or corrupt work.
- Preserve run state across process restarts and reboots. Prompt for required user action, then continue from a verified checkpoint after the user returns.
- Keep logs for each task and use bounded retries only for transient failures (such as network availability); report when retries are exhausted. Never silently ignore a failed task and proceed as if setup succeeded.

### Automated rollback
- Every mutating task must declare a rollback strategy before it can be included: (1) automatic compensating action, (2) restore a captured backup, (3) snapshot/generation rollback, or (4) no automated rollback, with reason and recovery instructions.
- If a task's verification fails, the runner should execute its declared compensation and verify the restored state. If compensation fails, stop and report both failures with recovery steps.
- A phase should be treated as a transaction where practical: stage file changes, validate them, then activate; retain the previous known-good version until checks pass.
- Track provenance so rollback removes only items this setup run installed or changed. Never remove a pre-existing package or overwrite/delete an existing user file as an implicit cleanup.
- Some Mac actions cannot be reliably reversed by a script (account sign-ins, OS upgrades, privacy prompts, firmware/security settings). These should be isolated from transactional phases, explicitly called out in the plan, and require a backup/recovery path or remain manual.
- Provide a command to roll back a selected run or phase, plus a dry-run view of the rollback actions. Keep backups until the user explicitly prunes them or a documented retention policy expires.

### Development-time testing of those behaviors
Test the runner on disposable macOS environments by injecting failures after representative mutations, killing the process mid-task, rebooting mid-run, resuming, running twice, and invoking rollback. Verify that it neither repeats non-idempotent actions nor removes state that existed before the run. Test dry-run output and all automatic compensation paths. This validates the automated process itself, beyond linting the scripts.

## Tooling decision

Use `uv` for the Python runtime and project dependencies. It does not install native macOS applications, AWS CLI, Kubernetes binaries, Podman Desktop, or the Node-based AWS CDK CLI; those stay with Homebrew or npm.


| Option | Useful for | Fit and caveats for this project |
| --- | --- | --- |
| Ansible | Ordered, repeatable tasks across packages, files, shell setup, and system settings | Good candidate for orchestration and idempotent convergence. It has check and diff modes, but support varies by module; the Homebrew formula/cask modules require Homebrew to be installed already. Therefore the bootstrap still needs a minimal first-run path, and unsupported or interactive macOS steps need explicit handling. Check mode is simulation, not proof that every task is safe. |
| chezmoi | User dotfiles and machine-specific templates | Strong focused option for config files: diff/status and dry-run preview help avoid clobbering user files. It does not install or configure the whole Mac by itself, so it could pair with a separate package/configuration tool. |
| Homebrew Bundle | Reproducible Homebrew formula/cask inventory | A likely fit for CLI and GUI app lists after Homebrew exists. Use install-only behavior during the first run; avoid cleanup/removals unless explicitly requested. It does not cover all macOS preferences or interactive account setup. |
| nix-darwin | Declarative package and selected macOS configuration | Offers a more declarative model and generations, but introduces Nix and its own learning/maintenance requirements. Evaluate only if reproducibility and rollback across system generations are worth that complexity. |
| Focused shell bootstrap | First-run prerequisites and small glue tasks | Can be the smallest entry point, but needs careful error handling, checks, logging, backups, and idempotence. Avoid growing it into a large hard-to-test installer. |

**Implementation direction for v1:** use a Python runner invoked through uv, with Python runtime and development dependencies declared in `pyproject.toml`. Its `bootstrap` subcommand checks/installs Apple Command Line Tools and Homebrew. Homebrew manages native Mac applications and command line tools, while npm installs the AWS CDK Node.js CLI. The runner maintains a persistent journal, managed shell configuration, and explicit manual checkpoints for Podman Desktop machine onboarding and cloud/GitHub authentication. Keep the package list install-only; do not use cleanup to remove unrelated apps. Ansible remains an option, but would need an extra wrapper for durable journal/resume and compensation, so it is not the selected fit for this single personal Mac. Test the Python runner's preview, interruption, resume, verification, and rollback behavior before applying changes to the target. Podman upstream recommends the macOS `.dmg` installer for stability and lists Homebrew as an alternative; Cielo uses Homebrew so it can journal and roll back the app and CLI installation consistently. Podman Desktop machine creation still requires interactive onboarding. Podman Desktop's built-in Kind extension or the `kind` CLI can create a local cluster, but setup must verify the Podman provider and avoid deleting user workload data during rollback.

References: [Podman Desktop macOS installation](https://podman-desktop.io/docs/installation/macos-install), [Podman Homebrew formula](https://formulae.brew.sh/formula/podman), [Spotify Homebrew cask](https://formulae.brew.sh/cask/spotify), [Podman machine](https://podman-desktop.io/docs/podman/creating-a-podman-machine), [Podman Desktop Kind extension](https://podman-desktop.io/docs/kind/installing-extension), [kind rootless Podman support](https://kind.sigs.k8s.io/docs/user/rootless/), [kubectl macOS installation](https://kubernetes.io/docs/tasks/tools/install-kubectl-macos/), [AWS CLI installation](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), [AWS CDK CLI installation](https://docs.aws.amazon.com/cdk/v2/guide/getting-started.html), [AWS CDK Node.js support](https://docs.aws.amazon.com/cdk/v2/guide/node-versions.html), [AWS SSO configuration](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html), [GitHub CLI macOS installation](https://github.com/cli/cli/blob/trunk/docs/install_macos.md), [Antigen Homebrew formula](https://formulae.brew.sh/formula/antigen), [Ansible check and diff mode](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html), [Ansible playbook validation options](https://docs.ansible.com/projects/ansible/latest/user_guide/playbooks_intro.html), [Ansible Homebrew formula module](https://docs.ansible.com/projects/ansible/latest/collections/community/general/homebrew_module.html), [Ansible Homebrew cask module](https://docs.ansible.com/projects/ansible/latest/collections/community/general/homebrew_cask_module.html), [chezmoi command overview](https://www.chezmoi.io/user-guide/command-overview/), [nix-darwin](https://github.com/nix-darwin/nix-darwin).

## Remaining decisions for later Cielo iterations
1. What is the minimum macOS release to support? Apple Silicon is the initial chip target.
2. Confirm how broad the work profile should be beyond the tools already listed.
3. If the current GitHub SSH key is not available on a future Mac, should the recovery walkthrough use Apple Keychain or the 1Password SSH agent?
4. Which `tiquicia` candidates remain wanted: plugin set, `af-magic` or `miloshadzic` theme, Tmux and its key bindings/status scripts, Vim/Powerline/fonts, and auto-started `puravida` session?
5. Which macOS preferences should setup automate (Dock, Finder, keyboard, appearance, defaults, etc.)?
6. Should user files be restored separately, for example through iCloud or Migration Assistant?
7. Should the repository target only your own Mac or be safe for other users to adapt?

Confirmed for v1: Apple Silicon; personally owned with admin rights; personal + work tools; fresh macOS after Apple ID sign-in; preserve file backups and reverse only components installed by the current run; iTerm2, Spotify, Oh My Zsh, Antigen, GitHub CLI, AWS CLI v2, AWS CDK v2, Node.js LTS, `kubectl`, `kind`, Podman Desktop and CLI, local kind cluster using Podman; add a GitHub SSH-key setup/recovery walkthrough; never commit private keys or authentication data. AWS CLI, AWS CDK, Node, Kubernetes, and Podman installation/auth steps are documented in the project.

## Acceptance criteria for the plan
- Every desired setup item has an owner-approved status and category.
- Clean-machine prerequisites and ordering are explicit.
- Every automated action has a stated purpose and verification method.
- Interactive and secret-bearing steps are clearly identified and excluded from source control.
- Supported hardware/OS and required access are stated.
- Implementation approach is chosen only after the inventory and boundaries are agreed.
