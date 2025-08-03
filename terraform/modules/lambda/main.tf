# Data sources for AWS region and account ID
data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

# IAM Role for Lambda
resource "aws_iam_role" "lambda_role" {
  name = "risk-radar-lambda-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

# Lambda execution policy
resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Lambda VPC policy
resource "aws_iam_role_policy_attachment" "lambda_vpc" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

# S3 access policy
resource "aws_iam_role_policy" "lambda_s3" {
  name = "risk-radar-lambda-s3-${var.environment}"
  role = aws_iam_role.lambda_role.id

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

# SSM Parameter Store access policy
resource "aws_iam_role_policy" "lambda_ssm" {
  name = "risk-radar-lambda-ssm-${var.environment}"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters",
          "ssm:GetParametersByPath"
        ]
        Resource = [
          "arn:aws:ssm:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:parameter/risk-radar/${var.environment}/*"
        ]
      }
    ]
  })
}

# Lambda function for SEC data ingestion
resource "aws_lambda_function" "sec_ingestion" {
  filename         = data.archive_file.sec_ingestion.output_path
  function_name    = "risk-radar-sec-ingestion-${var.environment}"
  role            = aws_iam_role.lambda_role.arn
  handler         = "sec_ingestion.lambda_handler"
  runtime         = "python3.9"
  timeout         = 300
  memory_size     = 512

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  environment {
    variables = {
      ENVIRONMENT = var.environment
    }
  }

  tags = {
    Name = "risk-radar-sec-ingestion-${var.environment}"
  }
}

# Lambda function for embedding generation
resource "aws_lambda_function" "embedding_generation" {
  filename         = data.archive_file.embedding_generation.output_path
  function_name    = "risk-radar-embedding-${var.environment}"
  role            = aws_iam_role.lambda_role.arn
  handler         = "embedding_generation.lambda_handler"
  runtime         = "python3.9"
  timeout         = 300
  memory_size     = 1024

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  environment {
    variables = {
      ENVIRONMENT = var.environment
    }
  }

  tags = {
    Name = "risk-radar-embedding-${var.environment}"
  }
}

# Archive files for Lambda functions
data "archive_file" "sec_ingestion" {
  type        = "zip"
  output_path = "${path.module}/sec_ingestion.zip"
  source_dir  = "${path.module}/lambda_functions/sec_ingestion"
}

data "archive_file" "embedding_generation" {
  type        = "zip"
  output_path = "${path.module}/embedding_generation.zip"
  source_dir  = "${path.module}/lambda_functions/embedding_generation"
}

# EventBridge rule to trigger SEC ingestion daily
resource "aws_cloudwatch_event_rule" "sec_ingestion_schedule" {
  name                = "risk-radar-sec-ingestion-schedule-${var.environment}"
  description         = "Trigger SEC ingestion daily"
  schedule_expression = "rate(1 day)"
}

resource "aws_cloudwatch_event_target" "sec_ingestion_target" {
  rule      = aws_cloudwatch_event_rule.sec_ingestion_schedule.name
  target_id = "SECIngestionTarget"
  arn       = aws_lambda_function.sec_ingestion.arn
}

resource "aws_lambda_permission" "sec_ingestion_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.sec_ingestion.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.sec_ingestion_schedule.arn
} 