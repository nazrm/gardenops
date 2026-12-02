# Deployment

## Runtime Dependencies

Atomic releases use `uv sync --locked --no-dev` and plain Uvicorn.
Configuration comes from the service environment, not an implicit `.env` read.
Development and audit tools are not installed in the production environment.
Frontend dependencies are build-time only; releases do not ship `node_modules`.

Sun/shade analysis, terrain uploads, Leaflet, and the ShadeMap SDK have been
removed. The old `terrain` extra and feature/profile switches are no longer
supported; remove them from external build or maintenance commands. No database
migration or private-file deletion is required. Existing historical tables and
migrations remain unchanged for upgrade/rollback safety. Legacy snapshot fields
are ignored on import; new exports omit them. Old terrain files and encrypted
provider settings are inert and remain private, not served by the application.
Garden deletion still cleans up historical terrain uploads. Legacy token
redaction is retained for old logs and requests.

## Daily Dependency Maintenance

The managed host checks dependencies daily in a separate checkout. Routine
updates come from `maintenance/local-dependencies` and may change only
dependency manifests and locks. The fixed local builder runs policy, audits,
backend/frontend tests, and all browser journey phases as an isolated
`app-build` user. The root-owned publisher deploys only the sealed result,
then the worker publishes a PR against `main`. The owner authorized this
deploy-before-PR maintenance exception and conditional automatic merges;
ordinary source releases still use `main`. The job preserves migration
digests, takes verified backups, checks live health, and stops on failed checks.
New database migrations require a supervised deployment. The runtime versions
used for builds are recorded in `.node-version` and `.python-version`.
Before deployment, run the trusted dependency-policy checks described in
`dependency-security-policy.md`. Routine updates must satisfy the seven-day
release gate; a newer security fix requires generated base/head audit evidence.
GitHub Actions is disabled for this repository. Both `main` protections require
the host's `Local Release Gate` status and a pull request. The independent
gate rechecks the sealed receipt, live release, public health, exact PR head
and base, and its own newly posted status before an automatic merge. Source,
release-machinery, or maintenance-policy changes stop for supervised review.
The retired `gardenops-security-deploy.timer` must stay disabled; it depends on
GitHub Actions and is outside this release path.

### Supervised Source PRs

Source PRs use the manually invoked, root-owned
`/usr/local/sbin/host-gardenops-source` controller, not the
unattended dependency updater. After reviewing the full diff, an operator uses
`approve HEAD --pr NUMBER --base MAIN --live LIVE` to bind a 24-hour review to
the exact PR, source tree, paths, current main and live release. The controller's
`build HEAD` runs the canonical isolated builder with every normal policy,
advisory, backend, frontend and browser check. `verify HEAD` must pass before
`merge HEAD` can publish the required status and perform a protected exact-head
merge. `deploy HEAD` then verifies that current main is that merge and its tree
is identical to the tested head. It copies the tested release, verifies that
all application bytes are unchanged, reseals it with the current-main merge SHA
as its commit marker, and activates that release. The private deployment record
binds the tested head to the main merge commit. Backups, integrity and health
checks, and rollback remain mandatory. Migrations are not supported by this
route. Review, merge, and activation-attempt receipts stay root-only; uncertain
attempts are retained and must be investigated, not blindly retried. Changed
revisions require new review.

GardenOps can run as a standard FastAPI service behind nginx with PostgreSQL.
Redis is required for production, internet-exposed, or multi-instance rate
limiting.

## Production Baseline

Use this baseline for any internet-exposed deployment:

```bash
APP_ENV=production
INTERNET_EXPOSED=true
AUTH_REQUIRED=true
AUTH_MODE=session
AUTH_SESSION_TTL_HOURS=12
AUTH_SESSION_ABSOLUTE_TTL_HOURS=168
ALLOW_INSECURE_REMOTE=false
CORS_ALLOW_ORIGINS=https://gardenops.example.com
ALLOWED_HOSTS=gardenops.example.com
AUTH_PASSKEY_RP_ID=gardenops.example.com
AUTH_PASSKEY_ORIGINS=https://gardenops.example.com
TRUST_PROXY_HEADERS=true
TRUSTED_PROXY_CIDRS=127.0.0.1/32,::1/128
RATE_LIMIT_BACKEND=redis
RATE_LIMIT_REDIS_URL=redis://127.0.0.1:6379/0
API_DOCS_ENABLED=false
CSP_REPORT_ONLY=false
AUTH_MFA_SECRET_KEY=
```

