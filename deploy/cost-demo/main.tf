# Cost optimizer demo. Put it in a folder called cost-demo in your terraform-demo repo.
# Open a PR to see the advice. DO NOT MERGE: a real server costs money.
provider "aws" {
  region = "ap-south-1"
}

resource "aws_instance" "web" {
  ami           = "ami-0123456789abcdef0" # placeholder, only used for the preview
  instance_type = "t3.large"

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    encrypted = true
  }

  tags = {
    Name  = "demo-web" # demo-web, demo-busy, demo-young or my-new-api
    Owner = "nithish"
    # ExpectedPeakVCPU     = "0.5"
    # ExpectedPeakMemoryGB = "3"
  }
}
