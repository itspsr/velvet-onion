# Velvet Onion — Features (v0.5.0)

All 50 features in the v0.5.0 release, where each one lives, and its honest status.

**Status key:** **Included** = shipped in v0.5.0 · **Experimental** = opt-in, expect rough edges · **Config / template** = configuration or templates you apply on your own infrastructure (not verified on real cloud/ARM hardware by the maintainer).

There is **no hosted public demo** — demo mode (feature 50) is a mode you self-host. Audio (26) is experimental and off by default. Bridges (5), cloud templates (44) and ARM64 (45) are config/templates.

| # | Feature | What it does | Implementation location | Status |
| --- | --- | --- | --- | --- |
| 1 | **New Identity** | Requests new Tor circuits only; cookies, site data and sessions are not cleared. | Workspace UI + Tor control (`control.py`) | Included |
| 2 | **Circuit panel** | See the current Tor circuit (guard / middle / exit, countries) for the session. | Workspace UI + Tor control (`control.py`) | Included |
| 3 | **uBlock Origin** | uBlock Origin preinstalled in the remote Firefox profile. | Firefox profile / policies (`policies.json`) | Included |
| 4 | **Security levels** | Standard / Safer / Safest presets that tighten JavaScript and feature exposure. | Workspace UI + Firefox preferences | Included |
| 5 | **Bridges (obfs4 / Snowflake)** | Use obfs4 or Snowflake bridges where direct Tor access is blocked. Bring your own bridge lines. | `VELVET_BRIDGES` env → torrc | Config / template |
| 6 | **Exit country** | Optionally pin the Tor exit relay country (e.g. `{de}`). Fewer relays = less anonymity; use sparingly. | `VELVET_EXIT_COUNTRY` env → torrc `ExitNodes` | Config / template |
| 7 | **Onion-Location** | Detect and surface a site's `.onion` version when it advertises Onion-Location. | Workspace UI / Firefox | Included |
| 8 | **Leak test** | Shows measured values (Tor exit IP/country and a direct-egress block test) separately from fixed configuration (DNS locked to Tor SOCKS, WebRTC disabled by policy). IPv6 and fingerprinting are not measured. | Workspace UI + status probe | Included |
| 9 | **Fingerprint toggle** | Reduce common fingerprinting signals (canvas, fonts, timezone/language hints). Not Tor Browser-grade uniformity — see limits. | Firefox preferences / workspace UI | Included |
| 10 | **Search engine choice** | Pick the default search engine (e.g. DuckDuckGo, Brave, Startpage, Mojeek) per workspace. | Workspace settings (portal UI) | Included |
| 11 | **Clipboard sync** | Copy/paste text between your device and the remote desktop (explicit, user-initiated). | noVNC clipboard + workspace UI | Included |
| 12 | **Resolution / scaling** | Choose remote desktop resolution and fit-to-window scaling. | Workspace UI / noVNC settings | Included |
| 13 | **Quality / bandwidth saver** | Lower stream quality/compression settings for slow or metered connections. | Workspace UI / noVNC settings | Included |
| 14 | **PWA** | Install the workspace as a Progressive Web App on phone/desktop. | Web app manifest + service worker | Included |
| 15 | **Dark / light theme** | Dark and light themes for the workspace shell. | Workspace UI (`app.css`) | Included |
| 16 | **Hindi / English UI** | Workspace interface in English or Hindi (हिन्दी). | Workspace UI i18n | Included |
| 17 | **Mobile toolbar** | Touch-friendly toolbar with keyboard, navigation and session actions on small screens. | Workspace UI (`app.js`) | Included |
| 18 | **Encrypted session restore** | Restore tabs/session from an encrypted snapshot protected by your passphrase. | Workspace UI + encrypted storage | Included |
| 19 | **Bookmark import / export** | Import/export bookmarks as standard HTML/JSON files. | Workspace UI / favorites | Included |
| 20 | **Favorites folders & tags** | Organise pinned favorites into folders with tags and search. | Favorites (`favorites.js`) | Included |
| 21 | **File download** | Download files from the remote browser to your own device. | Workspace file transfer | Included |
| 22 | **File upload** | Upload a file from your device into the remote workspace. | Workspace file transfer | Included |
| 23 | **Download manager** | List, pause/cancel where supported, and clean up remote downloads. | Workspace UI | Included |
| 24 | **Screenshot** | Capture the remote page/desktop as a PNG saved to your device. | Workspace UI | Included |
| 25 | **Save as PDF** | Save the current page as a PDF via Firefox print-to-PDF. | Firefox / workspace UI | Included |
| 26 | **Audio (experimental)** | Experimental audio overlay/flag only — no working sound path yet (noVNC limitation); groundwork for a future release. | `VELVET_AUDIO_EXPERIMENTAL=1` (opt-in) | Experimental |
| 27 | **Print to PDF** | Print flow that produces a PDF you download locally (no printer needed on the server). | Firefox / workspace UI | Included |
| 28 | **Panic button** | Instantly lock + wipe the session and disconnect all viewers. | Workspace UI + session control | Included |
| 29 | **Auto-wipe** | Automatically wipe profile/downloads after a configurable idle period. | `VELVET_AUTO_WIPE_MINUTES` env | Included |
| 30 | **Multiple passkeys** | Enroll more than one passkey per workspace (phone + laptop + security key). | Passkey service (`passkeys.py`) | Included |
| 31 | **Recovery codes** | One-time recovery codes if all passkeys are lost. Store them offline. | Passkey service / workspace UI | Included |
| 32 | **TOTP 2FA** | Optional time-based one-time codes (authenticator app) as a second factor. | Auth settings / workspace UI | Included |
| 33 | **Login alerts** | Get notified (webhook) on new sign-ins to a workspace. | `VELVET_WEBHOOK_URL` (and/or Telegram bot env) | Included |
| 34 | **Guest view-only link** | Time-limited, view-only guest link — guests can watch, not control. Treat the link like a password. | Workspace UI / gateway | Included |
| 35 | **Activity log** | Per-workspace log of sign-ins, locks, wipes and admin actions. | Admin / workspace UI | Included |
| 36 | **Admin live stats** | Live CPU/RAM/session stats per workspace in the admin dashboard. | Admin dashboard (`admin.py`) | Included |
| 37 | **Workspace templates** | Create workspaces from templates (limits, search engine, security level, expiry). | Admin dashboard | Included |
| 38 | **Expiry / schedule** | Workspaces that expire or only run on a schedule (e.g. class hours). | Admin dashboard | Included |
| 39 | **Bulk CSV provisioning** | Provision many workspaces at once from a CSV file. | Admin dashboard | Included |
| 40 | **Encrypted backup / restore** | Export/import an encrypted backup of workspace config + favorites. | Admin / workspace UI | Included |
| 41 | **Update checker** | Notify when a newer Velvet Onion release is available. Never auto-updates silently. | Admin dashboard / status API | Included |
| 42 | **Health alerts** | Webhook alerts when Tor, the browser, or a workspace becomes unhealthy. | `VELVET_WEBHOOK_URL` env | Included |
| 43 | **install.sh installer** | Interactive installer: checks Docker, prompts for credentials, generates secrets, writes `.env`. | `install.sh` | Included |
| 44 | **Cloud templates** | Cloud-init / user-data templates for Hetzner, DigitalOcean and Oracle Cloud (ARM). Untested on real infra by us — review before use. | `cloud/` | Config / template |
| 45 | **ARM64 / Raspberry Pi** | Multi-arch images (`linux/amd64` + `linux/arm64`) for Pi and ARM cloud VMs. | CI buildx matrix (`.github/workflows/containers.yml`) | Config / template |
| 46 | **Project website** | Documentation website with install guide, features, FAQ and support page. | `docs/` → GitHub Pages | Included |
| 47 | **Sponsor support** | GitHub Sponsors, Ko-fi and Buy Me a Coffee links; Sponsor button via FUNDING.yml. | `.github/FUNDING.yml`, `SUPPORT.md` | Included |
| 48 | **Paid setup / support page** | Optional paid help enquiry page. Core stays free and open source forever; no checkout, no invented prices. | `docs/support.html` | Included |
| 49 | **Extension allowlist** | Admin-controlled allowlist for Firefox extensions beyond the bundled set. | `extension-allowlist.json` + admin dashboard / policies | Included |
| 50 | **Demo mode** | Self-hosted demo mode with a disposable workspace you run yourself. There is NO hosted public demo. | `VELVET_DEMO_MODE=1` env | Included |