The service rejects `API_DOCS_ENABLED=true` in production or internet-exposed
deployments, rejects `CSP_REPORT_ONLY=true` when `INTERNET_EXPOSED=true`, and
requires `RATE_LIMIT_BACKEND=redis` in production, internet-exposed, or
multi-instance modes. Session-auth deployments in production or internet-exposed
mode must also set `AUTH_MFA_SECRET_KEY` to a generated secret with at least 32
characters. Generate one with
`python -c "import secrets; print(secrets.token_urlsafe(32))"` and paste the
output as the value.

The session idle timeout defaults to 12 hours. The independent absolute timeout
defaults to 168 hours and caps renewal even while the user remains active.

If an older deployment copied the previous public placeholder value, rotate it
while the service is private: start a maintenance instance with
`APP_ENV=development` and `INTERNET_EXPOSED=false` using the old value, disable
and re-enroll MFA for affected admins, then set a generated
`AUTH_MFA_SECRET_KEY` and restart in strict mode. Do not expose the app while
using the old placeholder key.

Add provider keys only for integrations you intend to enable.

## Systemd And Nginx

The `deploy/` directory contains example files:

- `gardenops.service.example`
- `gardenops-atomic-release.conf.example`
- `gardenops-hardening.conf.example`
- `gardenops-atomic-deploy`
- `gardenops-release-preflight`
- `nginx.production.example.conf`

Review and adapt them for your host paths, service user, Python environment,
TLS termination, proxy topology, upload size, log retention, and backup policy.
The nginx access log omits query strings and referrers and redacts calendar
subscription tokens. Keep Uvicorn's access log disabled as shown in both service
examples; the edge log is the HTTP request record. Nginx request-bearing error
messages for the feed route are suppressed; its response status remains in the
redacted access log. Uvicorn access records are also disabled during app startup
because the optional external log handler otherwise propagates them. The retired
lidar upload route must not retain a large-body nginx exception.
The offline indicator highlights unverified legacy drafts older than 90 days
and offers a confirmed discard action. They are never replayed or deleted by
age alone, since a device clock jump could otherwise destroy unsaved work.

External assistant transports are no longer shipped. Stop any obsolete assistant
worker and remove its dedicated host credentials according to your retention
policy. Existing applied migrations and recorded garden data remain unchanged;
retired private capture media remains inaccessible through the media API.
Unsupported AI provider selections stay disabled until an admin explicitly
selects OpenAI. The OpenAI SDK remains the supported AI integration.
Set `GARDENOPS_TIMEZONE` explicitly when a non-default observation zone is needed.

## Atomic Releases

Production deployments build an immutable release with the isolated
`host-gardenops-local-build` worker before changing the running service. The
deployment wrapper activates only prebuilt, sealed, commit-addressed releases
under `/srv/gardenops/releases/` after service-user preflight.

Install the host-owned scripts and systemd drop-in:

```bash
sudo install -o root -g root -m 0755 deploy/gardenops-atomic-deploy \
  /usr/local/sbin/gardenops-atomic-deploy
sudo install -o root -g root -m 0755 deploy/gardenops-release-preflight \
  /usr/local/sbin/gardenops-release-preflight
sudo install -d -o root -g root -m 0755 \
  /etc/systemd/system/gardenops.service.d
sudo install -o root -g root -m 0644 \
  deploy/gardenops-atomic-release.conf.example \
  /etc/systemd/system/gardenops.service.d/atomic-release.conf
sudo install -o root -g root -m 0644 \
  deploy/gardenops-hardening.conf.example \
  /etc/systemd/system/gardenops.service.d/hardening.conf
sudo systemctl daemon-reload
```

Use the supervised local release gate to prepare and seal the exact reviewed
commit from `origin/main` as the restricted `app-build` account while the
current service remains online. Once that gate has passed and the release is
sealed, activate the prepared commit:

