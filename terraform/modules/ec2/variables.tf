variable "environment" {
  description = "Environment name"
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
}

variable "key_name" {
  description = "EC2 key pair name"
  type        = string
}

variable "ami_id" {
  description = "AMI ID for Red Hat"
  type        = string
  default     = ""
}

variable "subnet_id" {
  description = "Subnet ID for EC2"
  type        = string
}

variable "security_groups" {
  description = "Security group IDs for EC2"
  type        = list(string)
} 