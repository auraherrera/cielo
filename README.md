# Cielo

Cielo is a repeatable setup project for a new personal Mac with work development tools. The first supported target is Apple Silicon macOS after Apple ID sign-in, with administrator access.

## Profile

- iTerm2, Oh My Zsh, Antigen, GitHub CLI, AWS CLI v2, AWS CDK v2, Node.js LTS, `kubectl`, `kind`, and Podman Desktop.
- A local `kind` cluster backed by Podman.
- GitHub SSH setup and recovery guidance for a future Mac.
- Credentials and private keys stay outside this repository.

`tiquicia` is a reference for preferences only. Cielo does not run its installer or copy its old configuration bundle. The [specification](docs/specification.md) records reference candidates separately from confirmed choices.

## Run Cielo

```sh
./setup.sh plan
./setup.sh preflight
./setup.sh bootstrap
./setup.sh apply
./setup.sh resume
./setup.sh verify
./setup.sh rollback RUN_ID
```

`preflight` is read-only. `apply` records a durable run journal and stops at interactive macOS steps. `resume` rechecks machine state before continuing. `rollback` previews its actions and reverses only changes attributed to that run; it keeps Homebrew dependencies and Podman VM data.

For the clean-Mac flow, Apple Command Line Tools and Homebrew are bootstrapped first. Podman Desktop setup remains an interactive checkpoint. Read [manual steps](docs/manual-steps.md) before signing into GitHub or AWS.

## Current status

The Cielo files are a first implementation draft. A preflight was completed on the target Mac. An apply attempt stopped at Homebrew's nested sandbox before installing Antigen or changing shell configuration; the run journal recorded and compensated the failed task. No Cielo packages or user configuration were installed by that run. See the [specification](docs/specification.md) for the execution, resume, rollback, testing, and remaining inventory decisions.
