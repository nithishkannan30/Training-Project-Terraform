FROM hashicorp/terraform:1.12 AS terraform

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates unzip && rm -rf /var/lib/apt/lists/*
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
# Only the AWS provider can be used
RUN mkdir /tmp/m && cd /tmp/m \
    && printf 'terraform {\n  required_providers {\n    aws = { source = "hashicorp/aws", version = "~> 6.0" }\n  }\n}\n' > main.tf \
    && terraform providers mirror /opt/providers \
    && cd /opt/providers/registry.terraform.io/hashicorp/aws \
    && for z in *.zip; do v=${z#terraform-provider-aws_}; v=${v%%_*}; arch=${z#*_${v}_}; arch=${arch%.zip}; \
         mkdir -p $v/$arch && unzip -q $z -d $v/$arch && rm $z; done \
    && rm -f *.json && rm -rf /tmp/m
RUN pip install --no-cache-dir "psycopg[binary]"
COPY deployer/deployer.py /app/deployer.py
RUN useradd -m deployer && mkdir /data && chown deployer /data
USER deployer
CMD ["python", "-I", "/app/deployer.py"]
