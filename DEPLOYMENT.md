# 10-K Risk Radar - Deployment Guide

This guide will walk you through deploying the complete 10-K Risk Radar system, from infrastructure setup to running the application.

## Prerequisites

### Required Software
- **Terraform** (>= 1.0)
- **AWS CLI** (configured with appropriate credentials)
- **Python** (3.9+)
- **Docker** (for local development)
- **PostgreSQL** (for local development)

### Required AWS Services
- AWS Account with appropriate permissions
- S3 bucket for Terraform state (create manually first)
- IAM permissions for: EC2, RDS, Lambda, Glue, S3, VPC, IAM

### Required API Keys
- **OpenAI API Key** (for embeddings and text generation)
- **SEC API Access** (free, but requires registration)

## Quick Start (4-Day Sprint)

### Day 1: Infrastructure Setup

1. **Clone and Setup**
   ```bash
   git clone <repository>
   cd integration_project
   ```

2. **Configure Terraform Backend**
   ```bash
   # Create S3 bucket for Terraform state (replace with your bucket name)
   aws s3 mb s3://10k-risk-radar-terraform-state
   
   # Enable versioning
   aws s3api put-bucket-versioning \
     --bucket 10k-risk-radar-terraform-state \
     --versioning-configuration Status=Enabled
   ```

3. **Set Environment Variables**
   ```bash
   export TF_VAR_db_password="your-secure-password"
   export TF_VAR_openai_api_key="your-openai-api-key"
   ```

4. **Deploy Infrastructure**
   ```bash
   make infra-up
   ```

5. **Verify Deployment**
   ```bash
   make status
   ```

### Day 2: Data Ingestion Setup

1. **Configure SEC API Access**
   ```bash
   # Update the User-Agent in sec_ingestion.py with your email
   # Line 89: 'User-Agent': 'Risk Radar Bot (your-email@domain.com)'
   ```

2. **Test Data Ingestion**
   ```bash
   make ingest
   ```

3. **Verify S3 Data**
   ```bash
   aws s3 ls s3://10k-risk-radar-dev/raw/ --recursive
   ```

### Day 3: ETL and Testing

1. **Run ETL Processing**
   ```bash
   make etl
   ```

2. **Run Integration Tests**
   ```bash
   make test
   ```

3. **Verify Curated Data**
   ```bash
   aws s3 ls s3://10k-risk-radar-dev/curated/ --recursive
   ```

### Day 4: RAG and API

1. **Generate Embeddings**
   ```bash
   make embeddings
   ```

2. **Start API Server**
   ```bash
   make api-start
   ```

3. **Test the System**
   ```bash
   make demo-query
   ```

4. **Open Web Interface**
   ```bash
   # Open web/index.html in your browser
   # Or serve it with a simple HTTP server
   python -m http.server 8080
   ```

## Detailed Configuration

### Environment Variables

Create a `.env` file in the root directory:

```bash
# AWS Configuration
AWS_REGION=us-east-1
AWS_PROFILE=default

# Database Configuration
DB_USERNAME=risk_radar_admin
DB_PASSWORD=your-secure-password
RDS_ENDPOINT=your-rds-endpoint

# OpenAI Configuration
OPENAI_API_KEY=your-openai-api-key

# Milvus Configuration
MILVUS_HOST=localhost
MILVUS_PORT=19530

# S3 Configuration
S3_BUCKET=10k-risk-radar-dev

# Environment
ENVIRONMENT=dev
```

### Database Setup

1. **Connect to RDS**
   ```bash
   psql -h <rds-endpoint> -U risk_radar_admin -d risk_radar
   ```

2. **Run Schema Migration**
   ```bash
   psql -h <rds-endpoint> -U risk_radar_admin -d risk_radar -f database/schema.sql
   ```

3. **Verify Tables**
   ```sql
   \dt
   SELECT COUNT(*) FROM filings;
   ```

### Lambda Function Configuration