## Grouped view

### Tor & privacy

- **1. New Identity** — Requests new Tor circuits only; cookies, site data and sessions are not cleared. _(Included)_
- **2. Circuit panel** — See the current Tor circuit (guard / middle / exit, countries) for the session. _(Included)_
- **3. uBlock Origin** — uBlock Origin preinstalled in the remote Firefox profile. _(Included)_
- **4. Security levels** — Standard / Safer / Safest presets that tighten JavaScript and feature exposure. _(Included)_
- **5. Bridges (obfs4 / Snowflake)** — Use obfs4 or Snowflake bridges where direct Tor access is blocked. Bring your own bridge lines. _(Config / template)_
- **6. Exit country** — Optionally pin the Tor exit relay country (e.g. `{de}`). Fewer relays = less anonymity; use sparingly. _(Config / template)_
- **7. Onion-Location** — Detect and surface a site's `.onion` version when it advertises Onion-Location. _(Included)_
- **8. Leak test** — Shows measured values (Tor exit IP/country and a direct-egress block test) separately from fixed configuration (DNS locked to Tor SOCKS, WebRTC disabled by policy). IPv6 and fingerprinting are not measured. _(Included)_
- **9. Fingerprint toggle** — Reduce common fingerprinting signals (canvas, fonts, timezone/language hints). Not Tor Browser-grade uniformity — see limits. _(Included)_
- **10. Search engine choice** — Pick the default search engine (e.g. DuckDuckGo, Brave, Startpage, Mojeek) per workspace. _(Included)_
### Viewing & experience

