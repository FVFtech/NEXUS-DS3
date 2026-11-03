
terraform {
  required_version = ">= 1.9.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_kms_key" "app" {
  description             = "NEXUS application KMS key"
  deletion_window_in_days = 30
}

resource "aws_s3_bucket" "evidence" {
  bucket_prefix = "nexus-evidence-${var.environment}-"
}

resource "aws_s3_bucket_versioning" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = aws_kms_key.app.arn
      sse_algorithm     = "aws:kms"
    }
  }
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/nexus/${var.environment}/app"
  retention_in_days = 30
}

resource "aws_ecs_cluster" "app" {
  name = "nexus-${var.environment}"
}

output "evidence_bucket" { value = aws_s3_bucket.evidence.bucket }
output "kms_key_arn" { value = aws_kms_key.app.arn }
