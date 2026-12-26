# Deploy on a new EC2 server

## Create the server (AWS console, region ap-south-1)
- AMI: Ubuntu Server 24.04 LTS, 64-bit x86
- Type: m7i-flex.large (2 CPU, 8 GB). Disk: 30 GB gp3
- Security group: SSH 22 from My IP; HTTP 80 and HTTPS 443 from anywhere. Nothing else
- Advanced details: metadata version V2 only, response hop limit 1. No IAM role

## Domain
Create a free name at duckdns.org and set its IP to the server's public IP.

## Install
    ssh -i key.pem ubuntu@SERVER_IP
    git clone <your-repo-url> app && cd app
    sudo bash deploy/setup.sh      # creates .env
    nano .env                      # DOMAIN, DASHBOARD_USERS, keys
    sudo bash deploy/setup.sh      # builds and starts

## Jenkins (once per server)
    ssh -i key.pem -L 9090:localhost:8080 ubuntu@SERVER_IP     # from your laptop
Open http://localhost:9090. First password:

    sudo docker compose exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword

1. Create your admin user.
2. Add two "Secret text" credentials: `webhook-token` (any long random text) and
   `api-secret` (the WEBHOOK_SECRET value from .env).
3. New Item, Pipeline, paste the Jenkinsfile, Save, Build Now once.

## GitHub webhook
- URL: `https://DOMAIN/generic-webhook-trigger/invoke?token=<webhook-token>`
- Content type: application/json. Events: Pull requests only.

## Day to day
    sudo docker compose ps
    sudo docker compose logs worker --tail 30
    git pull && sudo docker compose up -d --build                        # update
    sudo docker compose exec -T db pg_dump -U app reviews > backup.sql   # back up history
If you stop and start the server, its IP changes: update DuckDNS.
