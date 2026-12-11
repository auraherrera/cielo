#!/bin/bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMMAND="${1:-plan}"

if [[ "$COMMAND" == "plan" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    exec python3 "$PROJECT_ROOT/scripts/setup.py" "$@"
  fi
  cat <<'EOF'
Planned setup: Command Line Tools, Homebrew, CLI/app inventory, shell config,
Podman Desktop onboarding, and a local kind cluster. This is a preview only.
EOF
  exit 0
fi

if [[ "$COMMAND" == "bootstrap" || "$COMMAND" == "apply" || "$COMMAND" == "resume" ]]; then
  if ! xcode-select -p >/dev/null 2>&1; then
    echo "Apple Command Line Tools are required. Starting Apple's interactive installer."
    xcode-select --install || true
    echo "Finish the installer, then rerun: $0 $COMMAND"
    exit 2
  fi

  if ! command -v brew >/dev/null 2>&1; then
    if [[ -x /opt/homebrew/bin/brew ]]; then
      eval "$(/opt/homebrew/bin/brew shellenv)"
    elif [[ -x /usr/local/bin/brew ]]; then
      eval "$(/usr/local/bin/brew shellenv)"
    else
    echo "Homebrew is missing. Installing from the official Homebrew bootstrap."
    NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    if [[ -x /opt/homebrew/bin/brew ]]; then
      eval "$(/opt/homebrew/bin/brew shellenv)"
    elif [[ -x /usr/local/bin/brew ]]; then
      eval "$(/usr/local/bin/brew shellenv)"
    fi
    fi
  fi

  if ! command -v python3 >/dev/null 2>&1; then
    brew install python
  fi
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required to run the setup manager. Use '$0 bootstrap' first."
  exit 2
fi

if [[ "$COMMAND" == "bootstrap" ]]; then
  exec python3 "$PROJECT_ROOT/scripts/setup.py" plan
fi

exec python3 "$PROJECT_ROOT/scripts/setup.py" "$@"
