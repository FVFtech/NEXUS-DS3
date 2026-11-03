variable "aws_region" {
  type = string
}
variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "sandbox", "staging", "production"], var.environment)
    error_message = "Use dev, sandbox, staging, or production."

  }
}
variable "project_name" {
  type    = string
  default = "nexus"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,15}$", var.project_name))
    error_message = "Use a short lowercase DNS-compatible project name."

  }
}
variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}
variable "private_subnet_cidrs" {
  type    = list(string)
  default = ["10.40.1.0/24", "10.40.2.0/24"]
  validation {
    condition     = length(var.private_subnet_cidrs) >= 2 && length(var.private_subnet_cidrs) == length(var.public_subnet_cidrs)
    error_message = "RDS requires at least two private subnets and one matching public subnet per AZ."
  }
}
variable "public_subnet_cidrs" {
  type    = list(string)
  default = ["10.40.101.0/24", "10.40.102.0/24"]
  validation {
    condition     = length(var.public_subnet_cidrs) >= 2
    error_message = "ALB requires public subnets in at least two availability zones."
  }
}
variable "db_backup_retention_days" {
  type    = number
  default = 35
  validation {
    condition     = var.db_backup_retention_days >= 7 && var.db_backup_retention_days <= 35
    error_message = "Retain backups for 7 to 35 days."
  }
}
variable "postgres_engine_version" {
  type    = string
  default = "17"
}
variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}
variable "app_image" {
  type = string
  validation {
    condition     = can(regex("@sha256:[a-f0-9]{64}$", var.app_image))
    error_message = "Use a reviewed image pinned by SHA-256 digest."
  }
}
variable "database_url_secret_arn" {
  type        = string
  description = "Existing populated secret containing the runtime role PostgreSQL DSN, never the owner DSN."
  validation {
    condition     = can(regex("^arn:[^:]+:secretsmanager:", var.database_url_secret_arn))
    error_message = "Supply a populated Secrets Manager secret ARN."
  }
}
variable "session_signing_key_secret_arn" {
  type        = string
  description = "Existing populated secret containing at least 32 cryptographically random bytes represented as text."
  validation {
    condition     = can(regex("^arn:[^:]+:secretsmanager:", var.session_signing_key_secret_arn))
    error_message = "Supply a populated Secrets Manager secret ARN."
  }
}
variable "runtime_secret_kms_key_arns" {
  type        = list(string)
  description = "Exact KMS key ARNs for the runtime secrets; use the actual keys, never a wildcard."
  validation {
    condition     = length(var.runtime_secret_kms_key_arns) > 0 && alltrue([for arn in var.runtime_secret_kms_key_arns : can(regex("^arn:[^:]+:kms:[^:]+:[0-9]+:key/", arn))])
    error_message = "Supply exact KMS key ARNs for runtime secret decryption."
  }
}
variable "ingress_cidrs" {
  type        = list(string)
  description = "Approved institutional client CIDRs, preferably through a private access gateway."
  validation {
    condition     = length(var.ingress_cidrs) > 0 && !contains(var.ingress_cidrs, "0.0.0.0/0")
    error_message = "Explicit client CIDRs required; unrestricted public ingress is forbidden."
  }
}
variable "allowed_https_egress_cidrs" {
  type        = list(string)
  description = "Approved HTTPS proxy/service CIDRs for ECR, logs, secrets and external providers."
  validation {
    condition     = length(var.allowed_https_egress_cidrs) > 0 && !contains(var.allowed_https_egress_cidrs, "0.0.0.0/0")
    error_message = "Supply restricted HTTPS destinations or proxy CIDRs."
  }
}
variable "desired_count" {
  type        = number
  default     = 0
  description = "Keep zero until migration, identity integration and secret population are independently verified."
  validation {
    condition     = var.desired_count >= 0 && floor(var.desired_count) == var.desired_count
    error_message = "Use a nonnegative integer task count."
  }
}
variable "container_port" {
  type    = number
  default = 8000
  validation {
    condition     = var.container_port == 8000
    error_message = "The packaged application listens on port 8000."
  }
}
variable "evidence_retention_days" {
  type    = number
  default = 3650
  validation {
    condition     = var.evidence_retention_days >= 1 && var.evidence_retention_days <= 36500
    error_message = "Set an approved COMPLIANCE retention of 1 to 36500 days."
  }
}
variable "acm_certificate_arn" {
  type = string
  validation {
    condition     = can(regex("^arn:[^:]+:acm:[^:]+:[0-9]+:certificate/", var.acm_certificate_arn))
    error_message = "A validated regional ACM certificate ARN is required."
  }
}

variable "oidc_issuer" {
  type = string
  validation {
    condition     = can(regex("^https://[^/]+", var.oidc_issuer))
    error_message = "An approved HTTPS OIDC issuer is required."
  }
}
variable "oidc_audience" {
  type = string
  validation {
    condition     = length(var.oidc_audience) > 0
    error_message = "An institution-specific audience is required."
  }
}
variable "oidc_jwks_url" {
  type = string
  validation {
    condition     = can(regex("^https://[^/]+", var.oidc_jwks_url))
    error_message = "An explicit trusted HTTPS JWKS endpoint is required."
  }
}
variable "alarm_topic_arn" {
  type        = string
  description = "Existing SNS topic with confirmed operational responders and a tested delivery path."
  validation {
    condition     = can(regex("^arn:[^:]+:sns:[^:]+:[0-9]+:", var.alarm_topic_arn))
    error_message = "Supply the approved operational notification topic ARN."
  }
}