1. **Update Lambda Environment Variables**
   ```bash
   aws lambda update-function-configuration \
     --function-name risk-radar-sec-ingestion-dev \
     --environment Variables='{S3_BUCKET=10k-risk-radar-dev,ENVIRONMENT=dev}'
   
   aws lambda update-function-configuration \
     --function-name risk-radar-embedding-dev \
     --environment Variables='{S3_BUCKET=10k-risk-radar-dev,RDS_ENDPOINT=<rds-endpoint>,OPENAI_API_KEY=<your-key>}'
   ```

2. **Test Lambda Functions**
   ```bash
   aws lambda invoke --function-name risk-radar-sec-ingestion-dev response.json
   cat response.json
   ```

### Glue Job Configuration

1. **Upload ETL Script**
   ```bash
   aws s3 cp terraform/modules/glue/scripts/etl_job.py s3://10k-risk-radar-dev/glue/scripts/
   ```

2. **Run Glue Crawler**
   ```bash
   aws glue start-crawler --name risk-radar-raw-crawler-dev
   ```

3. **Monitor Job Status**
   ```bash
   aws glue get-job-runs --job-name risk-radar-etl-dev
   ```

## Local Development Setup

### Option 1: Docker Compose (Recommended)

1. **Create docker-compose.dev.yml**
   ```yaml
   version: '3.8'
   services:
     postgres:
       image: postgres:14
       environment:
         POSTGRES_DB: risk_radar
         POSTGRES_USER: postgres
         POSTGRES_PASSWORD: password
       ports:
         - "5432:5432"
       volumes:
         - postgres_data:/var/lib/postgresql/data
   
     milvus:
       image: milvusdb/milvus:v2.3.3
       command: ["milvus", "run", "standalone"]
       ports:
         - "19530:19530"
       volumes:
         - milvus_data:/var/lib/milvus
   
   volumes:
     postgres_data:
     milvus_data:
   ```

2. **Start Local Services**
   ```bash
   make dev-setup
   ```

3. **Run Local API**
   ```bash
   cd api
   python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

### Option 2: Manual Setup

1. **Install PostgreSQL**
   ```bash
   # Ubuntu/Debian
   sudo apt-get install postgresql postgresql-contrib
   
   # macOS
   brew install postgresql
   ```

2. **Setup Database**
   ```bash
   createdb risk_radar
   psql -d risk_radar -f database/schema.sql
   ```

3. **Install Milvus**
   ```bash
   # Using Docker
   docker run -d --name milvus-standalone \
     -p 19530:19530 \
     -v milvus_data:/var/lib/milvus \
     milvusdb/milvus:v2.3.3
   ```

## Testing

### Unit Tests
```bash
pytest tests/ -v -k "not integration"
```

### Integration Tests
```bash
pytest tests/ -v -k "integration"
```

### End-to-End Tests
```bash
make test
```

### Performance Tests
```bash
make perf-test
```

## Monitoring and Logging

### CloudWatch Logs
```bash
# View Lambda logs
aws logs tail /aws/lambda/risk-radar-sec-ingestion-dev --follow

# View Glue logs
aws logs tail /aws-glue/jobs/logs-v2 --follow
```

### Application Logs
```bash
# View API logs
tail -f /opt/risk-radar/logs/api.log

# View system logs
make logs
```

### Health Checks
```bash
# Check API health
curl http://localhost:8000/health

# Check system status
make status
```

## Troubleshooting

### Common Issues

1. **Terraform State Lock**
   ```bash
   # If Terraform gets stuck
   aws dynamodb delete-item \
     --table-name terraform-state-lock \
     --key '{"LockID": {"S": "10k-risk-radar-terraform-state"}}'
   ```

2. **Lambda Timeout**
   - Increase timeout in Lambda configuration
   - Check CloudWatch logs for errors
   - Verify VPC configuration

3. **Database Connection Issues**
   - Verify security group rules
   - Check RDS endpoint
   - Ensure database is accessible from Lambda

4. **Milvus Connection Issues**
   - Verify Milvus is running: `docker ps | grep milvus`
   - Check port 19530 is open
   - Restart Milvus container if needed

### Debug Commands

```bash
# Check infrastructure status
terraform show

