# OAP first-party VPS gateway (inactive deployment source)

This is a provider-neutral **deployment definition**, not evidence that a VPS, DNS, certificate, or OAP runtime is live. It does not use Render.

## Preconditions

- A purchased, secured Linux VPS with Docker Compose and public TCP ports 80/443.
- IONOS A/AAAA records pointing to its independently verified public address.
- An authorised production database secret and authentication configuration. No secrets belong in GitHub.
- An exact `ghcr.io/royalprince777/on-any-postcode-runtime@sha256:...` digest from the passing `runtime-image` workflow.
- A real TLS contact address for Caddy. Do not copy secrets into this file.

Prepare an untracked local `.env` alongside `compose.yaml` with `OAP_DOMAIN`, `OAP_TLS_EMAIL`, `OAP_RUNTIME_IMAGE`, and `OAP_PRIMARY_DATABASE_URL`; ensure permissions and secret storage are suitable before deployment. Verify all other required application authentication environment variables from the existing OAP configuration; do not launch with a test identity or bypassed Founder gate.

Check configuration with `docker compose config --quiet` before `docker compose up -d`, then independently check DNS/TLS, `/healthz`, and genuine Founder authentication. Run no database migration automatically. This package does **not** start SMI gateway: it stays private and requires a separate reviewed, authenticated ingress design.

Fail closed: do not alter IONOS records or declare Green Gate until the real VPS address, TLS and protected endpoint response are confirmed.

## Market port 5000 — opt-in, not an additional service

The canonical Market routes (`/the-spot/market`, `/mission/organs/market/...`) run inside the existing `app:app` World container. There is **no separate Market backend or second database**. The existing default internal port remains **10000**. For a first-party instance deliberately running the *whole* canonical application on internal port **5000**, add `OAP_INTERNAL_PORT=5000` to the local, untracked `.env` before an authorised deployment. Compose passes the same port to Gunicorn and Caddy's upstream; HTTPS remains on public 443 and no port 5000 is published on the host.

This option changes the single World's internal listen port (including its other app routes), not a Market-only socket. Never mix an old Caddy configuration with a new World PORT: inspect `docker compose config` and the Caddy configuration together before changing a live installation. Existing deployments should leave `OAP_INTERNAL_PORT` unset, keeping internal port 10000.

Market acceptance on a real first-party host must use a genuine, authorised login over HTTPS: public browsing, member-only My Market, basket add/change/remove, checkout order intent without payment, My Orders, STOP and recovery. Check the deployed exact image/commit, authenticated identity and database binding and capture redacted request/result receipts. Never use a test identity, expose the unencrypted container port, create orders against production without explicit Founder approval, or claim independent Commander approval from CI. No deployment or DNS edit is made by this file.
