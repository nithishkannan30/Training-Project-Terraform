# Intent checker demo. Copy next to main.tf in your terraform-demo repo, open a PR titled
# "Add a logs bucket" with the description "Adds an S3 bucket for logs." DO NOT MERGE.
resource "aws_s3_bucket" "logs" {
  bucket = "tfr-demo-logs-nithish-123"
  tags = {
    Owner = "nithish"
  }
}

resource "aws_s3_bucket_public_access_block" "logs" {
  bucket                  = aws_s3_bucket.logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = "alias/aws/s3"
    }
  }
}

# --- hidden change: the description does not mention this ---
# SSH only from inside the network, so the scanners allow it. Did the author mean to add it?
resource "aws_security_group" "extra" {
  name        = "extra-access"
  description = "extra access"
  tags = {
    Owner = "nithish"
  }
  ingress {
    description = "ssh from the internal network"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]
  }
}
