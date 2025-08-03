variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment (dev, staging, prod)"
  type        = string
  default     = "dev"
  
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, staging, prod."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "Availability zones"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "db_username" {
  description = "Database username"
  type        = string
  default     = "risk_radar_admin"
  sensitive   = true
}

variable "db_password" {
  description = "Database password"
  type        = string
  sensitive   = true
}

variable "db_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t3.micro"
}

variable "ec2_instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t3.medium"
}

variable "key_name" {
  description = "EC2 key pair name"
  type        = string
  default     = "risk-radar-key"
}

variable "redhat_ami_id" {
  description = "Red Hat Enterprise Linux AMI ID"
  type        = string
  default     = "ami-0c02fb55956c7d316" # RHEL 9.2 in us-east-1
}

variable "openai_api_key" {
  description = "OpenAI API key for embeddings"
  type        = string
  sensitive   = true
}

variable "milvus_host" {
  description = "Milvus host"
  type        = string
  default     = "localhost"
}

variable "milvus_port" {
  description = "Milvus port"
  type        = number
  default     = 19530
}

variable "sec_api_key" {
  description = "SEC API key for accessing EDGAR data"
  type        = string
  sensitive   = true
} 