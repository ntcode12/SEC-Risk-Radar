output "openai_api_key_parameter" {
  description = "OpenAI API key parameter name"
  value       = aws_ssm_parameter.openai_api_key.name
}

output "db_password_parameter" {
  description = "Database password parameter name"
  value       = aws_ssm_parameter.db_password.name
}

output "db_username_parameter" {
  description = "Database username parameter name"
  value       = aws_ssm_parameter.db_username.name
}

output "rds_endpoint_parameter" {
  description = "RDS endpoint parameter name"
  value       = aws_ssm_parameter.rds_endpoint.name
}

output "s3_bucket_parameter" {
  description = "S3 bucket parameter name"
  value       = aws_ssm_parameter.s3_bucket.name
}

output "milvus_host_parameter" {
  description = "Milvus host parameter name"
  value       = aws_ssm_parameter.milvus_host.name
}

output "milvus_port_parameter" {
  description = "Milvus port parameter name"
  value       = aws_ssm_parameter.milvus_port.name
} 