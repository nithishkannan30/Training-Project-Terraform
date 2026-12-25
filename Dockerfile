FROM hashicorp/terraform:1.9 AS terraform
FROM aquasec/trivy:0.76.2 AS trivy

FROM python:3.12-slim
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY --from=trivy /usr/local/bin/trivy /usr/local/bin/trivy
# Checkov gets its own environment so its libraries don't clash with ours
RUN python -m venv /opt/checkov && /opt/checkov/bin/pip install --no-cache-dir checkov \
    && ln -s /opt/checkov/bin/checkov /usr/local/bin/checkov
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api api
COPY worker worker
RUN useradd -m app
USER app
