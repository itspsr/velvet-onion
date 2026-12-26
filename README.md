# Velvet Onion — Self-Hosted Remote Browser with Tor, Firefox, noVNC & Docker

**Velvet Onion is a free, open-source, self-hosted remote browser for privacy:** Firefox ESR runs on your own Linux server or cloud VM, noVNC streams its desktop to any device, and all web traffic and DNS are routed through the **Tor** network (SOCKS5) — including v3 **.onion** services. Deploy with Docker Compose, lock workspaces with passkeys, and give each user an isolated browser, Tor process and network.

[![GitHub stars](https://img.shields.io/github/stars/itspsr/velvet-onion?style=flat-square)](https://github.com/itspsr/velvet-onion/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/itspsr/velvet-onion?style=flat-square)](https://github.com/itspsr/velvet-onion/forks)
[![License: MIT](https://img.shields.io/github/license/itspsr/velvet-onion?style=flat-square)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/itspsr/velvet-onion?style=flat-square)](https://github.com/itspsr/velvet-onion/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/itspsr/velvet-onion/containers.yml?branch=main&style=flat-square&label=containers)](https://github.com/itspsr/velvet-onion/actions/workflows/containers.yml)
[![Docker](https://img.shields.io/badge/docker-compose-2496ED?style=flat-square&logo=docker&logoColor=white)](compose.yaml)
[![Sponsor](https://img.shields.io/badge/♥-Sponsor-db2777?style=flat-square)](https://github.com/sponsors/itspsr)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support-ff5f5f?style=flat-square&logo=kofi&logoColor=white)](https://ko-fi.com/bharatboxcloud)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-Support-ffdd00?style=flat-square&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/Bharatboxcloud)

![Velvet Onion self-hosted Tor remote browser — Firefox ESR, noVNC, Docker](banner.png)

[🌐 Website](https://itspsr.github.io/velvet-onion/) · [✨ All 50 features](FEATURES.md) · [🚀 Quick start](#quick-start) · [🔐 Security & privacy](#security--privacy--honest-scope) · [❓ FAQ](#faq) · [♥ Support](#support) · [📦 Releases](https://github.com/itspsr/velvet-onion/releases/latest)

> **Support:** Velvet Onion is free forever (MIT, no premium locks). If it helps you, consider [sponsoring on GitHub](https://github.com/sponsors/itspsr), [Ko-fi](https://ko-fi.com/bharatboxcloud), or [Buy Me a Coffee](https://buymeacoffee.com/Bharatboxcloud). Optional paid setup/support enquiries: [support page](https://itspsr.github.io/velvet-onion/support.html) · [SUPPORT.md](SUPPORT.md).

![Illustrated Velvet Onion workspace showing the Tor indicator and session controls](browser-workspace.png)

<details>
<summary>▶ Play the walkthrough GIF</summary>

![Illustrated walkthrough of checking Tor, opening a favorite, and ending the remote session](browser-demo.gif)

</details>

_The preview and GIF illustrate the workflow using sample content._

## What is Velvet Onion?

A remote browser you host yourself. Instead of browsing from the device in your hand, you open a web page that streams a full Firefox desktop running on your server — and that Firefox can *only* reach the internet through Tor. It is built for people who want:

- **A browser that lives on their server** — open it from a phone, tablet, or borrowed laptop; tabs and favorites stay on the server, not the device.
- **Tor routing by construction** — Firefox sits on a Docker internal network with locked proxy settings; if Tor stops, there is no direct route out. Clearnet sites and `.onion` services both work.
- **Disposable sessions** — End session, panic button, and auto-wipe clear the profile and downloads; encrypted favorites/session restore survive only with your passphrase.
- **Per-user isolation** — separate browser, Tor process, volumes, and network per user, with passkey lock, TOTP, recovery codes, and an admin dashboard.
- **No SaaS, no telemetry** — there is **no hosted public demo** and no Velvet Onion cloud. Demo mode is a disposable workspace *you* self-host.

## Why not just use Tor Browser?

For sensitive browsing on a trusted device, you should — Velvet Onion is **not** a Tor Browser replacement (see [honest scope](#security--privacy--honest-scope)). Velvet Onion is for when you want a persistent, multi-device, multi-user remote workspace whose traffic exits via Tor, managed like any other self-hosted service.

## Feature highlights (v0.5.0 — 50 features)

| Area | Highlights |
| --- | --- |
| **Tor & privacy** | New Identity, live circuit panel, uBlock Origin, security levels, obfs4/Snowflake bridges *(config)*, exit country *(config)*, Onion-Location, leak test, fingerprint toggle, search-engine choice |
| **Experience** | Clipboard sync, resolution/scaling, bandwidth saver, PWA, dark/light, Hindi/English UI, mobile toolbar |
| **Session & files** | Encrypted session restore, bookmark import/export, favorites folders/tags, file download/upload, download manager, screenshot, save/print PDF, experimental audio flag *(no sound yet)* |
| **Safety & access** | Panic button, auto-wipe, multiple passkeys, recovery codes, TOTP 2FA, login alerts, guest view-only links, activity log |
| **Admin & ops** | Live stats, workspace templates, expiry/schedule, bulk CSV provisioning, encrypted backup/restore, update checker, health alerts |
| **Deploy** | Interactive `install.sh`, cloud templates *(untested)*, ARM64/Raspberry Pi images, docs website, extension allowlist, self-hosted demo mode |

👉 **Full table with implementation locations and honest status: [FEATURES.md](FEATURES.md)** · [Features page](https://itspsr.github.io/velvet-onion/features.html) · [CHANGELOG.md](CHANGELOG.md)

## Quick start

Requirements: a Linux host with Docker Engine, Docker Compose **2.33.1 or newer**, and OpenSSL. ~2 GB RAM per active workspace is a sensible starting point.

### Option 1 — interactive installer (recommended)

```bash
git clone https://github.com/itspsr/velvet-onion.git
cd velvet-onion
bash install.sh
```

The installer checks Docker/Compose/OpenSSL, prompts for a username and password (hidden input, confirmed), port, and optional passkey origin, generates a Tor control password and other secrets, writes `users.htpasswd` and a `.env` with `chmod 600`, and can start the stack for you. Secrets are never echoed. (`.env` and `users.htpasswd` are covered by `.gitignore` — never commit them.)

Then open <http://127.0.0.1:8080> and sign in. For a cloud VM, tunnel from your own computer first:

```bash
ssh -N -L 8080:127.0.0.1:8080 user@your-server
```

Select **Connect**, then **Check Tor**. Initial Tor bootstrap can take a few minutes (`docker compose logs -f tor`). Verify boundaries with `bash smoke-test.sh <username>`.

### Option 2 — manual Docker Compose

```bash
umask 077
printf 'velvet:%s\n' "$(openssl passwd -apr1)" > users.htpasswd
chmod 644 users.htpasswd
docker compose up -d --build
```

Open <http://127.0.0.1:8080> and sign in as `velvet`. Published multi-arch images (amd64 + arm64), once available for a release, can be used with `docker compose -f compose.yaml -f compose.images.yaml up -d --no-build --pull always`; if packages are pending or inaccessible, use the source build above.

### Cloud & ARM

Cloud-init/user-data templates for **Hetzner**, **DigitalOcean**, and **Oracle Cloud ARM** live in [`cloud/`](cloud/README.md). They are **untested templates** — review every line before use on real infrastructure. ARM64/Raspberry Pi support is via the CI buildx matrix (`linux/amd64` + `linux/arm64`).

## Configuration

Set these in `.env` (written by `install.sh`) or your Compose environment. Never commit `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `VELVET_PORT` | `8080` | Loopback port for the gateway. |
| `VELVET_PASSKEY_ORIGIN` | _(empty)_ | Exact HTTPS origin for passkeys, e.g. `https://workspace.example.org` (no trailing slash). |
| `VELVET_IDLE_SECONDS` | `900` | Inactivity lock/disconnect window (60–86400). |
| `VELVET_TOR_CONTROL_PASSWORD` | _(generated)_ | Tor control-port password (New Identity / circuit panel). Keep secret; never expose the control port. |
| `VELVET_TOR_CONTROL_PASSWORD_HASH` | _(generated)_ | `HashedControlPassword` value for torrc, derived from the control password. |
| `VELVET_BRIDGES` | _(empty)_ | Bridge lines (`;`-separated) for networks where direct Tor is blocked. obfs4 bundled; snowflake needs `VELVET_SNOWFLAKE_BIN`. |
| `VELVET_BRIDGES` | _(empty)_ | Your own bridge lines (semicolon-separated). We ship no bridges. |
| `VELVET_EXIT_COUNTRY` | _(empty)_ | Pin exit country, e.g. `{de}`. Shrinks your anonymity set — use sparingly. |
| `VELVET_AUTO_WIPE_MINUTES` | `0` (off) | Auto-wipe profile/downloads after this many idle minutes. |
| `VELVET_DEMO_MODE` | `0` | `1` = disposable self-hosted demo workspace. **No hosted public demo exists.** |
| `VELVET_AUDIO_EXPERIMENTAL` | `0` | `1` = experimental audio flag/overlay only — no sound path yet in noVNC; groundwork, not working audio. |
| `VELVET_WEBHOOK_URL` | _(empty)_ | Webhook for login + health alerts. Nothing is sent if unset. |
| `VELVET_TELEGRAM_BOT_TOKEN` / `VELVET_TELEGRAM_CHAT_ID` | _(empty)_ | Optional Telegram delivery for login/health alerts. |
| `VELVET_MEMORY` / `VELVET_CPUS` | `2g` / `2.0` | Per-workspace resource limits. |
| `VELVET_SUBNET_PREFIX` | `172.29.196` | Private subnet prefix per deployment/workspace. |

Search engine, security level, and fingerprint toggle are per-workspace settings in the portal UI; the extension allowlist lives in `extension-allowlist.json` (editable in the admin dashboard).

## How it works

- **Gateway** — nginx authenticates the workspace and WebSocket on a loopback-only port; the WebSocket enforces a same-origin check.
- **Stream** — noVNC streams the browser's virtual display to your device.
- **Isolated Firefox** — runs on a Docker internal network; locked proxy settings send web requests and DNS to Tor via SOCKS5. WebRTC, HTTP/3, DNS-over-HTTPS, and DNS prefetch are disabled.
- **Tor** — a separate client-only Tor container is the only way out; its SOCKS listener is restricted to the Firefox container, and its control port (password-authenticated) powers New Identity and the circuit panel.
- **Temporary profile** — the browser home is tmpfs; **End session** / panic / auto-wipe clear profile, tabs, history, bookmarks, and downloads. Tor state and encrypted favorites persist in separate volumes.

For a domain deployment, put an HTTPS reverse proxy on the same host, preserve the external `Host`, overwrite `X-Forwarded-Proto` with `https`, enable WebSocket upgrades, and keep the gateway bound to loopback. An authentik forward-auth example is in [`Caddyfile.passkeys`](Caddyfile.passkeys).

## Admin & workspaces

One workspace per user: each gets its own Compose project, subnet, profile, Tor state, encrypted favorites volume, and password.

```bash
bash workspace.sh up alice 1     # 127.0.0.1:8101
bash workspace.sh up bob 2       # 127.0.0.1:8102
bash workspace.sh status alice 1
```

The loopback-only admin dashboard (`python3 admin.py`, port 8099 via SSH tunnel) provisions/pauses/resumes/restarts workspaces and adds live stats, templates, expiry/schedules, bulk CSV provisioning, encrypted backup/restore, update checks, and health alerts. Host administrators retain access to the containers — use separate VMs if users need a stronger trust boundary than one Docker host.

**Workspace lock:** with `VELVET_PASSKEY_ORIGIN` set, users enroll passkeys (multiple per workspace in v0.5.0, plus recovery codes and optional TOTP). Locking invalidates the viewer lease and disconnects desktop clients while Firefox keeps running; unlocking requires a fresh WebAuthn assertion with user verification.

**Encrypted favorites:** Push encrypts pinned favorites (AES-GCM, passphrase-derived key); Pull on another device with the same passphrase. Export/restore portable encrypted backups from the start page. Native Firefox bookmarks/history stay outside sync.

## Security & privacy — honest scope

- **Not Tor Browser.** Velvet Onion uses Firefox ESR and lacks the official Tor Browser's fingerprinting uniformity and per-site circuit isolation. Websites can fingerprint the remote Firefox more easily. Use [official Tor Browser](https://www.torproject.org/download/) on a trusted device for sensitive browsing; see the [Tor Project's guidance](https://support.torproject.org/tor-browser/security/using-tor-with-other-browsers/).
- **The operator can see the desktop.** Whoever runs the server can observe the remote session. Self-host it, or only use a workspace run by someone you fully trust. Every viewer of a workspace shares that workspace's desktop.
- **What is enforced:** traffic/DNS forced through Tor, direct egress blocked, tracking protection on, saved logins/form history/autofill/speculative connections off, gateway auth + rate-limited passkey endpoints, loopback binding by default.
- **New surface in v0.5.0:** Tor control port (password-authenticated, internal only — never publish it), file upload/download, guest view-only links and recovery codes (bearer secrets — treat like passwords), TOTP, and alert webhooks. See [SECURITY.md](SECURITY.md).
- **Bridges / exit country** change your anonymity set; **audio is experimental**; **cloud/ARM paths are templates/CI builds**, not maintainer-verified on real hardware.

## First test: Reconnect vs. End session

Use a disposable workspace. **End session** deletes saved downloads in that workspace.

1. Connect and open the [dummy text file](https://raw.githubusercontent.com/itspsr/velvet-onion/main/demo-download.txt) **inside remote Firefox**; save it to the remote `Downloads` folder and confirm it is listed at `file:///home/browser/Downloads/`.
2. Click **Disconnect**, then **Connect** — the same desktop, tabs, and file return.
3. Click **End session**, confirm, reconnect, and check Downloads again — the file is gone.

## FAQ

**Is there a hosted demo?** No. Demo mode (`VELVET_DEMO_MODE=1`) is a disposable workspace you self-host.

**Can I open .onion sites?** Yes, v3 onion services work through the same Tor route, and Onion-Location is surfaced when a site advertises it.

**Tor is blocked on my network?** Supply your own bridge lines via `VELVET_BRIDGES` (obfs4 lines work with the bundled obfs4proxy; snowflake needs a snowflake-client binary via `VELVET_SNOWFLAKE_BIN`).

**Raspberry Pi / ARM64?** CI publishes `linux/amd64` + `linux/arm64` images; performance depends on your board.

**Audio?** Not yet — `VELVET_AUDIO_EXPERIMENTAL=1` only enables the experimental overlay/flag; noVNC has no sound path in this release, so videos are silent.

**Multiple users?** Yes — one isolated workspace per user, managed from the admin dashboard (templates, CSV bulk provisioning, expiry).

**Is it free?** Yes, MIT, core free forever. Sponsorship/paid help never unlocks features.

## Contributing

Issues with reproduction steps and pull requests are welcome — especially ARM64/cloud test reports (those paths are templates today), Hindi translation improvements, and docs fixes. Please do not disclose vulnerabilities publicly; see [SECURITY.md](SECURITY.md). Run the integration checks (`bash integration-test.sh`, `bash smoke-test.sh <username>`) before submitting changes that touch networking or auth.

## Support

- ♥ **GitHub Sponsors:** https://github.com/sponsors/itspsr
- ☕ **Ko-fi:** https://ko-fi.com/bharatboxcloud
- 🍵 **Buy Me a Coffee:** https://buymeacoffee.com/Bharatboxcloud
- 🛠 **Paid setup/support enquiries & free support:** [SUPPORT.md](SUPPORT.md) · https://itspsr.github.io/velvet-onion/support.html

## License

[MIT](LICENSE). Firefox, Tor, noVNC, nginx, uBlock Origin, and other dependencies retain their own licenses. Velvet Onion is not affiliated with the Tor Project or Mozilla.

---

**Keywords:** self-hosted remote browser, Tor browser, Firefox ESR, noVNC, Docker Compose, privacy browser, onion services, .onion, SOCKS5 proxy, self-hosted Tor, remote desktop browser, passkey workspace, open source, Raspberry Pi, ARM64, bridges, obfs4, Snowflake.
