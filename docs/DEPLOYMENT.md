# Deployment (Phase 2 — not done yet)

The same two Docker images that `docker compose` runs locally are what Azure runs. Nothing below has been created; do it only after the local version is approved.

## Target architecture on Azure

| Need | Azure service |
|---|---|
| Image registry | Azure Container Registry (ACR) |
| Run frontend + backend | Azure Container Apps (one environment, two apps; frontend public, backend internal ingress) |
| Persistent `DATA_DIR` | Azure Files share mounted at `/app/data` (one backend replica — SQLite and embedded Qdrant are single-writer) |
| Secrets (OpenRouter key, Google OAuth JSON) | Azure Key Vault, referenced as Container App secrets |
| Logs and monitoring | Log Analytics + Application Insights |
| Sign-in (required before real use) | Microsoft Entra ID (Container Apps built-in authentication) |
| Scale-out later | Azure Database for PostgreSQL + Qdrant server or Azure AI Search |

Backend container: ≥ 2 vCPU / 4 GiB (BGE + cross-encoder on CPU). Frontend: 0.25 vCPU / 0.5 GiB with `BACKEND_URL` set to the backend app's internal URL.

## Step outline

1. `az group create`, `az acr create`, `az containerapp env create` (with Log Analytics), storage account + file share, `az containerapp env storage set`.
2. Key Vault with `OPENROUTER-API-KEY`; give the backend app a managed identity with secret read access.
3. Create the backend app (internal ingress, port 8000, volume `/app/data`, env `ALLOW_UI_KEY_ENTRY=false`, `FRONTEND_URL`, `GOOGLE_REDIRECT_URI=https://<frontend-host>/api/calendar/oauth/callback`, `CORS_ORIGINS`) and the frontend app (external ingress, port 80, `BACKEND_URL`).
4. Register the redirect URI in the Google OAuth client.
5. GitHub → Azure trust: an Entra app registration with a federated credential for this repository (OIDC, no stored password). Add secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and variables `ACR_NAME`, `AZURE_RESOURCE_GROUP`, `BACKEND_CONTAINER_APP`, `FRONTEND_CONTAINER_APP`.
6. Run **Actions → Deploy to Azure** (`.github/workflows/deploy-azure.yml`, manual only): builds both images in ACR tagged with the commit SHA and rolls out new revisions.
7. Enable Entra ID authentication on the frontend app before sharing the URL.

Each command will be explained and run step by step in Phase 2.

## Password gate for test deployments

Until Entra ID sign-in is enabled, the frontend container can require a shared password. Set these as Container App **secrets** (or in `docker compose` environment):

| Variable | Effect |
|---|---|
| `ACCESS_PASSWORD` | Every page and `/api` call requires sign-in as user `recruiter`. |
| `ADMIN_PASSWORD` | User `admin` can also change Settings (API keys, Google Calendar connection); `recruiter` cannot. |

Neither set → no gate (default for local `docker compose`). Implemented in `frontend/docker-entrypoint.d/40-access-password.sh`.

For a temporary link from a development machine without Docker, `vite preview` supports the same `ACCESS_PASSWORD` / `ACCESS_USER` variables (see `frontend/vite.config.ts`) and can be exposed with a Cloudflare quick tunnel: `cloudflared tunnel --url http://localhost:4173`.

## Cost notes

- Container Apps: monthly free grant (vCPU-seconds, GiB-seconds, requests) per subscription; a backend running 24/7 at 1 vCPU / 2 GiB exceeds it slightly (a few US$ per 72 h).
- Azure Container Registry Basic: billed per day while it exists.
- Azure Files and Log Analytics: cents at this volume.
- On a Free Trial with the spending limit on, usage is paid from trial credit and cannot be charged to a card. Delete the resource group after testing to stop all charges.