```bash
git fetch origin main
COMMIT=$(git rev-parse origin/main)
sudo /usr/local/sbin/gardenops-atomic-deploy activate "$COMMIT"
```

The `prepare` and `deploy` commands are disabled because they ran candidate
build steps as the interactive `ole` account, which has passwordless sudo.
The isolated worker builds without sudo and seals the result before activation.
The preflight runs as the `gardenops` service account and verifies source,
migrations, the frontend entry point and referenced assets, and application
importability. Do not activate a release that did not pass the local gate.

The deployment lock defaults to `/run/gardenops/deploy.lock`; the wrapper
creates its parent as a root-owned, non-writable runtime directory. If
`GARDENOPS_DEPLOY_LOCK` overrides this location, its parent directory must
already be root-owned and not group- or world-writable. Symbolic-link lock
paths are rejected.

`activate` reruns preflight, briefly stops the current service to close the old
writer window, applies migrations, runs the read-only backend integrity audit,
atomically updates the `current` symlink, restarts the service, and waits for
local health. The prior release is recorded as
`/srv/gardenops/previous`. Rollback is allowed only when the current and prior
migration trees are identical:

```bash
sudo /usr/local/sbin/gardenops-atomic-deploy rollback
```

This restriction is deliberate: changing application code back does not undo a
database migration. A schema-changing rollback requires an operator-reviewed
database recovery plan and a tested backup.

If preflight or migration fails, the wrapper restores the previously active
service while the `current` symlink is still unchanged. Once migrations
succeed, a later integrity failure leaves the service stopped; activation
failures continue through the existing migration-digest rollback rules.

## First Admin User

Set these values for the initial production bootstrap:

```bash
AUTH_BOOTSTRAP_USERNAME=
AUTH_BOOTSTRAP_PASSWORD=
AUTH_BOOTSTRAP_ROLE=admin
```

After the first admin account exists, remove or rotate the bootstrap values and
restart the service.

## Database

GardenOps requires PostgreSQL 16+. Run migrations before starting a new
deployment or after pulling changes:

```bash
set -a
. /etc/gardenops.env
set +a
/srv/gardenops/current/.venv/bin/python -c \
  "import gardenops.db as db; db.run_migrations()"
```

Test restores before relying on backups. Keep database dumps, media uploads,
and local terrain files out of Git.

## Redis

Use Redis for production, internet-exposed, and multi-instance rate limiting:

```bash
RATE_LIMIT_BACKEND=redis
RATE_LIMIT_REDIS_URL=redis://127.0.0.1:6379/0
```

Memory rate limiting is suitable for local development only.

## Preflight Checks

Before exposing a deployment:

- Confirm `.env` or the host env file contains no placeholder production
  secrets.
- Confirm `ALLOWED_HOSTS` and `CORS_ALLOW_ORIGINS` match the public origin.
- Confirm `AUTH_PASSKEY_RP_ID` and `AUTH_PASSKEY_ORIGINS` match the public
  HTTPS origin if passkeys are enabled.
- Confirm HTTPS is enforced at the proxy.
- Confirm API docs are disabled and CSP is enforced.
- Run the repository checks from [development.md](development.md).
- Review [SECURITY.md](../SECURITY.md).
## Local maintenance recovery

Account deactivation deliberately preserves gardens and owned data. The integrity
audit reports deactivated owners as a nonblocking retention warning; a missing
owner remains a blocking error. Neither the audit nor deployment reactivates an
account, transfers ownership, or removes retained data.

Activation runs in a subshell so its EXIT recovery trap retains its local state.
If migration or the post-migration integrity check fails before the release
switch, a previously running service is restarted on the unchanged release only
when the migration trees match. Changed migrations still require supervised
recovery rather than starting potentially incompatible old code.
A service that was already stopped remains stopped. Failed candidate startup
continues to use the existing migration-compatible rollback checks.

The deployment poller verifies health and defers when the installed revision is
strictly ahead of main, for example after an approved local repair. Divergent
history and failed health still stop the poller; this does not authorize any
deployment or waive merge/CI requirements.