- **11. Clipboard sync** — Copy/paste text between your device and the remote desktop (explicit, user-initiated). _(Included)_
- **12. Resolution / scaling** — Choose remote desktop resolution and fit-to-window scaling. _(Included)_
- **13. Quality / bandwidth saver** — Lower stream quality/compression settings for slow or metered connections. _(Included)_
- **14. PWA** — Install the workspace as a Progressive Web App on phone/desktop. _(Included)_
- **15. Dark / light theme** — Dark and light themes for the workspace shell. _(Included)_
- **16. Hindi / English UI** — Workspace interface in English or Hindi (हिन्दी). _(Included)_
- **17. Mobile toolbar** — Touch-friendly toolbar with keyboard, navigation and session actions on small screens. _(Included)_
### Session, bookmarks & files

- **18. Encrypted session restore** — Restore tabs/session from an encrypted snapshot protected by your passphrase. _(Included)_
- **19. Bookmark import / export** — Import/export bookmarks as standard HTML/JSON files. _(Included)_
- **20. Favorites folders & tags** — Organise pinned favorites into folders with tags and search. _(Included)_
- **21. File download** — Download files from the remote browser to your own device. _(Included)_
- **22. File upload** — Upload a file from your device into the remote workspace. _(Included)_
- **23. Download manager** — List, pause/cancel where supported, and clean up remote downloads. _(Included)_
- **24. Screenshot** — Capture the remote page/desktop as a PNG saved to your device. _(Included)_
- **25. Save as PDF** — Save the current page as a PDF via Firefox print-to-PDF. _(Included)_
- **26. Audio (experimental)** — Experimental audio overlay/flag only — no working sound path yet (noVNC limitation); groundwork for a future release. _(Experimental)_
- **27. Print to PDF** — Print flow that produces a PDF you download locally (no printer needed on the server). _(Included)_
### Safety & access

