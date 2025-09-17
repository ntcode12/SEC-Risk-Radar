# Glue IAM Role
resource "aws_iam_role" "glue_role" {
  name = "risk-radar-glue-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "glue.amazonaws.com"
        }
      }
    ]
  })
}

# Glue service role policy
resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

# S3 access policy for Glue
resource "aws_iam_role_policy" "glue_s3" {
  name = "risk-radar-glue-s3-${var.environment}"
  role = aws_iam_role.glue_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:ListBucket"
        ]
        Resource = [
          "arn:aws:s3:::${var.s3_bucket_name}",
          "arn:aws:s3:::${var.s3_bucket_name}/*"
        ]
      }
    ]
  })
}

# Glue Database
resource "aws_glue_catalog_database" "main" {
  name = "risk_radar_${var.environment}"
  description = "Risk Radar Glue Catalog Database"
}

# Glue Crawler
resource "aws_glue_crawler" "raw_data" {
  name          = "risk-radar-raw-crawler-${var.environment}"
  database_name = aws_glue_catalog_database.main.name
  role          = aws_iam_role.glue_role.arn

  s3_target {
    path = "s3://${var.s3_bucket_name}/raw/"
  }

  schema_change_policy {
    delete_behavior = "LOG"
    update_behavior = "UPDATE_IN_DATABASE"
  }

  configuration = jsonencode({
    Version = 1.0
    CrawlerOutput = {
      Partitions = { AddOrUpdateBehavior = "InheritFromTable" }
      Tables = { AddOrUpdateBehavior = "MergeNewColumns" }
    }
  })
}

# Glue Job for ETL processing
resource "aws_glue_job" "etl_job" {
  name     = "risk-radar-etl-${var.environment}"
  role_arn = aws_iam_role.glue_role.arn

  command {
    script_location = "s3://${var.s3_bucket_name}/glue/scripts/etl_job.py"
    python_version  = "3"
  }

  default_arguments = {
    "--job-language" = "python"
    "--job-bookmark-option" = "job-bookmark-enable"
    "--enable-continuous-cloudwatch-log" = "true"
    "--enable-metrics" = "true"
    "--additional-python-modules" = "psycopg2-binary==2.9.5"
    "--s3_bucket" = var.s3_bucket_name
    "--database_name" = aws_glue_catalog_database.main.name
  }

  execution_property {
    max_concurrent_runs = 1
  }

  max_retries = 2
  timeout     = 2880

  glue_version = "4.0"

  tags = {
    Name = "risk-radar-etl-${var.environment}"
  }
}

# Glue Python Shell job for boilerplate n-grams
resource "aws_glue_job" "boilerplate_job" {
  name     = "risk-radar-boilerplate-${var.environment}"
  role_arn = aws_iam_role.glue_role.arn

  command {
    name            = "glueetl"
    script_location = "s3://${var.s3_bucket_name}/glue/scripts/boilerplate_ngrams.py"
    python_version  = "3"
  }

  default_arguments = {
    "--job-language"                     = "python"
    "--enable-continuous-cloudwatch-log" = "true"
    "--enable-metrics"                   = "true"
    "--TempDir"                          = "s3://${var.s3_bucket_name}/glue/temp/"
    "--years"                            = "5"
    "--top-k"                            = "5000"
  }

  max_retries = 1
  timeout     = 60

  glue_version = "4.0"

  tags = {
    Name = "risk-radar-boilerplate-${var.environment}"
  }
}

# Daily schedule trigger for boilerplate job
resource "aws_glue_trigger" "boilerplate_daily" {
  name     = "risk-radar-boilerplate-daily-${var.environment}"
  type     = "SCHEDULED"
  schedule = "cron(0 6 * * ? *)" # 06:00 UTC daily
  enabled  = true

  actions {
    job_name = aws_glue_job.boilerplate_job.name
  }
}

# Glue Trigger to run ETL job after crawler
resource "aws_glue_trigger" "etl_trigger" {
  name     = "risk-radar-etl-trigger-${var.environment}"
  type     = "CONDITIONAL"
  enabled  = true

  actions {
    job_name = aws_glue_job.etl_job.name
  }

  predicate {
    conditions {
      job_name = aws_glue_crawler.raw_data.name
      state    = "SUCCEEDED"
    }
  }
}

# S3 bucket for Glue scripts
resource "aws_s3_object" "etl_script" {
  bucket = var.s3_bucket_name
  key    = "glue/scripts/etl_job.py"
  source = "${path.module}/scripts/etl_job.py"
  etag   = filemd5("${path.module}/scripts/etl_job.py")
} 

# Upload boilerplate script
resource "aws_s3_object" "boilerplate_script" {
  bucket = var.s3_bucket_name
  key    = "glue/scripts/boilerplate_ngrams.py"
  source = "${path.module}/scripts/boilerplate_ngrams.py"
  etag   = filemd5("${path.module}/scripts/boilerplate_ngrams.py")
}