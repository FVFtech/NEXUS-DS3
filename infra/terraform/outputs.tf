output "vpc_id" { value = aws_vpc.main.id }
output "alb_dns_name" { value = aws_lb.app.dns_name }
output "evidence_bucket" { value = aws_s3_bucket.evidence.bucket }
output "db_endpoint" { value = aws_db_instance.postgres.address }
output "ecs_cluster_name" { value = aws_ecs_cluster.app.name }
