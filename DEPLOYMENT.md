# Production deployment with Cloudflare Tunnel

## Without Docker

The native host scripts support a Debian/Ubuntu-style PostgreSQL installation.
Install PostgreSQL, PostGIS, `uv`, OpenSSL, and `cloudflared`, and make sure
PostgreSQL is accepting local TCP connections on port 5432.

Run the one-time setup with the public Cloudflare hostname:

```bash
chmod +x scripts/setup-host.sh scripts/run-host.sh
./scripts/setup-host.sh dashboard.example.com
```

The setup creates a dedicated `cybergis` PostgreSQL role and database,
generates a random password, enables PostGIS, writes a mode-600 `.env`,
installs locked dependencies, and imports the source data. An existing `.env`
is copied to an ignored timestamped backup before replacement.

Start the application in the foreground:

```bash
./scripts/run-host.sh
```

The server listens only on `127.0.0.1:8000`. Configure `cloudflared` to use
`http://127.0.0.1:8000`. Use a service manager such as systemd for automatic
restart after the foreground run has been verified.

## Docker Compose alternative

## 1. Configure the application

Install Docker Engine, Docker Compose, and `cloudflared` on the destination host.
Extract the deployment archive, then create the private environment file:

```bash
cp .env.example .env
openssl rand -hex 32
```

Put the generated value in `POSTGRES_PASSWORD`; it must not remain empty.
Set `POSTGRES_USER`, `POSTGRES_DB`, and `ALLOWED_HOSTS` in `.env`.
`ALLOWED_HOSTS` must be the public hostname, for example
`dashboard.example.com`. Leave `DATABASE_URL` empty when using Compose.

Do not commit or copy `.env`, tunnel JSON credentials, or tunnel tokens into
the project directory.

## 2. Start the database and application

```bash
docker compose up --detach --build
docker compose ps
curl --fail http://127.0.0.1:8000/api/health
```

On the first start, the `init-db` service creates the PostGIS tables and
imports the bundled Illinois counties plus the public WRI power-plant dataset.
Later starts keep existing data.

The database has no published host port. The web app is published only on
`127.0.0.1:8000`, so another machine on the LAN cannot bypass Cloudflare.

Do not start production with `uv run uvicorn ...`: that runs on the host and
does not receive Compose's database URL. If direct host execution is
deliberately required for development, set `DATABASE_URL` to credentials for
an already-running local PostgreSQL/PostGIS instance:

```dotenv
DATABASE_URL=postgresql+psycopg2://cybergis:REAL_PASSWORD@localhost:5432/cybergis
```

### Password authentication failures

An error containing `password authentication failed for user "USER"` means
that `.env` still contains example credentials. Replace them; do not create a
PostgreSQL role literally named `USER`.

PostgreSQL applies `POSTGRES_USER` and `POSTGRES_PASSWORD` only when a new
data volume is initialized. Changing `.env` does not change the password in
an existing volume. Preserve production data: change the role password from
PostgreSQL instead of deleting its volume.

## 3. Configure Cloudflare Tunnel

Create a locally managed tunnel, then copy
`deploy/cloudflared-config.example.yml` to `~/.cloudflared/config.yml` and
replace the UUID, user path, and hostname.

```bash
cloudflared tunnel ingress validate
cloudflared tunnel route dns REPLACE_WITH_TUNNEL_UUID dashboard.example.com
cloudflared tunnel run REPLACE_WITH_TUNNEL_UUID
```

Install `cloudflared` as a system service after the foreground test succeeds.
Keep the final catch-all `http_status:404` ingress rule.

## 4. Cloudflare security controls

Before creating the public hostname, create a Cloudflare Access self-hosted
application and an explicit Allow policy if this dashboard is not meant for the
general public. Enable **Protect with Access** for the tunnel so `cloudflared`
validates Access tokens.

For a public dashboard, configure a rate-limiting rule for `/api/*` and keep
Cloudflare managed WAF rules enabled. Do not create router port-forwarding or
firewall allow rules for ports 8000 or 5432; Tunnel uses outbound connections.

## 5. Operations

Apply application updates:

```bash
docker compose up --detach --build
```

Back up the database:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > cybergis-backup.sql
```

Restore and disaster-recovery procedures should be tested before production
use. Rotate the PostgreSQL password and tunnel credentials if either is ever
exposed.
