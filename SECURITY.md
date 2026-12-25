# Security Policy

[Leer en español](SECURITY.es.md)

Escriba runs in the background, reads the text you select and your clipboard, and keeps the API keys of your AI providers, so we take security reports seriously. Thank you for taking the time to report vulnerabilities responsibly.

## Supported versions

Security fixes land on the `main` branch and in the **latest stable release**. Older minor lines do not get backports, so please always update to the most recent version (Escriba can update itself from GitHub Releases).

| Version | Supported |
| :--- | :--- |
| `1.7.x` (latest stable) | ✅ Yes |
| `< 1.7.0` | ❌ No |

## How to report a vulnerability

1. **Do not** open a public GitHub issue, discussion or pull request that describes the vulnerability or includes exploit code.
2. Report it privately through **GitHub's private vulnerability reporting**: go to the repository's **Security** tab and choose **Report a vulnerability** (direct link: <https://github.com/cgarciagl/escriba/security/advisories/new>).
3. If that option is not available, open a public issue that only asks for a private contact channel, **without any details** about the vulnerability, and the maintainer will reach out.

Please include in your report:

- A clear description of the vulnerability and the attack vector.
- Detailed steps to reproduce it.
- The Escriba version, whether you use the prebuilt executable or run from source, and your operating system (Windows, macOS or Linux, and X11 or Wayland on Linux).
- The AI provider involved (Google Gemini or an OpenAI-compatible one such as Ollama, LM Studio, OpenAI or OpenRouter), if relevant.
- The estimated impact on the confidentiality or integrity of your data.

## Response process

These timelines are best-effort goals of the maintainer:

- **Acknowledgement:** an initial reply within **48 hours**.
- **Assessment and fix:** severity analysis and a fix prepared in a private branch or a private security advisory.
- **Coordinated disclosure:** a disclosure window agreed with the reporter (usually once the fixed version is released, or up to 30 days after the report).
- **Credit:** optional acknowledgement in the release notes and the security advisory.

## Scope

In scope:

- How Escriba stores and handles secrets (API keys) and its configuration files.
- Clipboard handling, including the clipboard history and the detection of private content.
- The auto-updater (download, integrity check and replacement of the executable).
- The quick launcher, screen capture and any code that runs commands or opens files.
- The release executables published on this repository's GitHub Releases.

Out of scope:

- How each AI provider processes or stores the text you send to it: that depends on the provider you choose and its own policies.
- Vulnerabilities in third-party dependencies, unless Escriba uses them in an unsafe way.
- Attacks that require an attacker who already controls your user account or your machine.
- The macOS Gatekeeper warning: the prebuilt `Escriba.app` is not notarized, as the README explains.

## Security design principles

For reference when reviewing the code:

- **Protected secrets:** API keys are encrypted with DPAPI on Windows, stored in the Keychain on macOS, and in the session keyring (Secret Service via `secret-tool`) on Linux. When the Linux keyring is not available, they fall back to `config.json` with `0600` permissions.
- **Verified updates:** the updater only installs a release automatically when GitHub publishes the SHA-256 of the binary, and it checks the size and the hash of the download before replacing the app. If the replacement fails, the previous version is kept or restored.
- **Private clipboard content:** on Windows and Linux, content that password managers mark as private is left out of the clipboard history. macOS does not inspect the clipboard (see `AGENTS.md`).
- **Private error log:** `escriba.log` stores exception types and code locations, never exception messages, user text, AI responses or keys.
- **Local options:** with Ollama or LM Studio, text never leaves your machine.