# Check Lambda function status
aws lambda get-function --function-name risk-radar-sec-ingestion-dev

# Check RDS status
aws rds describe-db-instances --db-instance-identifier risk-radar-db-dev

# Check S3 bucket contents
aws s3 ls s3://10k-risk-radar-dev/ --recursive

# Test database connection
psql -h <rds-endpoint> -U risk_radar_admin -d risk_radar -c "SELECT version();"
```

## Production Deployment

### Security Considerations

1. **IAM Roles and Policies**
   - Use least privilege principle
   - Rotate access keys regularly
   - Enable CloudTrail logging

2. **Network Security**
   - Use private subnets for databases
   - Configure security groups properly
   - Enable VPC Flow Logs

3. **Data Encryption**
   - Enable RDS encryption at rest
   - Use S3 server-side encryption
   - Encrypt Lambda environment variables

### Scaling Considerations

1. **Database Scaling**
   - Use RDS Multi-AZ for high availability
   - Consider read replicas for heavy query loads
   - Implement connection pooling

2. **Lambda Scaling**
   - Configure provisioned concurrency for critical functions
   - Monitor memory usage and adjust accordingly
   - Use reserved concurrency to prevent throttling

3. **API Scaling**
   - Use Application Load Balancer
   - Implement auto-scaling groups
   - Consider using API Gateway

### Backup and Recovery

1. **Database Backups**
   ```bash
   # Enable automated backups
   aws rds modify-db-instance \
     --db-instance-identifier risk-radar-db-prod \
     --backup-retention-period 7
   ```

2. **S3 Data Protection**
   ```bash
   # Enable versioning
   aws s3api put-bucket-versioning \
     --bucket 10k-risk-radar-prod \
     --versioning-configuration Status=Enabled
   ```

3. **Disaster Recovery**
   - Document recovery procedures
   - Test backup restoration
   - Maintain runbooks

## Cost Optimization

### AWS Cost Management

1. **Resource Tagging**
   ```bash
   # Tag resources for cost allocation
   aws ec2 create-tags --resources i-1234567890abcdef0 \
     --tags Key=Project,Value=risk-radar Key=Environment,Value=dev
   ```

2. **Reserved Instances**
   - Purchase RDS reserved instances for production
   - Use Savings Plans for Lambda

3. **S3 Lifecycle Policies**
   - Move old data to cheaper storage classes
   - Delete unnecessary data automatically

### Monitoring Costs

```bash
# Check current costs
aws ce get-cost-and-usage \
  --time-period Start=2024-01-01,End=2024-01-31 \
  --granularity MONTHLY \
  --metrics BlendedCost

# Set up billing alerts
aws cloudwatch put-metric-alarm \
  --alarm-name "MonthlyCostAlert" \
  --alarm-description "Alert when monthly cost exceeds $100" \
  --metric-name EstimatedCharges \
  --namespace AWS/Billing \
  --statistic Maximum \
  --period 86400 \
  --threshold 100 \
  --comparison-operator GreaterThanThreshold
```

## Support and Maintenance

### Regular Maintenance Tasks

1. **Weekly**
   - Review CloudWatch logs
   - Check system health
   - Monitor costs

2. **Monthly**
   - Update dependencies
   - Review security patches
   - Analyze performance metrics

3. **Quarterly**
   - Review and update documentation
   - Test disaster recovery procedures
   - Update compliance requirements

### Getting Help

- Check the troubleshooting section above
- Review CloudWatch logs for errors
- Consult AWS documentation
- Open issues in the project repository

## Conclusion

The 10-K Risk Radar system is now fully deployed and ready for use! The system provides:

- **Automated SEC data ingestion** from 10-K filings
- **Intelligent risk factor extraction** and categorization
- **Vector-based semantic search** using Milvus
- **Natural language querying** with OpenAI integration
- **Scalable infrastructure** built on AWS
- **Comprehensive testing** and monitoring

You can now query the system using natural language to discover emerging risks in SEC filings before they become widely known. 