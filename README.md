# Velvet Onion · Self-hosted browser with Tor routing

[Project overview](https://itspsr.github.io/work/velvet-onion.html)

![Velvet Onion v0.3.0 self-hosted browser release](banner.png)

Velvet Onion is an open-source remote browser for Linux servers and cloud VMs. Docker Compose runs Firefox ESR, noVNC streams its desktop to your browser, and a Tor SOCKS5 proxy handles Firefox web traffic and DNS. The workspace offers Safari-inspired controls and supports standard websites and v3 onion services.

[Download the install package](https://github.com/itspsr/velvet-onion/releases/latest) · [Setup and troubleshooting](https://github.com/itspsr/velvet-onion/wiki)

## Browser preview

![Illustrated Velvet Onion workspace showing the Tor indicator and session controls](browser-workspace.png)

<details>
<summary>Play the walkthrough GIF</summary>

![Illustrated walkthrough of checking Tor, opening a favorite, and ending the remote session](browser-demo.gif)

</details>

The preview and GIF illustrate the workflow using sample content.

| Feature | How to use it |
| --- | --- |
| Address and search | Enter a URL, search phrase, or full `.onion` address in Firefox. |
| Navigation and tabs | Use Firefox’s back, forward, reload, and tab controls. |
| Bookmarks and history | Open the corresponding sidebar with the workspace buttons. |
| Reader View and downloads | Use Firefox’s address-bar Reader View on supported pages. Downloads stay in the remote container. |
| Private windows | Open a Firefox private window for local browsing-history isolation. |
| Tor check | Open the Tor Project checker inside the remote Firefox session. |
| Full screen and reconnect | Expand the stream or disconnect and reconnect to the same running desktop. |
| Session reset | **End session** restarts the remote browser and clears its profile and downloads. |
| Live status | Tor route checks run independently of the desktop stream. |
| Mobile and inactivity | Use noVNC touch gestures and **Keyboard** to type. Set the inactivity window per deployment. |
| Workspace lock | Require an enrolled passkey to resume the live desktop after manual or automatic lock. |
| Tor recovery | See the last verified route time during an outage and live recovery status. |
| Admin dashboard | Provision, pause, resume, and restart named workspaces from a loopback-only dashboard. |
| Favorites | Pin sites or onion links in the start page. Recent links cover URLs opened from that page. |
| Encrypted sync and backups | Push, pull, export, or restore portal favorites with a passphrase. |
| Individual workspaces | Deploy a separate browser, Tor process, volume, and network per user. |

## One-file demo: Reconnect vs. End session

Use a disposable workspace. **End session** deletes saved downloads in that workspace.

1. Connect and open the [dummy text file](https://raw.githubusercontent.com/itspsr/velvet-onion/main/demo-download.txt) **inside remote Firefox**. Use Firefox’s **Save Page As** to save it as `demo-download.txt` in the remote `Downloads` folder. Open `file:///home/browser/Downloads/` in another remote tab and confirm the file is listed.
2. Click **Disconnect**, then **Connect**. The same desktop and tabs return. Refresh the remote Downloads listing and confirm `demo-download.txt` is still there.
3. Click **End session** and read the confirmation. It explicitly says files in the remote Downloads folder will be permanently deleted. Confirm, wait for the workspace to restart, then connect and open the Downloads path again. The dummy file is gone. Firefox may report that the folder doesn’t exist until you save another download.

## Quick start

Download and extract the **Velvet Onion install ZIP** from [GitHub Releases](https://github.com/itspsr/velvet-onion/releases/latest), or clone this repository. Open a terminal in the extracted project directory.

Use a Linux host with Docker Engine and Docker Compose **2.33.1 or newer**, plus OpenSSL. On the server, create credentials and start the stack.

```bash
umask 077
printf 'velvet:%s\n' "$(openssl passwd -apr1)" > users.htpasswd
chmod 644 users.htpasswd
docker compose up -d --build
```

Open <http://127.0.0.1:8080> and sign in as `velvet`. For a cloud VM, run this from your own computer first, substituting your SSH account and host.

```bash
ssh -N -L 8080:127.0.0.1:8080 user@your-server
```

Select **Connect**, then **Check Tor**. Initial Tor bootstrap can take a few minutes. View progress with `docker compose logs -f tor`. To verify the main network and authentication boundaries, run `bash smoke-test.sh velvet` on the server. It prompts for your HTTP password.

## One workspace per user

Assign each user a unique username and slot on this host. Each instance gets its own Compose project, private subnet, browser profile, Tor state, encrypted favorites volume, and password. Use the same slot when managing that user later. Choose another private subnet or port if it conflicts with existing infrastructure.

```bash
bash workspace.sh up alice 1     # 127.0.0.1:8101
bash workspace.sh up bob 2       # 127.0.0.1:8102
bash workspace.sh status alice 1
```

Each user connects to their own loopback port through an SSH tunnel or authorized HTTPS hostname. Host administrators retain access to the containers. Use separate VMs if your users require a stronger trust boundary than one Docker host provides.

## Workspace lock over HTTPS

Set `VELVET_PASSKEY_ORIGIN=https://workspace.example.org` in the browser deployment environment and recreate the browser container. Use the exact HTTPS origin with no trailing slash. Configure the reverse proxy first and keep the origin stable because passkeys are bound to their site. Set `VELVET_IDLE_SECONDS` between 60 and 86400 (default 900).

Sign in to the protected gateway and choose **Enroll a passkey** on first use. Enrollment is available to the first authenticated person on that workspace. After enrollment, **Lock workspace** and the server-side inactivity timer invalidate its viewer lease and disconnect desktop clients. Unlocking requires a fresh WebAuthn assertion with user verification. The remote Firefox process and profile continue running while locked. The current release supports one enrolled credential per workspace. In a deployment without a passkey origin, inactivity disconnects the viewer and the gateway's existing authentication applies.

## Admin dashboard

The dashboard runs separately on the Docker host and has the Docker privileges of that host user. Keep it behind an SSH tunnel on port 8099. Give each named workspace a separate password file and slot before provisioning it.

```bash
install -d -m 0700 workspaces
printf 'alice:%s\n' "$(openssl passwd -apr1)" > workspaces/alice.htpasswd
chmod 644 workspaces/alice.htpasswd
read -rs -p 'Admin password (24+ random characters): ' VELVET_ADMIN_PASSWORD
export VELVET_ADMIN_PASSWORD
python3 admin.py
```

Open `http://127.0.0.1:8099` and sign in as `admin`. Register a unique user and slot, set browser CPU, RAM, and temporary profile storage, then select **Provision**. The same table can pause, resume, and restart that workspace. Profile quota covers the browser tmpfs. The encrypted favorites volume and Tor state are separate.

## Optional gateway login with authentik

The [Caddy example](Caddyfile.passkeys) delegates authentication to an authentik outpost. The default SSH tunnel deployment continues to use HTTP Basic authentication. For passkey access:

1. Provision [authentik](https://docs.goauthentik.io/) and an outpost. Create an application and a **Forward auth (single application)** proxy provider for each HTTPS workspace hostname.
2. Bind each application to its assigned user or a dedicated group. Configure the authentik authentication flow to require WebAuthn security keys or passkeys for enrolled users. Test both an allowed user and a user assigned to a different workspace.
3. Run Caddy on the Docker host with `Caddyfile.passkeys`. Set `VELVET_DOMAIN` to the workspace hostname, `AUTHENTIK_OUTPOST` to the outpost address, and `VELVET_BACKEND_PORT` to the user's loopback port. Set `VELVET_BACKEND_BASIC` to base64 of that workspace's `username:password` in Caddy's protected service environment. Keep the workspace port bound to loopback and route only the intended hostname to it.
4. Enroll a passkey in authentik and verify both sign-in and the desktop WebSocket. Public HTTPS terminates at Caddy.

## Encrypted favorites

The start page keeps favorites and recent URLs in the current viewer tab's session storage. **Push** encrypts only pinned favorites with AES-GCM and a key derived from your passphrase. On another device, sign into the same workspace and **Pull** with that passphrase. Sync is explicit and conflicts require pulling first. Native Firefox bookmarks, browsing history and recent URLs stay outside sync. The encrypted copy survives a remote session reset. **Export encrypted backup** downloads a portable encrypted file. **Restore encrypted backup** decrypts it locally and merges its links into the current start page. Use a strong unique passphrase. The server operator controls the client code delivered to your device.

## Containers and deployment checks

The [container workflow](.github/workflows/containers.yml) builds and tests the Compose stack. Version tags publish browser and Tor images to GitHub Container Registry after the integration job passes. Once the packages are published and publicly accessible, use:

```bash
docker compose -f compose.yaml -f compose.images.yaml up -d --no-build --pull always
```

If packages are pending or inaccessible, use the source build in Quick start. The workflow checks gateway authentication, the desktop WebSocket handshake, direct egress with Tor stopped, the Tor status probe, and session resets with synthetic tab, cookie-database, and download artifacts. The probe verifies the SOCKS route from the browser container. The in-browser **Check Tor** opens the Tor Project checker separately.

## How it works

- nginx authenticates the workspace and WebSocket on a loopback-only port. noVNC streams the browser’s virtual display. The WebSocket enforces a same-origin check.
- Firefox runs on a Docker internal network. Its locked proxy settings send supported web requests and DNS to Tor through SOCKS5. WebRTC, HTTP/3, DNS-over-HTTPS, and DNS prefetch are disabled.
- Tor connects to the public network through its own uplink. Its SOCKS listener is bound to the internal network and restricted to the Firefox container.
- Every viewer connected to a particular workspace shares that workspace’s desktop. Provision individual workspaces for different users.
- The browser home directory is temporary. Select **End session** to clear the remote profile, tabs, history, native bookmarks, and downloads. Inactivity preserves the desktop and invalidates its viewing lease when passkeys are enabled. Tor state persists in a separate volume.

For a domain-based deployment, use an HTTPS reverse proxy on the same host, preserve the external `Host`, overwrite `X-Forwarded-Proto` with `https`, and enable WebSocket upgrades. Keep the Compose gateway bound to loopback. Avoid anonymous public access.

## Privacy and scope

Firefox enables enhanced tracking protection, including known fingerprinting, cryptomining, and email trackers. Saved logins, form history, payment and address autofill, and speculative network connections are disabled. The gateway rate-limits passkey requests across each workspace and keeps the unlock cookie out of the desktop-stream backend. Passkey lease checks still receive the cookie. For access beyond an SSH tunnel, use an HTTPS reverse proxy with a dedicated workspace hostname.

Velvet Onion uses Firefox ESR and lacks the official Tor Browser’s fingerprinting defenses and site-specific circuit isolation. The server operator can observe the remote desktop and session. Use [official Tor Browser](https://www.torproject.org/download/) on a trusted device for sensitive browsing. See the [Tor Project’s guidance on other browsers](https://support.torproject.org/tor-browser/security/using-tor-with-other-browsers/).

Apple account sync, cross-device handoff, client file transfer, and audio streaming are outside the current feature set.

## First test

Download a disposable file, reconnect and check that it remains. End the session and open a new one to check that the file is gone.

[Quick start](#quick-start) · [Explore more projects by Pratik Kumar](https://itspsr.github.io/projects.html#start-here)

## Contributing and license

Open an issue with reproduction steps or submit a pull request. The project is licensed under [MIT](LICENSE). Firefox, Tor, noVNC, nginx, and other dependencies retain their own licenses.
