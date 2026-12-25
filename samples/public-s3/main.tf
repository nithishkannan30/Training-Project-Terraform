resource "aws_s3_bucket" "files" {
  bucket = "tf-reviewer-demo-files"

  tags = {
    Owner = "team-platform"
  }
}

# Bad: all four public access protections are switched off
resource "aws_s3_bucket_public_access_block" "files" {
  bucket                  = aws_s3_bucket.files.id
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}
