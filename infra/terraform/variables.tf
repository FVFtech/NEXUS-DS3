variable "aws_region" { type = string }
variable "environment" { type = string }
variable "project_name" { type = string default = "nexus" }
variable "vpc_cidr" { type = string default = "10.40.0.0/16" }
variable "private_subnet_cidrs" { type = list(string) default = ["10.40.1.0/24", "10.40.2.0/24"] }
variable "public_subnet_cidrs" { type = list(string) default = ["10.40.101.0/24", "10.40.102.0/24"] }
variable "db_username" { type = string }
variable "db_password" { type = string sensitive = true }
variable "app_image" { type = string }
variable "allowed_egress_cidrs" { type = list(string) default = ["0.0.0.0/0"] }
variable "desired_count" { type = number default = 1 }
variable "container_port" { type = number default = 8000 }
