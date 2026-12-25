resource "aws_instance" "app" {
  ami           = var.ami_id
  instance_type = "t3.micro"

  tags = {
    Name = "app-server"
  }
}

variable "ami_id" {
  type    = string
  default = "ami-0123456789abcdef0" # placeholder so plan can run
}
