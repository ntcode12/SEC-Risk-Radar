resource "aws_db_subnet_group" "main" {
  name       = "risk-radar-db-subnet-group-${var.environment}"
  subnet_ids = var.subnet_ids

  tags = {
    Name = "risk-radar-db-subnet-group-${var.environment}"
  }
}

resource "aws_db_parameter_group" "main" {
  family = "postgres14"
  name   = "risk-radar-db-params-${var.environment}"

  parameter {
    name  = "log_connections"
    value = "1"
  }

  parameter {
    name  = "log_disconnections"
    value = "1"
  }

  parameter {
    name  = "log_min_duration_statement"
    value = "1000"
  }

  parameter {
    name  = "shared_preload_libraries"
    value = "pg_stat_statements"
  }
}

resource "aws_db_instance" "main" {
  identifier = "risk-radar-db-${var.environment}"

  engine         = "postgres"
  engine_version = "14.18"
  instance_class = var.db_instance_class

  allocated_storage     = 20
  max_allocated_storage = 100
  storage_type          = "gp2"
  storage_encrypted     = true

  db_name  = var.db_name
  username = var.db_username
  password = var.db_password

  vpc_security_group_ids = var.security_groups
  db_subnet_group_name   = aws_db_subnet_group.main.name
  parameter_group_name   = aws_db_parameter_group.main.name

  backup_retention_period = 7
  backup_window          = "03:00-04:00"
  maintenance_window     = "sun:04:00-sun:05:00"

  skip_final_snapshot = var.environment == "dev"
  final_snapshot_identifier = var.environment == "dev" ? null : "risk-radar-db-${var.environment}-final"

  deletion_protection = var.environment == "prod"

  tags = {
    Name = "risk-radar-db-${var.environment}"
  }
} 