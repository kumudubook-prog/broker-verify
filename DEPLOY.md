# Sharing the app with employees over the internet

## Recommended: Docker Compose (auto-restart)

This is the safest option — both the app and the Cloudflare Tunnel restart
automatically if they crash or the PC reboots. On Linux Mint / Ubuntu the working
install is:

On this PC the following was installed and verified:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose
sudo usermod -aG docker $USER
sudo systemctl enable --now docker
# Compose v2 plugin (v1 cannot work with Docker 29):
mkdir -p ~/.docker/cli-plugins
curl -fSL https://github.com/docker/compose/releases/download/v5.8.1/docker-compose-linux-x86_64 \
  -o ~/.docker/cli-plugins/docker-compose
chmod +x ~/.docker/cli-plugins/docker-compose
```

Log out and back in (or reboot) so the `docker` group applies. Until then use
`sg docker -c 'docker compose ...'`. Use `docker compose` (v2), not the old
`docker-compose` v1 binary.

`.env` already contains the generated shared login. To finish internet access,
replace `TUNNEL_TOKEN` in `.env` with your Cloudflare Docker tunnel token, then:

```bash
cd /home/orion/Documents/broker-verify
docker compose up -d
docker compose ps          # both containers should be "Up"
docker compose logs -f app # check startup
```

To create the tunnel token: in the Cloudflare dashboard go to
**Zero Trust → Networks → Tunnels → Create a tunnel → Docker environment**, copy the
token into `.env`, and add a **Public Hostname** route pointing to `http://app:8000`.

Useful commands:

```bash
docker compose down          # stop everything
docker compose restart       # restart after code/config changes
docker compose up -d --build # rebuild after code changes
docker compose logs -f       # live logs
```

Uploaded files and the OCR cache live in named volumes (`bv-uploads`, `bv-cache`), so
they survive container restarts. Cases are still session-only and held in memory.
Stop the old `bv web` process first — it still occupies port 8000.

## Why not EveryApp?