- **28. Panic button** — Instantly lock + wipe the session and disconnect all viewers. _(Included)_
- **29. Auto-wipe** — Automatically wipe profile/downloads after a configurable idle period. _(Included)_
- **30. Multiple passkeys** — Enroll more than one passkey per workspace (phone + laptop + security key). _(Included)_
- **31. Recovery codes** — One-time recovery codes if all passkeys are lost. Store them offline. _(Included)_
- **32. TOTP 2FA** — Optional time-based one-time codes (authenticator app) as a second factor. _(Included)_
- **33. Login alerts** — Get notified (webhook) on new sign-ins to a workspace. _(Included)_
- **34. Guest view-only link** — Time-limited, view-only guest link — guests can watch, not control. Treat the link like a password. _(Included)_
- **35. Activity log** — Per-workspace log of sign-ins, locks, wipes and admin actions. _(Included)_
### Admin & operations

- **36. Admin live stats** — Live CPU/RAM/session stats per workspace in the admin dashboard. _(Included)_
- **37. Workspace templates** — Create workspaces from templates (limits, search engine, security level, expiry). _(Included)_
- **38. Expiry / schedule** — Workspaces that expire or only run on a schedule (e.g. class hours). _(Included)_
- **39. Bulk CSV provisioning** — Provision many workspaces at once from a CSV file. _(Included)_
- **40. Encrypted backup / restore** — Export/import an encrypted backup of workspace config + favorites. _(Included)_
- **41. Update checker** — Notify when a newer Velvet Onion release is available. Never auto-updates silently. _(Included)_
- **42. Health alerts** — Webhook alerts when Tor, the browser, or a workspace becomes unhealthy. _(Included)_
### Deploy & support

- **43. install.sh installer** — Interactive installer: checks Docker, prompts for credentials, generates secrets, writes `.env`. _(Included)_
- **44. Cloud templates** — Cloud-init / user-data templates for Hetzner, DigitalOcean and Oracle Cloud (ARM). Untested on real infra by us — review before use. _(Config / template)_
- **45. ARM64 / Raspberry Pi** — Multi-arch images (`linux/amd64` + `linux/arm64`) for Pi and ARM cloud VMs. _(Config / template)_
- **46. Project website** — Documentation website with install guide, features, FAQ and support page. _(Included)_
- **47. Sponsor support** — GitHub Sponsors, Ko-fi and Buy Me a Coffee links; Sponsor button via FUNDING.yml. _(Included)_
- **48. Paid setup / support page** — Optional paid help enquiry page. Core stays free and open source forever; no checkout, no invented prices. _(Included)_
- **49. Extension allowlist** — Admin-controlled allowlist for Firefox extensions beyond the bundled set. _(Included)_
- **50. Demo mode** — Self-hosted demo mode with a disposable workspace you run yourself. There is NO hosted public demo. _(Included)_

## Honest limits

- Velvet Onion is **not** a replacement for the official [Tor Browser](https://www.torproject.org/download/): it lacks Tor Browser's fingerprinting uniformity and per-site circuit isolation.
- Whoever operates the server can see the remote desktop. Only use a workspace you operate yourself, or one run by someone you fully trust.
- Pinning an exit country or using bridges changes your anonymity set; read the README security section before enabling them.
- Guest view-only links and recovery codes are bearer secrets — anyone holding them can use them until they expire or are revoked.

[← Back to README](README.md) · [Website](https://itspsr.github.io/velvet-onion/) · [Support](SUPPORT.md)
