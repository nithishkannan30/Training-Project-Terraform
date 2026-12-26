provider "aws" {
  region = "ap-south-1"
}
resource "aws_security_group" "sg" {
  name        = "web"
  description = "web"
  tags = {
    Owner = "team"
  }
}
resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.sg.id
  description       = "ssh"
  from_port         = 22
  to_port           = 22
  ip_protocol       = "tcp"
  cidr_ipv4         = "0.0.0.0/0"
  tags = {
    Owner = "team"
  }
}
