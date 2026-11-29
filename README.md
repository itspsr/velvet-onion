# Velvet Onion · Self-hosted browser with Tor routing

[Project overview](https://itspsr.github.io/work/velvet-onion.html)

![Velvet Onion, a self-hosted browser workspace](banner.png)

Velvet Onion is an open-source remote browser for Linux servers and cloud VMs. Docker Compose runs Firefox ESR, noVNC streams its desktop to your browser, and a Tor SOCKS5 proxy handles Firefox web traffic and DNS. The workspace offers Safari-inspired controls and supports standard websites and v3 onion services.

[Download the install package](https://github.com/itspsr/velvet-onion/releases/latest) · [Setup and troubleshooting](https://github.com/itspsr/velvet-onion/wiki)

## Browser preview

![Illustrated Velvet Onion workspace showing the remote Firefox tab and address bar](browser-workspace.png)

<details>
<summary>Play the walkthrough GIF</summary>

![Illustrated walkthrough of connecting, opening a website, and launching the Tor connection checker](browser-demo.gif)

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
| Session reset | Recreate the browser container to clear its temporary profile and downloads. |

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

## How it works

- nginx authenticates the workspace and WebSocket on a loopback-only port. noVNC streams the browser’s virtual display. The WebSocket enforces a same-origin check.
- Firefox runs on a Docker internal network. Its locked proxy settings send supported web requests and DNS to Tor through SOCKS5. WebRTC, HTTP/3, DNS-over-HTTPS, and DNS prefetch are disabled.
- Tor connects to the public network through its own uplink. Its SOCKS listener is bound to the internal network and restricted to the Firefox container.
- Each deployment has one desktop. Every signed-in client can see and control the same session. Deploy a separate instance on separate infrastructure for each mutually untrusted user.
- The browser home directory is temporary. Run `docker compose up -d --force-recreate browser` to clear the profile, tabs, history, bookmarks, and downloads. Tor state persists in a separate volume.

For a domain-based deployment, use an HTTPS reverse proxy on the same host, preserve the external `Host`, overwrite `X-Forwarded-Proto` with `https`, and enable WebSocket upgrades. Keep the Compose gateway bound to loopback. Avoid anonymous public access.

## Privacy and scope

Velvet Onion uses Firefox ESR and lacks the official Tor Browser’s fingerprinting defenses and site-specific circuit isolation. The server operator can observe the remote desktop and session. Use [official Tor Browser](https://www.torproject.org/download/) on a trusted device for sensitive browsing. See the [Tor Project’s guidance on other browsers](https://support.torproject.org/tor-browser/security/using-tor-with-other-browsers/).

This release covers a single-user workspace. Apple account sync, cross-device handoff, client file transfer, audio streaming, and separate user sessions are outside the current feature set.

## Contributing and license

Open an issue with reproduction steps or submit a pull request. The project is licensed under [MIT](LICENSE). Firefox, Tor, noVNC, nginx, and other dependencies retain their own licenses.
