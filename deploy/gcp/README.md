# RMS on a Google Cloud VM

Production deployment of RMS on one Compute Engine VM with Docker Compose and Caddy (automatic HTTPS).
No API keys or passwords live in this folder; they stay on the server in root-only files.

## Architecture

```
Internet ──443/80──► Caddy (Let's Encrypt TLS) ──► frontend (nginx + password gate) ──► backend (FastAPI, private)
                                                                                          │
                                                       Docker volumes: rms-data, rms-credentials (SQLite, Qdrant, uploads)
```

| Resource | Value |
|---|---|
| Region / zone | asia-south1 (Mumbai) / asia-south1-b |
| Network | custom VPC `rms-vpc`, subnet `rms-subnet-mumbai` 10.10.0.0/24, default network deleted |
| Firewall | `rms-allow-web` tcp 80,443 from 0.0.0.0/0; `rms-allow-ssh-iap` tcp 22 from 35.235.240.0/20 (IAP only) |
| VM | `rms-vm`, e2-standard-2 (2 vCPU / 8 GB), Ubuntu 24.04 LTS, 100 GB pd-balanced, Shielded VM, OS Login |
| Identity | service account `rms-vm-sa` with only `logging.logWriter` + `monitoring.metricWriter` |
| Backups | snapshot schedule `rms-daily-backup`, daily, kept 7 days |
| Public URL | `https://<static-ip-with-dashes>.sslip.io` (static IP `rms-ip`) |

## 1. Cloud resources (gcloud, run once)

```bash
P=<project-id>; R=asia-south1; Z=asia-south1-b
gcloud services enable compute.googleapis.com iap.googleapis.com --project $P
gcloud compute networks create rms-vpc --project $P --subnet-mode=custom
gcloud compute networks subnets create rms-subnet-mumbai --project $P --network=rms-vpc --region=$R --range=10.10.0.0/24 --enable-private-ip-google-access
gcloud compute firewall-rules create rms-allow-web --project $P --network=rms-vpc --allow=tcp:80,tcp:443 --source-ranges=0.0.0.0/0 --target-tags=rms-web
gcloud compute firewall-rules create rms-allow-ssh-iap --project $P --network=rms-vpc --allow=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=rms-web
gcloud compute addresses create rms-ip --project $P --region=$R
gcloud iam service-accounts create rms-vm-sa --project $P
# grant roles/logging.logWriter and roles/monitoring.metricWriter to rms-vm-sa
gcloud compute resource-policies create snapshot-schedule rms-daily-backup --project $P --region=$R --daily-schedule --start-time=21:30 --max-retention-days=7
gcloud compute instances create rms-vm --project $P --zone=$Z --machine-type=e2-standard-2 \
  --network=rms-vpc --subnet=rms-subnet-mumbai --address=rms-ip --tags=rms-web \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=100GB --boot-disk-type=pd-balanced \
  --shielded-secure-boot --shielded-vtpm --shielded-integrity-monitoring \
  --service-account=rms-vm-sa@$P.iam.gserviceaccount.com --scopes=cloud-platform --metadata=enable-oslogin=TRUE
gcloud compute disks add-resource-policies rms-vm --project $P --zone=$Z --resource-policies=rms-daily-backup
```

## 2. Server setup

```bash
gcloud compute ssh rms-vm --zone asia-south1-b --tunnel-through-iap --command="bash -s" < deploy/gcp/vm-setup.sh
```
Installs Docker (official repo, log rotation), a 4 GB swap file, unattended security upgrades, and clones this repo to `/opt/rms`.

## 3. Secrets (never committed)

| File on the VM | Contents | Permissions |
|---|---|---|
| `/opt/rms/backend/.env` | `OPENROUTER_API_KEY`, `GROQ_API_KEY` | root, 600 |
| `/opt/rms-secrets/frontend.env` | `ACCESS_PASSWORD`, `ADMIN_PASSWORD` (password gate) | root, 600 |

Enter keys from your Mac without echoing them:
```bash
read -s "OR?OpenRouter key: "; echo; read -s "GQ?Groq key: "; echo
printf 'OPENROUTER_API_KEY=%s\nGROQ_API_KEY=%s\n' "$OR" "$GQ" | gcloud compute ssh rms-vm --zone asia-south1-b --tunnel-through-iap \
  --command='sudo install -m 600 -o root -g root /dev/stdin /opt/rms/backend/.env'; unset OR GQ
```

## 4. Start / update

**Automatic (normal):** every push to `main` runs CI; when CI passes, `.github/workflows/cd-gcp.yml` deploys that exact
commit to the VM with `deploy/gcp/deploy.sh` (build, restart, health check, automatic rollback). GitHub logs in to GCP
with Workload Identity Federation (pool `github`, provider `rms-repo`, restricted to this repo's `main` branch) as
`rms-deployer`, which can only SSH to the VM through IAP. Settings live in the GitHub environment `production`
(variables `GCP_PROJECT`, `GCP_ZONE`, `GCP_VM`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`, `PUBLIC_URL`).

**Manual:** Actions tab -> "CD - GCP production" -> Run workflow, or on the VM:
```bash
cd /opt/rms && sudo git fetch origin && sudo bash deploy/gcp/deploy.sh origin/main
```
First start: set the public host name in `Caddyfile` and `docker-compose.prod.yml` (`<ip-with-dashes>.sslip.io`), then
`sudo docker compose -f docker-compose.yml -f deploy/gcp/docker-compose.prod.yml up -d --build`.

## 5. Checks

```bash
curl -I https://<host>/                       # 401 = password gate up
curl -u recruiter:*** https://<host>/api/health   # {"status":"ok","models_loaded":true}
sudo docker compose -f docker-compose.yml -f deploy/gcp/docker-compose.prod.yml ps
```

Google Meet: add `https://<host>/api/calendar/oauth/callback` to the Web OAuth client's authorised redirect URIs, then upload the client JSON in Settings as admin.

## Notes

- `OAUTHLIB_INSECURE_TRANSPORT=1` is a stopgap: TLS ends at Caddy and the backend builds the OAuth callback from the internal http URL. Proper fix: build the callback from `GOOGLE_REDIRECT_URI`, then remove the flag.
- Resize later: stop the VM, `gcloud compute instances set-machine-type rms-vm --machine-type=e2-standard-4`, start it. Data and IP are kept.
