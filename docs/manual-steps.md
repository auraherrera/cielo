# Interactive setup steps

## Catppuccin for VS Code

Cielo versions the **Cielo Catppuccin** VS Code profile at `config/vscode/cielo.code-profile`. To apply it without replacing the existing default profile:

1. Open VS Code's Profiles editor (Manage gear → Profiles).
2. Select **Import Profile...** from the New Profile menu.
3. Choose `config/vscode/cielo.code-profile` from the Cielo checkout and create the profile. VS Code imports the listed Catppuccin theme and icon extensions with the Macchiato color and icon themes.
4. Choose **Profiles: Switch Profile** and select **Cielo Catppuccin**, or open a new window with that profile.

The profile keeps the theme settings isolated from the default profile. To remove it, use **Profiles: Delete Profile** in VS Code. Edit the checked-in profile to change these preferences.

## Catppuccin Zsh syntax highlighting

Cielo uses the Catppuccin Macchiato style from `catppuccin/zsh-syntax-highlighting`. It sources the style before Antigen activates `zsh-syntax-highlighting`, following the upstream ordering requirement. The vendored style and its MIT license are in `config/zsh/`.

## iTerm2 profiles

Cielo installs the versioned profiles from `config/iterm2/dynamic_profiles.json` into iTerm2's Dynamic Profiles directory. iTerm2 loads those profiles while it is running; choose **Cielo Default** or **Cielo Floating** from the profile menu. Their working-directory setting is omitted so iTerm2 uses its standard home-directory default on each Mac. The floating profile retains its configured hotkey. The selected Roboto Mono Powerline font is installed through Homebrew. To change profile settings, edit the JSON in Cielo and rerun/resume setup; Cielo backs up an existing managed copy and rollback restores it.

## Install uv first

On a fresh Mac, use Astral's official installer to make `uv` available; Cielo uses uv to select a compatible Python runtime and manage project dependencies (Python 3.11 or later). This is the one bootstrap prerequisite before the Cielo CLI can run.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then use `uv run cielo bootstrap` to check/install Apple Command Line Tools and Homebrew.


## Apple Command Line Tools

On a clean Mac, run `xcode-select --install` when prompted. Finish the Apple installer and rerun setup. The project must verify the selected tools path before using Git or Homebrew.

## Podman Desktop and local kind cluster

Use the official Podman Desktop macOS installer. Complete its engine installation and create a Podman machine in the UI when prompted. Return to the setup runner and resume; it should verify the engine and machine before creating the cluster. Cluster creation uses the Podman provider. Do not delete the machine or its data as an automatic rollback action.

## GitHub SSH key on a future Mac

1. Check for an existing key and verify the GitHub connection before creating anything: `ssh-add -l` and `ssh -T git@github.com`.
2. If no usable key is available, create a new Ed25519 key with a passphrase (`ssh-keygen -t ed25519 -C "your_email@example.com"`). Never place the private key in this repository or a setup log.
3. Add the public key to the macOS keychain/SSH agent or the user's chosen password-manager SSH agent.
4. Add the public key to GitHub using the GitHub account settings or `gh ssh-key add` after interactive `gh auth login`.
5. Verify with `ssh -T git@github.com` and `git ls-remote git@github.com:OWNER/REPOSITORY.git`.

Never overwrite an existing key. Back up or transfer a private key only through the user's chosen secure password-manager flow.

## AWS CLI v2 and AWS CDK v2

Install AWS CLI v2 from the `awscli` Homebrew formula and verify `aws --version` reports `aws-cli/2`. The official AWS installer is the vendor-supported alternative if Homebrew packaging becomes unsuitable. AWS CDK v2 CLI is installed with npm (`npm install --global --prefix "$HOME/.local" aws-cdk`); it requires Node.js 22.x or later, and AWS recommends a supported Node.js LTS version. The current profile selects Node 24 LTS. Verify with `node --version` and `cdk --version`.

Do not configure a credential during software installation. If the work account uses AWS IAM Identity Center, run `aws configure sso` and `aws sso login` interactively using organization-provided values. Do not put start URLs, account details, profiles, or cached tokens in the repository. If the organization uses a different authentication method, follow that method instead.