[EveryApp](https://github.com/every-app/every-app) deploys apps into **your own
Cloudflare Workers account**. It is designed for JS/TS apps and runs in the cloud, not
on this PC. This app is Python + FastAPI + Docling OCR with native libraries, uploaded
files and a writable filesystem, so Workers/EveryApp is not a suitable runtime.

The approach below keeps the app **on this PC** and uses **Cloudflare Tunnel** to give
employees an HTTPS URL. Cloudflare handles the public-facing TLS; nothing has to
accept inbound connections on your machine. Access is protected by the app's shared
username/password (HTTP Basic auth) over that HTTPS connection.

## What was changed in the app for multi-user use

- Each browser session gets its own case via the `bv_case` cookie. Employees no longer
  overwrite each other's agency record, documents or findings.
- Cases are kept in memory, expire after 24 hours, and a cap of 200 cases is enforced.
- "Start new case" in the sidebar clears only the current session.
- Set `BV_USERNAME` and `BV_PASSWORD` to enable HTTP Basic auth. Without both variables
  there is **no login** — never expose the app publicly without them.

## Step 1 — run the app on this PC

Use a direct `uvicorn` command rather than `bv web` (which tries to open a browser):

```bash
cd /home/orion/Documents/broker-verify
export BV_USERNAME=staff
export BV_PASSWORD='choose-a-long-random-password'
uv run uvicorn bv.web.server:app --host 127.0.0.1 --port 8000
```

Check locally: `curl -u staff:yourpassword http://127.0.0.1:8000/api/state`

To keep it running after you log out, use a systemd service (example):

```ini
# /etc/systemd/system/broker-verify.service
[Unit]
Description=Broker verification web UI
After=network.target

[Service]
Type=simple
User=orion
WorkingDirectory=/home/orion/Documents/broker-verify
Environment=BV_USERNAME=staff
Environment=BV_PASSWORD=replace-with-a-strong-password
ExecStart=/home/orion/Documents/broker-verify/.venv/bin/uvicorn bv.web.server:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now broker-verify
```

## Step 2 — create the Cloudflare Tunnel

You need a domain in Cloudflare (a free account is enough; a paid Workers plan is **not**
needed for tunnels).

```bash
# Install cloudflared (Debian/Ubuntu x86_64)
curl -L --output /tmp/cloudflared.deb \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i /tmp/cloudflared.deb

cloudflared tunnel login          # opens a browser: choose your domain
cloudflared tunnel create broker-verify
```

Create `~/.cloudflared/config.yml` using the tunnel UUID printed by the last command:

```yaml
tunnel: <TUNNEL-UUID>
credentials-file: /home/orion/.cloudflared/<TUNNEL-UUID>.json

ingress:
  - hostname: verify.yourdomain.com
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Route DNS to the tunnel and start it:

```bash
cloudflared tunnel route dns broker-verify verify.yourdomain.com
cloudflared tunnel run broker-verify
```

For a permanent tunnel service:

```bash
sudo cloudflared service install   # uses ~/.cloudflared/config.yml
sudo systemctl enable --now cloudflared
```

Employees now open **https://verify.yourdomain.com** and sign in with the shared
username/password. No firewall ports need to be opened — `cloudflared` connects
outbound to Cloudflare.

### No domain? Permanent public URL (Tailscale Funnel)

Tailscale Funnel gives a stable `https://<machine>.<tailnet>.ts.net` URL without
buying a domain. **Configured on this PC — live URL:**
`https://orion-system-product-name.tail104848.ts.net/` (shared password applies).
It forwards to the app published on `127.0.0.1:8443`. Steps used:

1. Authenticate once: `sudo tailscale up` — open the URL it prints and sign in with
   your Tailscale account (Google/Microsoft/GitHub).
2. Enable the funnel: `sudo tailscale funnel --bg 8443`
   (the first run opens a page to approve enabling Funnel; Tailscale then creates the
   HTTPS certificate and policy automatically).
3. Find the URL: `tailscale funnel status` (or `tailscale status`).
4. The app is published on `127.0.0.1:8443` by `docker-compose.yml`, which is the port
   Funnel forwards. Employees open the `.ts.net` URL and use the shared app password.

Funnel only forwards ports 443/8443/10000, hence 8443. To stop sharing:
`sudo tailscale funnel --off 8443`.

### No domain? Temporary public URL (Quick Tunnel)

If you do not own a domain, start the `quick` profile:

```bash
docker compose --profile quick up -d
docker compose logs quick | grep trycloudflare.com
```

It prints a random `https://<name>.trycloudflare.com` URL that works immediately
with the same shared password. This URL **changes when the quick container restarts**,
so it is only suitable for a trial. For a permanent URL you need either:
- a domain added to Cloudflare plus a **Published application** route on the tunnel, or
- Tailscale Funnel (free, no domain needed, but requires a Tailscale login).

## Security notes

- The documents contain passports, Emirates IDs and bank data. Use a strong shared
  password and restrict the hostname further with Cloudflare Access or WARP if possible.
- Basic auth is only safe over HTTPS — the tunnel provides that. Do not expose port
  8000 directly to the internet.
- Cases and parsed documents are in memory / `/tmp` and disappear when the app or PC
  restarts. Uploaded files are not stored permanently; reports must be downloaded by
  the employee before they close the session.
- If you need cases and reports retained for audit, ask for SQLite persistence to be
  added.
- Keep `config/settings.yaml` out of any public repository; it can contain an LLM API
  key even though the app does not need one for the normal workflow.

## Troubleshooting

- **401 immediately**: `BV_USERNAME` / `BV_PASSWORD` were not exported to the process
  running uvicorn, or the browser cached old credentials.
- **502 from Cloudflare**: the local app is not running on `127.0.0.1:8000`, or the
  tunnel's `service:` URL is wrong.
- **PDF font errors**: install `fonts-dejavu-core` (the app uses DejaVu fonts).
- After updating the code, restart the uvicorn service so it loads the changes.
