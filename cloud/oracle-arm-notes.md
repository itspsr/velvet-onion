# Oracle Cloud ARM (Ampere A1) notes

> **Untested template.** Written from Oracle's documented behaviour; not verified on a real Oracle tenancy by the maintainer. Test on a throwaway instance and report findings.

## Why Oracle ARM

Ampere A1 instances are ARM64 (`linux/arm64` images from the Velvet Onion CI buildx matrix) and are part of Oracle's Always Free tier at the time of writing — check current Oracle terms yourself; free-tier shapes, capacity, and policies change.

## Caveats specific to Oracle

1. **Capacity:** A1 free capacity is frequently unavailable in popular regions ("Out of host capacity"). Try another availability domain/region, or a smaller shape.
2. **Two firewalls:** Oracle Ubuntu images ship restrictive host `iptables` rules *and* your VCN security list / NSG controls ingress. Velvet Onion binds to loopback and is reached via SSH tunnel, so you should only need SSH (22) open — do **not** open 8080 publicly to "make it work"; fix the tunnel instead.
3. **Default user** is `ubuntu` on Ubuntu images; SSH is key-only.
4. **Idle reclamation:** Always Free instances may be reclaimed if idle under Oracle's policy. A Tor client with occasional use may or may not count as active — read the current policy and don't rely on it for anything critical.
5. **Docker on ARM:** `get.docker.com` supports arm64 Ubuntu; the browser/Tor images must be the arm64 variants (multi-arch tags handle this automatically once published for a release; otherwise Compose builds from source on the instance, which works but is slower).

## Steps

1. Create an Ampere A1 instance (Ubuntu 24.04 ARM image), add your SSH key.
2. Paste [`oracle-arm-cloud-init.yaml`](oracle-arm-cloud-init.yaml) as user-data **after replacing the placeholder password** — or omit the password and run `bash install.sh` interactively over SSH (preferred).
3. Wait for cloud-init (`cloud-init status --wait` over SSH), then:
   ```bash
   cd /opt/velvet-onion
   docker compose ps
   bash smoke-test.sh velvet
   ```
4. Tunnel from your laptop: `ssh -N -L 8080:127.0.0.1:8080 ubuntu@<instance>` and open <http://127.0.0.1:8080>.

## Raspberry Pi note

The same arm64 images target Raspberry Pi OS (64-bit) on Pi 4/5. Expect slower Tor bootstrap and page rendering than x86; 4 GB+ RAM recommended. This is CI/config support, not maintainer-verified on every board — test reports welcome.
