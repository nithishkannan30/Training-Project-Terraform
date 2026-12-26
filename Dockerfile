FROM hashicorp/terraform:1.9 AS terraform
FROM aquasec/trivy:0.76.2 AS trivy

FROM openpolicyagent/conftest:v0.56.0 AS conftest

FROM node:22-slim AS dashboard
WORKDIR /ui
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY dashboard/index.html dashboard/vite.config.js ./
COPY dashboard/src src
RUN npm run build

FROM python:3.12-slim
ADD https://infracost.io/downloads/v2.25.0/infracost-linux-amd64.tar.gz /tmp/infracost.tar.gz
RUN tar -xzf /tmp/infracost.tar.gz -C /tmp \
    && install -m 755 /tmp/infracost /usr/local/bin/infracost && rm /tmp/infracost*
COPY --from=conftest /usr/local/bin/conftest /usr/local/bin/conftest
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY --from=trivy /usr/local/bin/trivy /usr/local/bin/trivy
# Checkov gets its own environment so its libraries don't clash with ours
RUN python -m venv /opt/checkov && /opt/checkov/bin/pip install --no-cache-dir checkov \
    && ln -s /opt/checkov/bin/checkov /usr/local/bin/checkov
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api api
COPY --from=dashboard /ui/dist dashboard_dist
COPY worker worker
COPY policies policies
COPY bench bench
RUN useradd -m app
USER app
