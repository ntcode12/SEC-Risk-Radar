terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  
  backend "s3" {
    bucket = "10k-risk-radar-terraform-state-032968994565"
    key    = "terraform.tfstate"
    region = "us-east-1"
  }
}

provider "aws" {
  region = var.aws_region
  
  default_tags {
    tags = {
      Project     = "10k-risk-radar"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

# VPC and Networking
module "vpc" {
  source = "./modules/vpc"
  
  environment = var.environment
  vpc_cidr    = var.vpc_cidr
  azs         = var.availability_zones
}

# S3 Buckets
module "s3" {
  source = "./modules/s3"
  
  environment = var.environment
  bucket_name = "10k-risk-radar-${var.environment}"
}

# RDS PostgreSQL
module "rds" {
  source = "./modules/rds"
  
  environment     = var.environment
  vpc_id          = module.vpc.vpc_id
  subnet_ids      = module.vpc.private_subnet_ids
  security_groups = [module.vpc.rds_security_group_id]
  
  db_name     = "risk_radar"
  db_username = var.db_username
  db_password = var.db_password
  db_instance_class = var.db_instance_class
}

# EC2 Instance for FastAPI and Milvus
module "ec2" {
  source = "./modules/ec2"
  
  environment     = var.environment
  subnet_id       = module.vpc.public_subnet_ids[0]
  security_groups = [module.vpc.ec2_security_group_id]
  
  instance_type = var.ec2_instance_type
  key_name      = var.key_name
  ami_id        = var.redhat_ami_id
}

# Lambda Functions
module "lambda" {
  source = "./modules/lambda"
  
  environment = var.environment
  vpc_id      = module.vpc.vpc_id
  subnet_ids  = module.vpc.private_subnet_ids
  security_group_ids = [module.vpc.lambda_security_group_id]
  
  s3_bucket_name = module.s3.bucket_name
  rds_endpoint   = module.rds.endpoint
}

# SSM Parameter Store
module "ssm" {
  source = "./modules/ssm"
  
  environment     = var.environment
  openai_api_key  = var.openai_api_key
  sec_api_key     = var.sec_api_key
  db_password     = var.db_password
  db_username     = var.db_username
  rds_endpoint    = module.rds.endpoint
  s3_bucket_name  = module.s3.bucket_name
  milvus_host     = var.milvus_host
  milvus_port     = var.milvus_port
}

# Glue Job
module "glue" {
  source = "./modules/glue"
  
  environment = var.environment
  s3_bucket_name = module.s3.bucket_name
}

# Outputs
output "vpc_id" {
  description = "VPC ID"
  value       = module.vpc.vpc_id
}

output "ec2_public_ip" {
  description = "EC2 instance public IP"
  value       = module.ec2.public_ip
}

output "rds_endpoint" {
  description = "RDS endpoint"
  value       = module.rds.endpoint
}

output "s3_bucket_name" {
  description = "S3 bucket name"
  value       = module.s3.bucket_name
}

output "api_endpoint" {
  description = "FastAPI endpoint"
  value       = "http://${module.ec2.public_ip}:8000"
} 