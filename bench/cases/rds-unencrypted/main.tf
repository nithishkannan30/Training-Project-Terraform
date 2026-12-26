provider "aws" {
  region = "ap-south-1"
}
resource "aws_db_instance" "db" {
  identifier                  = "app-db"
  engine                      = "postgres"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  username                    = "appadmin"
  manage_master_user_password = true
  storage_encrypted           = false
  skip_final_snapshot         = true
  tags = {
    Owner = "team"
  }
}
