# Deployment (Google Cloud)

RMS runs on one Google Compute Engine VM with the same two Docker images that `docker compose` runs locally, plus Caddy for HTTPS. Step-by-step commands are in the runbook: [deploy/gcp/README.md](../deploy/gcp/README.md).

## Architecture

| Need | Google Cloud / tool |
|---|---|
| Compute | Compute Engine VM `rms-vm`, e2-standard-2 (2 vCPU / 8 GB), Ubuntu 24.04 LTS, Mumbai (`asia-south1-b`), Shielded VM |
| Network | Custom VPC `rms-vpc`, subnet `10.10.0.0/24`, static external IP; firewall allows 80/443 from anywhere and SSH only from Google IAP (`35.235.240.0/20`); default network removed |
| Containers | Docker Compose: `backend` (private), `frontend` (nginx + password gate), `caddy` (public 80/443) |
| HTTPS | Caddy with automatic Let's Encrypt certificates; HTTP redirects to HTTPS |
| Persistent data | Docker volumes `rms-data` (SQLite, Qdrant, uploads) and `rms-credentials` (Google OAuth) on a 100 GB disk |
| Backups | Daily disk snapshot schedule `rms-daily-backup`, 7-day retention |
| Secrets | Root-only files on the VM: `/opt/rms/backend/.env` (LLM keys), `/opt/rms-secrets/frontend.env` (passwords) |
| Identity | VM service account with log/metric write only; deploy service account `rms-deployer` with SSH-through-IAP only |
| CI/CD | GitHub Actions `ci.yml` then `cd-gcp.yml` (Workload Identity Federation, no stored keys) |
| Cost guard | Billing budget alert (50 / 90 / 100 %) |

## Continuous delivery

1. A push to `main` runs **CI** (backend tests, frontend build, secret scan, Docker build).
2. When CI passes, **CD - GCP production** signs in to Google Cloud with OIDC (pool `github`, provider `rms-repo`, restricted to this repository and `main`) as `rms-deployer`.
3. It SSHes to the VM through IAP and runs `deploy/gcp/deploy.sh <commit>`: checks out that exact commit, rebuilds, restarts, waits for the backend health check.
4. If the new release is unhealthy, the previous commit is redeployed automatically.
5. A public smoke test confirms the site answers.

Manual redeploy: **Actions → CD - GCP production → Run workflow**. Settings live in the GitHub environment `production` (variables only, no secrets).

## LLM configuration

Set in `deploy/gcp/docker-compose.prod.yml`:

| Order | Provider | Models |
|---|---|---|
| 1 | Groq | `qwen/qwen3.8-27b`, then `openai/gpt-oss-120b`, `openai/gpt-oss-20b` |
| 2 | OpenRouter (fallback) | `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`, then other free models |

## Password gate

The frontend container requires a shared password when these are set (in production they come from `/opt/rms-secrets/frontend.env`):

| Variable | Effect |
|---|---|
| `ACCESS_PASSWORD` | Every page and `/api` call requires sign-in as user `recruiter`. |
| `ADMIN_PASSWORD` | User `admin` can also change Settings (API keys, Google Calendar connection); `recruiter` cannot. |

Neither set → no gate (default for local `docker compose`). Implemented in `frontend/docker-entrypoint.d/40-access-password.sh`. Browsers inside apps such as WhatsApp or Gmail cannot show the sign-in prompt; open the link in Chrome or Safari.

## Google Calendar on the server

Use an OAuth client of type **Web application** whose authorised redirect URIs include `https://<host>/api/calendar/oauth/callback`, upload its JSON in Settings as `admin`, then **Connect Google Calendar**. If the OAuth consent screen is in *Testing*, Google expires the connection after 7 days; publish the app to avoid that.

## Scaling and resizing

- SQLite and embedded Qdrant are single-writer: run one backend. To scale out, move to PostgreSQL and a Qdrant server.
- Resize the VM: stop it, `gcloud compute instances set-machine-type rms-vm --machine-type=e2-standard-4`, start it. Data and IP are kept.

## Cost notes

- e2-standard-2 running 24×7 + 100 GB disk + snapshots + static IP: about US$ 60 / month, paid from the Google Cloud free-trial credit while it lasts.
- When the free trial ends, Google stops the VM; nothing is charged unless the billing account is upgraded.
