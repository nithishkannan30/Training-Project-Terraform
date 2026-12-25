resource "aws_security_group" "web_sg" {
  name        = "web-sg"
  description = "SSH access to the web server"

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }

  tags = {
    Owner = "team-platform"
  }
}
