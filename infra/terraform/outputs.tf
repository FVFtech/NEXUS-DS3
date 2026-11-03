output "vpc_id" { value = aws_vpc.main.id }
output "alb_dns_name" { value = aws_lb.app.dns_name }
output "evidence_bucket" { value = aws_s3_bucket.evidence.bucket }
output "db_endpoint" { value = aws_db_instance.postgres.address }
output "db_master_secret_arn" {
  description = "Owner/migration access only; never give this secret to the application."
  value       = aws_db_instance.postgres.master_user_secret[0].secret_arn
}
output "ecs_cluster_name" { value = aws_ecs_cluster.app.name }
output "kms_app_key_arn" { value = aws_kms_key.app.arn }
