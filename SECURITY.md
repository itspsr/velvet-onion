# Security Policy

## Reporting a vulnerability

Please do not disclose security vulnerabilities in a public issue, discussion, or pull request.

Use GitHub's **Security** tab and select **Report a vulnerability** to send a private report to the maintainer. Include the affected version or commit, the impact, clear reproduction steps, and any relevant logs or screenshots. Avoid sharing real user data or secrets.

If private vulnerability reporting is unavailable, contact the maintainer through the contact options on the GitHub profile and ask for a private disclosure channel.

## Scope

Reports are welcome for security issues in this repository and its documented deployment or usage paths — including the gateway/auth, passkey/TOTP/recovery flows, Tor control integration, file transfer, guest links, admin dashboard, installer, and container/network isolation. Please distinguish confirmed vulnerabilities from general hardening suggestions.

## Response

The maintainer will review reports as time permits. Please allow reasonable time for triage and coordinated disclosure. There is no bug-bounty program or guaranteed response-time commitment.

## Security model & honest limits

- **Not Tor Browser.** Velvet Onion is Firefox ESR routed through Tor. It lacks the official Tor Browser's fingerprinting uniformity and per-site circuit isolation. For sensitive browsing use [Tor Browser](https://www.torproject.org/download/) on a trusted device.
- **The operator can see the desktop.** Whoever runs the server (and their cloud provider's hypervisor) can observe the remote session, files, and keystrokes inside it. Only self-host, or use a workspace run by someone you fully trust. Every viewer of a workspace shares that workspace's desktop.
- **Network isolation** is the core guarantee: Firefox is on a Docker internal network with locked proxy settings; web traffic and DNS go through Tor SOCKS5, direct egress is blocked, and WebRTC/HTTP3/DoH/DNS-prefetch are disabled. A bug that lets the browser reach the internet (or the host/LAN) directly is a serious vulnerability — please report it privately.
- **Fingerprinting** is reduced, not eliminated: the fingerprint toggle and security levels help, but sites can still distinguish this Firefox from Tor Browser.

## Attack-surface notes (v0.5.0)

- **Tor control port** powers New Identity and the circuit panel. It must stay on the internal Docker network, password-authenticated (`VELVET_TOR_CONTROL_PASSWORD` / `HashedControlPassword`), and **never** be published to the host or internet. Anyone with control-port access can reconfigure Tor and deanonymise the session. Treat the control password like a root password; it lives only in `.env` (chmod 600).
- **File upload/download** moves files between your device and the remote workspace. Uploaded files are untrusted input to the workspace; downloaded files are untrusted output from websites. Scan downloads before opening them on your own device, and never upload secrets you wouldn't put on the server. Path traversal or escaping the workspace downloads directory via file transfer is a vulnerability.
- **Guest view-only links** are bearer secrets: anyone holding the link can watch the desktop until it expires or is revoked. Keep expiries short, share over a trusted channel, revoke after use, and never reuse a guest link as a permanent share. A guest escaping view-only into control/input is a vulnerability.
- **Recovery codes** are one-time bearer secrets equivalent to a passkey. Store them offline; anyone with a code can unlock the workspace. Codes must be single-use and revocable — reuse or guessability is a vulnerability.
- **TOTP 2FA** secrets are stored server-side; protect `.env`, backups, and the admin dashboard accordingly. TOTP does not protect against a malicious/compromised operator.
- **Multiple passkeys** widen convenience and surface: review enrolled credentials, remove lost devices promptly, and keep the passkey origin (`VELVET_PASSKEY_ORIGIN`) stable and HTTPS-only.
- **Login/health alert webhooks** (`VELVET_WEBHOOK_URL`) send event metadata to a URL you choose. Use an HTTPS endpoint you control; a webhook URL is itself a secret.
- **Bridges / exit-country** config changes your anonymity set. Bridge lines you paste in are trusted input — only use bridges from the Tor Project or sources you trust.
- **Admin dashboard** has Docker-host privileges. Keep it loopback-only behind an SSH tunnel; bulk CSV provisioning and encrypted backup/restore handle credentials/config — treat backup files and CSVs as secrets even when encrypted.
- **Installer / cloud templates:** `install.sh` writes `.env` (chmod 600) and `users.htpasswd` (hash only); never commit either. Cloud user-data is visible in provider consoles/APIs — prefer interactive install over SSH to putting a password in user-data. Cloud templates are untested; review before use.
- **Demo mode** (`VELVET_DEMO_MODE=1`) is a disposable workspace you self-host. There is no hosted public demo; never run demo mode with real credentials or data.

## Hardening checklist for operators

1. Keep the gateway on loopback (SSH tunnel) or behind an HTTPS reverse proxy with a dedicated hostname; never expose it over plain HTTP to the internet.
2. Strong unique workspace passwords; enable passkeys (+ TOTP where appropriate); store recovery codes offline.
3. Keep Docker, the host OS, and Velvet Onion updated (update checker is notify-only by design).
4. One workspace per user; separate VMs when users need a stronger trust boundary than one Docker host.
5. Back up encrypted; test restores; protect `.env` and backup files like passwords.

Thank you for helping keep this project and its users safer.
