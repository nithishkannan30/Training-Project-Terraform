resource "aws_instance" "app" {
  ami           = var.ami_id
  instance_type = "t3.micro"

  tags = {
    Name = "app-server"
  }
}

variable "ami_id" {
  type = string
}
