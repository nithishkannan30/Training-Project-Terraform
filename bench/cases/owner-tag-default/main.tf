provider "aws" {
  region = "ap-south-1"
  default_tags {
    tags = { Owner = "team" }
  }
}
resource "aws_s3_bucket" "b" {
  bucket = "demo-bench-bucket-789"
}
