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

## Optional private SMI gateway (port 5000, source prepared; not deployed)

This is an **overlay on the existing World deployment**, not a second SMI brain.
`compose.smi.yaml` starts the existing `smi_gateway:app` using the **same exact
runtime image** as `world`. The gateway binds port 5000 **inside the Docker
network only**; Caddy terminates HTTPS for the separately verified private
`OAP_SMI_DOMAIN` and passes requests to `smi:5000`.
The public World hostname and its `world:10000` path remain unchanged.
The existing SMI allowlist and Founder-only app route authentication apply.

**Native worker boundary:** this overlay provides the protected SMI web/control
surface, **not** independent execution. The exact PR image intentionally lacks
`.git` (see `.dockerignore`), so the existing offline engineering acceptance
handler cannot execute safely inside this image without a separately verified
clean, revision-pinned local checkout and existing PostgreSQL worker process.
Do not auto-start an unproven worker or call the protected web UI a functioning
native engineering organism. Job dispatch and the 21 Truth Mode gates remain
evidence-limited until separately observed and certified.

**Activation prerequisites (do not place secrets in Git):**
- Independently verified Linux VPS, World DNS, SMI hostname DNS and TLS.
- A published and pullable reviewed exact image digest. Passing PR image CI
  builds a test image only; it does **not** publish a production image.
- Secure local environment: `OAP_SMI_DOMAIN`, `OAP_SMI_GATEWAY_SECRET`
  (at least 32 random bytes, same on both apps), `OAP_SESSION_SECRET`,
  `NEON_AUTH_BASE_URL`, verified `OAP_HUMAN_AUTHORITY_ID`, and existing
  application/database secrets. Maintain the existing supported auth contract;
  do not substitute test credentials or disable authentication.
- An operator-controlled rollback with backups, preserved local modifications,
  reviewed domain routing and no automatic database migrations.
- Independent Commander, Guardian and HRM acceptance for production promotion.

**Validate on the actual authorized VPS** with the existing untracked `.env`:
```sh
docker compose -f compose.yaml -f compose.smi.yaml config --quiet
```
Only after reviewing the resulting configuration, digest, credentials and
rollback: operator may opt in to starting the **existing** Compose stack with
both file arguments. This GitHub PR does not remotely execute that command.

**Acceptance:** confirm HTTPS and TLS for both hostnames; unauthenticated
`/mission/organiser` is denied or redirected; non-Founder access is denied;
Founder sign-in works at `https://<verified-smi-host>/auth?next=/mission/organiser`;
`/mission/organiser` shows the 21 governance checks with actual owner-scoped
receipt status; port 5000 is not bound publicly; exact runtime SHA and first-party
PostgreSQL receipts are independently verified; rollback restored if any gate
fails. `/healthz` indicates process health only, never native engineering,
Commander certification or device acceptance. Keep the release draft otherwise.
