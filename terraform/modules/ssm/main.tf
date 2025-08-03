# AWS Systems Manager Parameter Store for secure parameter management

# OpenAI API Key
resource "aws_ssm_parameter" "openai_api_key" {
  name        = "/risk-radar/${var.environment}/openai-api-key"
  description = "OpenAI API key for embeddings and text generation"
  type        = "SecureString"
  value       = var.openai_api_key
  
  tags = {
    Name = "risk-radar-openai-key-${var.environment}"
  }
}

# Database Password
resource "aws_ssm_parameter" "db_password" {
  name        = "/risk-radar/${var.environment}/db-password"
  description = "Database password for PostgreSQL"
  type        = "SecureString"
  value       = var.db_password
  
  tags = {
    Name = "risk-radar-db-password-${var.environment}"
  }
}

# Database Username
resource "aws_ssm_parameter" "db_username" {
  name        = "/risk-radar/${var.environment}/db-username"
  description = "Database username for PostgreSQL"
  type        = "String"
  value       = var.db_username
  
  tags = {
    Name = "risk-radar-db-username-${var.environment}"
  }
}

# RDS Endpoint
resource "aws_ssm_parameter" "rds_endpoint" {
  name        = "/risk-radar/${var.environment}/rds-endpoint"
  description = "RDS endpoint for PostgreSQL"
  type        = "String"
  value       = var.rds_endpoint
  
  tags = {
    Name = "risk-radar-rds-endpoint-${var.environment}"
  }
}

# S3 Bucket Name
resource "aws_ssm_parameter" "s3_bucket" {
  name        = "/risk-radar/${var.environment}/s3-bucket"
  description = "S3 bucket name for data storage"
  type        = "String"
  value       = var.s3_bucket_name
  
  tags = {
    Name = "risk-radar-s3-bucket-${var.environment}"
  }
}

# Milvus Configuration
resource "aws_ssm_parameter" "milvus_host" {
  name        = "/risk-radar/${var.environment}/milvus-host"
  description = "Milvus host for vector database"
  type        = "String"
  value       = var.milvus_host
  
  tags = {
    Name = "risk-radar-milvus-host-${var.environment}"
  }
}

resource "aws_ssm_parameter" "milvus_port" {
  name        = "/risk-radar/${var.environment}/milvus-port"
  description = "Milvus port for vector database"
  type        = "String"
  value       = var.milvus_port
  
  tags = {
    Name = "risk-radar-milvus-port-${var.environment}"
  }
}

# SEC API Key
resource "aws_ssm_parameter" "sec_api_key" {
  name        = "/risk-radar/${var.environment}/sec-api-key"
  description = "SEC API key for accessing EDGAR data"
  type        = "SecureString"
  value       = var.sec_api_key
  
  tags = {
    Name = "risk-radar-sec-api-key-${var.environment}"
  }
} 