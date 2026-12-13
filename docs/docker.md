# swapback in Docker

For homelab and self-hosted setups. The image contains no config and no
known values — both are mounted at runtime, so the same image is safe to
pull from GHCR.

```bash
mkdir -p config data
cp swapback.example.yaml config/swapback.yaml
cp known.example.yaml config/known.yaml
chmod 600 config/*.yaml
```

Edit `config/swapback.yaml`:

- `upstream:` — your provider or router base URL.
- `listen: 0.0.0.0:8787` and `allow_remote: true` — required inside a
  container so the published port can reach the proxy. The compose file
  publishes that port on host loopback only (`127.0.0.1:8787`), so the
  proxy is not reachable from your LAN.

Edit `config/known.yaml` and list the names, emails, phones and IDs that
must never reach the provider. Then:

```bash
docker compose up -d
curl -s http://127.0.0.1:8787/scrubber/health
```

Point your agent at `http://127.0.0.1:8787/v1` exactly as with a pipx
install. The placeholder vault and request log live in `./data`
(counts and types only in the log; the vault maps placeholders to values,
so treat `./data` like a secret and back it up accordingly).

Build locally instead of pulling:

```bash
docker build -t swapback .
docker run --rm --entrypoint swapback swapback demo   # fake data, no key, no network
```

Notes:

- The container runs as a non-root user, read-only root filesystem, all
  capabilities dropped.
- Never publish the port on `0.0.0.0` on the host. Anyone who can reach
  the proxy can ask it to restore placeholders.
- Upgrading: `docker compose pull && docker compose up -d`. Config and
  vault are volumes, so nothing is lost.
