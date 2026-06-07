# Cloudflare setup (Tunnel + Access + TURN)

These steps need **your Cloudflare account and a browser**, so you run them yourself.
You need a domain on a Cloudflare zone (any plan, including Free). Replace
`katebot.example.com` with your real hostname throughout.

## 1. Install cloudflared on the Pi
```bash
# Raspberry Pi OS (arm64)
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64 \
  -o /tmp/cloudflared && sudo install /tmp/cloudflared /usr/local/bin/cloudflared
cloudflared --version
```

## 2. Create the tunnel
```bash
cloudflared tunnel login                      # opens a browser; pick your zone
cloudflared tunnel create katebot             # prints a TUNNEL_ID + writes a creds json
cloudflared tunnel route dns katebot katebot.example.com
```
Then copy the example config and fill in the ID:
```bash
cp deploy/cloudflared-config.example.yml ~/.cloudflared/config.yml
# edit ~/.cloudflared/config.yml: set tunnel: <TUNNEL_ID>, credentials-file, hostname
```
Run it as a service so it survives reboots:
```bash
sudo cloudflared --config /home/gabe/.cloudflared/config.yml service install
sudo systemctl enable --now cloudflared
```
Quick test (before Access): `https://katebot.example.com/drive` should load the page.

> WebSockets work through the tunnel automatically — no extra config for `/ws/signal`
> or `/ws/drive`.

## 3. Lock it down with Cloudflare Access
In the Cloudflare dashboard → **Zero Trust → Access → Applications → Add a self-hosted app**:
- **Application domain:** `katebot.example.com`
- **Session duration:** long (e.g. 1 month) so Kate rarely re-logs in.
- **Policy:** Action *Allow*, Include → **Emails** → add exactly **your email and Kate's**.
- Login method: One-time PIN (email) or Google — both are fine.

Use **browser SSO only** (the steps above). Do **not** use Access *service tokens* — they
break WebSocket handshakes. The phone authenticates the same way (log in once in its
browser; the cookie persists).

## 4. TURN credentials (so it works on cellular / strict NAT)
WebRTC media is peer-to-peer; on mobile networks a direct path often fails, so you need a
TURN relay. Use Cloudflare's:
1. Dashboard → **Realtime → TURN** → create a **TURN key**. Note the **Key ID** and
   generate an **API token** for it.
2. On the Pi:
   ```bash
   cp deploy/katebot.env.example deploy/katebot.env
   chmod 600 deploy/katebot.env
   # edit: TURN_KEY_ID=...  TURN_KEY_API_TOKEN=...
   sudo systemctl restart katebot
   ```
3. Verify the Pi mints creds (token stays server-side):
   ```bash
   curl -s http://127.0.0.1:8080/api/ice | head -c 400
   # should include "turn:turn.cloudflare.com:3478" and "turns:...:5349" entries
   ```
Pricing: STUN is free; TURN relay is free under 1,000 GB/month, then $0.05/GB. Most calls
go direct (STUN) and cost nothing; TURN is only the fallback.

## Done
- `https://katebot.example.com/drive` → Kate's driving page (after Access login)
- `https://katebot.example.com/head` → the phone's robot-head page

Next: `PHONE_SETUP.md` for the phone, `RUNBOOK.md` for day-to-day use.
