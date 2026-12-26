# Cloud deployment templates

> **Honest status: untested templates.** These cloud-init / user-data files were written from each provider's documented format but have **not been verified on real Hetzner, DigitalOcean, or Oracle infrastructure by the maintainer**. Review every line, test on a throwaway VM first, and report what breaks — reports are how these graduate from "template" to "supported".

All templates do the same thing:

1. Install Docker Engine + Compose plugin and OpenSSL.
2. Clone `https://github.com/itspsr/velvet-onion.git` to `/opt/velvet-onion`.
3. Run `install.sh` **non-interactively** via environment variables.
4. Bind the gateway to **loopback only** — you reach it through an SSH tunnel or your own HTTPS reverse proxy. Nothing here opens the workspace to the public internet.

## Before you use any template

- **Replace the placeholder password** (`CHANGE_ME_...`) with a strong unique password *before* launching, or better: launch, SSH in, and run `bash install.sh` interactively so no password ever sits in cloud user-data (user-data is visible in provider consoles/APIs).
- Size: 2 vCPU / 4 GB RAM is a comfortable start for one workspace; 1 vCPU / 2 GB works for light use. ARM instances (Oracle Ampere, Hetzner CAX) use the `linux/arm64` images.
- Keep SSH key-only, firewall everything except SSH (and 443 only if you add your own HTTPS proxy), and enable automatic security updates on the host.
- The server operator (you, and your cloud provider's hypervisor) can see the remote desktop. Velvet Onion is not a Tor Browser replacement.

## Templates

| File | Provider | Format | Notes |
| --- | --- | --- | --- |
| [`hetzner-cloud-init.yaml`](hetzner-cloud-init.yaml) | Hetzner Cloud | cloud-init user-data | Paste into "Cloud config" when creating the server. Works on x86 (CX/CPX) and ARM (CAX) images (Ubuntu/Debian). |
| [`digitalocean-user-data.yaml`](digitalocean-user-data.yaml) | DigitalOcean | cloud-init user-data | Paste into "User data" when creating the Droplet (Ubuntu). |
| [`oracle-arm-cloud-init.yaml`](oracle-arm-cloud-init.yaml) | Oracle Cloud (Ampere A1, ARM64) | cloud-init user-data | See [`oracle-arm-notes.md`](oracle-arm-notes.md) — Oracle images need extra firewall steps (iptables + security lists) and capacity can be scarce. |

## After first boot

```bash
ssh <user>@<server>
cd /opt/velvet-onion
docker compose ps
docker compose logs -f tor        # Tor bootstrap progress
bash smoke-test.sh <username>     # verify auth + isolation boundaries
```

From your laptop:

```bash
ssh -N -L 8080:127.0.0.1:8080 <user>@<server>
# open http://127.0.0.1:8080
```

## Non-interactive install variables

`install.sh` accepts: `VELVET_INSTALL_USER`, `VELVET_INSTALL_PASSWORD` (min 12 chars), `VELVET_PORT`, `VELVET_PASSKEY_ORIGIN`, `VELVET_INSTALL_START=1`, `VELVET_INSTALL_FORCE=1`. Edit the values in the template's `runcmd` section.
