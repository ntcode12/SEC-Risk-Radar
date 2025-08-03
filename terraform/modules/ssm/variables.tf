variable "environment" {
  description = "Environment name"
  type        = string
}

variable "openai_api_key" {
  description = "OpenAI API key"
  type        = string
  sensitive   = true
}

variable "db_password" {
  description = "Database password"
  type        = string
  sensitive   = true
}

variable "db_username" {
  description = "Database username"
  type        = string
}

variable "rds_endpoint" {
  description = "RDS endpoint"
  type        = string
}

variable "s3_bucket_name" {
  description = "S3 bucket name"
  type        = string
}

variable "milvus_host" {
  description = "Milvus host"
  type        = string
  default     = "localhost"
}

variable "milvus_port" {
  description = "Milvus port"
  type        = string
  default     = "19530"
}

variable "sec_api_key" {
  description = "SEC API key for accessing EDGAR data"
  type        = string
  sensitive   = true
} 