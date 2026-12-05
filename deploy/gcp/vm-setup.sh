set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq ca-certificates curl git unattended-upgrades >/dev/null
# Docker official repo
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update -qq
sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
sudo systemctl enable --now docker
# log rotation for containers
echo '{"log-driver":"json-file","log-opts":{"max-size":"20m","max-file":"5"}}' | sudo tee /etc/docker/daemon.json >/dev/null
sudo systemctl restart docker
# 4 GB swap
if ! swapon --show | grep -q /swapfile; then sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null; fi
# automatic security updates
sudo dpkg-reconfigure -f noninteractive unattended-upgrades
# code from GitHub
if [ ! -d /opt/rms/.git ]; then sudo git clone -q https://github.com/riteshbobby09-eng/recruitment-management-system.git /opt/rms; fi
sudo chown -R root:root /opt/rms
echo "--- summary"
docker --version; docker compose version
free -h | head -2; df -h / | tail -1
cd /opt/rms && sudo git log -1 --format='repo commit: %h %s'
