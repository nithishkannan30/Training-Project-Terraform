provider "aws" {
  region = "ap-south-1"
}
resource "aws_security_group" "sg" {
  name        = "web"
  description = "web"
  ingress {
    description = "in"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = {
    Owner = "team"
  }
}
