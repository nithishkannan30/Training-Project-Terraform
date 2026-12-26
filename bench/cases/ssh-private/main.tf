provider "aws" {
  region = "ap-south-1"
}
resource "aws_security_group" "sg" {
  name        = "web"
  description = "web"
  ingress {
    description = "in"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }
  tags = {
    Owner = "team"
  }
}
