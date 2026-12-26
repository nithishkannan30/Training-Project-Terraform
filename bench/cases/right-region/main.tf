provider "aws" {
  region = "ap-south-1"
}
resource "aws_s3_bucket" "b" {
  bucket = "demo-bench-bucket-456"
  tags = {
    Owner = "team"
  }
}
