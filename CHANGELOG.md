# Changelog

All notable changes to Velvet Onion are documented here. This project follows [Semantic Versioning](https://semver.org/) as far as a self-hosted application reasonably can.

## [0.5.0] — 2026-12-27

A 50-feature release. Full list with implementation locations and honest status: [FEATURES.md](FEATURES.md).

### Tor & privacy
- New Identity and a live circuit panel (guard/middle/exit) via the Tor control port.
- uBlock Origin preinstalled; Standard/Safer/Safest security levels; fingerprint-reduction toggle; search-engine choice.
- Onion-Location detection and a built-in DNS/traffic leak test.
- Bridges (obfs4/Snowflake) and exit-country pinning as **config** (`VELVET_BRIDGES`, `VELVET_EXIT_COUNTRY`) — bring your own bridge lines; not verified against real bridge infrastructure by the maintainer.

### Viewing & experience
- Clipboard sync, resolution/scaling controls, quality/bandwidth saver, installable PWA, dark/light themes, Hindi/English UI, mobile touch toolbar.

### Session, bookmarks & files
- Encrypted session restore; bookmark import/export; favorites folders & tags.
- File download/upload, download manager, screenshot, save-as-PDF and print-to-PDF.
- Remote audio as an **experimental, opt-in** feature (`VELVET_AUDIO_EXPERIMENTAL=1`, off by default).

### Safety & access
- Panic button, configurable auto-wipe, multiple passkeys per workspace, one-time recovery codes, optional TOTP 2FA, login alerts (webhook), time-limited guest view-only links, per-workspace activity log.

### Admin & operations
- Live per-workspace stats, workspace templates, expiry/scheduling, bulk CSV provisioning, encrypted backup/restore, update checker (notify-only), health alerts (webhook).

### Deploy & support
- Interactive `install.sh` (Docker checks, credential prompts, generated Tor control password/secrets, protected `.env`).
- Cloud templates for Hetzner, DigitalOcean and Oracle Cloud ARM in `cloud/` — **untested templates**, review before use.
- Multi-arch container images (`linux/amd64` + `linux/arm64`) via buildx for Raspberry Pi / ARM VMs — CI-built, not verified on every ARM board.
- Documentation website in `docs/` (GitHub Pages), sponsor setup (`.github/FUNDING.yml`, `SUPPORT.md`) and an optional paid setup/support enquiry page. Core remains free forever.
- Extension allowlist for admins; self-hosted demo mode (`VELVET_DEMO_MODE=1`). **There is no hosted public demo.**

### Security notes
- SECURITY.md expanded for the new attack surface: Tor control port, file transfer, guest links, recovery codes/TOTP. Read it before exposing a workspace beyond an SSH tunnel.
- Velvet Onion remains **not** a replacement for the official Tor Browser; the server operator can see the remote desktop.

## [0.4.1] and earlier

Prior releases (v0.4.1 and earlier, including the v0.3.0 banner release) predate this changelog. See [GitHub Releases](https://github.com/itspsr/velvet-onion/releases) and the git history for what shipped when: the original Firefox ESR + noVNC + Tor SOCKS5 workspace, passkey workspace lock, per-user workspaces, admin dashboard, encrypted favorites sync/backup, and CI integration checks.
