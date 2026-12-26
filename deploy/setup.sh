#!/usr/bin/env bash
# Sets up a fresh Ubuntu 24.04 server. Safe to run again.  Usage: sudo bash deploy/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }

echo "== Installing Docker"
apt-get update -q
apt-get install -y -q docker.io docker-compose-v2 docker-buildx openssl
systemctl enable --now docker

if ! swapon --show | grep -q /swapfile; then
  echo "== Adding 4 GB swap, so builds do not run out of memory"
  [ -f /swapfile ] || { fallocate -l 4G /swapfile; chmod 600 /swapfile; mkswap /swapfile; }
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | tr -d '\r'; }
put() { sed -i "/^$1=/d" .env; [ -z "$(tail -c1 .env)" ] || echo >> .env; echo "$1=$2" >> .env; }

if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  [ -n "${SUDO_USER:-}" ] && chown "$SUDO_USER" .env
  put WEBHOOK_SECRET "$(openssl rand -hex 24)"
  put SESSION_SECRET "$(openssl rand -hex 32)"
  put DOMAIN ""
  echo
  echo "Created .env. Now fill in DOMAIN, DASHBOARD_USERS and your keys (nano .env), then run this again."
  exit 0
fi

case "$(value WEBHOOK_SECRET)" in ""|change-me|local-dev-secret) echo "Set a real WEBHOOK_SECRET in .env"; exit 1;; esac
case "$(value DASHBOARD_USERS)" in ""|*a-strong-password*) echo "Set DASHBOARD_USERS in .env"; exit 1;; esac
[ -n "$(value DOMAIN)" ] || { echo "Set DOMAIN in .env"; exit 1; }

# With this line, plain 'docker compose ...' commands include the server file too
put COMPOSE_FILE "docker-compose.yml:docker-compose.override.yml:deploy/docker-compose.prod.yml"

echo "== Building and starting (the first time takes several minutes)"
docker compose up -d --build
docker compose ps
echo
echo "Dashboard:       https://$(value DOMAIN)"
echo "GitHub webhook:  https://$(value DOMAIN)/generic-webhook-trigger/invoke?token=<your-webhook-token>"
