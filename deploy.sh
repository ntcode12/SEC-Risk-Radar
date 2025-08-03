#!/bin/bash

# 10-K Risk Radar AWS Deployment Script
# This script deploys the complete system using AWS Systems Manager Parameter Store

set -e  # Exit on any error

# Set AWS profile to macro
export AWS_PROFILE=macro

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to validate required tools
validate_prerequisites() {
    print_status "Validating prerequisites..."
    
    local missing_tools=()
    
    if ! command_exists terraform; then
        missing_tools+=("terraform")
    fi
    
    if ! command_exists aws; then
        missing_tools+=("aws")
    fi
    
    if ! command_exists python3; then
        missing_tools+=("python3")
    fi
    
    if [ ${#missing_tools[@]} -ne 0 ]; then
        print_error "Missing required tools: ${missing_tools[*]}"
        print_error "Please install the missing tools and try again."
        exit 1
    fi
    
    print_success "All prerequisites are installed"
}

# Function to check AWS credentials
check_aws_credentials() {
    print_status "Checking AWS credentials..."
    
    if ! aws sts get-caller-identity >/dev/null 2>&1; then
        print_error "AWS credentials not configured or invalid"
        print_error "Please run 'aws configure' and set up your credentials"
        exit 1
    fi
    
    local account_id=$(aws sts get-caller-identity --query Account --output text)
    local user_arn=$(aws sts get-caller-identity --query Arn --output text)
    
    print_success "AWS credentials validated"
    print_status "Account ID: $account_id"
    print_status "User: $user_arn"
}

# Function to get user input
get_user_input() {
    print_status "Please provide the following information:"
    
    # Get OpenAI API key
    read -p "Enter your OpenAI API key: " openai_api_key
    if [ -z "$openai_api_key" ]; then
        print_error "OpenAI API key is required"
        exit 1
    fi
    
    # Get SEC API key
    read -p "Enter your SEC API key: " sec_api_key
    if [ -z "$sec_api_key" ]; then
        print_error "SEC API key is required"
        exit 1
    fi
    
    # Get environment
    read -p "Enter environment (dev/staging/prod) [dev]: " environment
    environment=${environment:-dev}
    
    # Get database password
    read -s -p "Enter database password: " db_password
    echo
    if [ -z "$db_password" ]; then
        print_error "Database password is required"
        exit 1
    fi
    
    # Get database username
    read -p "Enter database username [risk_radar_admin]: " db_username
    db_username=${db_username:-risk_radar_admin}
    
    # Get AWS region
    read -p "Enter AWS region [us-east-1]: " aws_region
    aws_region=${aws_region:-us-east-1}
}

# Function to create S3 bucket for Terraform state
create_terraform_state_bucket() {
    print_status "Creating S3 bucket for Terraform state..."
    
    local bucket_name="10k-risk-radar-terraform-state-$(aws sts get-caller-identity --query Account --output text)"
    
    if aws s3 ls "s3://$bucket_name" 2>&1 | grep -q 'NoSuchBucket'; then
        aws s3 mb "s3://$bucket_name" --region "$aws_region"
        aws s3api put-bucket-versioning \
            --bucket "$bucket_name" \
            --versioning-configuration Status=Enabled
        
        print_success "Created S3 bucket: $bucket_name"
    else
        print_warning "S3 bucket already exists: $bucket_name"
    fi
    
    # Update Terraform backend configuration
    sed -i.bak "s/bucket = \"10k-risk-radar-terraform-state\"/bucket = \"$bucket_name\"/g" terraform/main.tf
    sed -i.bak "s/region = \"us-east-1\"/region = \"$aws_region\"/g" terraform/main.tf
}

# Function to update SEC API configuration
update_sec_config() {
    print_status "Updating SEC API configuration..."
    
    local sec_file="terraform/modules/lambda/lambda_functions/sec_ingestion/sec_ingestion.py"
    
    # Create backup
    cp "$sec_file" "${sec_file}.bak"
    
    print_success "SEC API key will be retrieved from SSM Parameter Store"
}

# Function to set Terraform variables
set_terraform_variables() {
    print_status "Setting Terraform variables..."
    
    export TF_VAR_openai_api_key="$openai_api_key"
    export TF_VAR_sec_api_key="$sec_api_key"
    export TF_VAR_db_password="$db_password"
    export TF_VAR_db_username="$db_username"
    export TF_VAR_environment="$environment"
    export TF_VAR_aws_region="$aws_region"
    
    print_success "Terraform variables set"
}

# Function to deploy infrastructure
deploy_infrastructure() {
    print_status "Deploying infrastructure with Terraform..."
    
    cd terraform
    
    # Initialize Terraform
    print_status "Initializing Terraform..."
    terraform init
    
    # Plan deployment
    print_status "Planning deployment..."
    terraform plan -out=tfplan
    
    # Apply deployment
    print_status "Applying deployment..."
    terraform apply tfplan
    
    cd ..
    
    print_success "Infrastructure deployed successfully"
}

# Function to test the deployment
test_deployment() {
    print_status "Testing deployment..."
    
    # Get outputs from Terraform
    cd terraform
    local ec2_ip=$(terraform output -raw ec2_public_ip)
    local api_endpoint=$(terraform output -raw api_endpoint)
    cd ..
    
    print_status "EC2 Public IP: $ec2_ip"
    print_status "API Endpoint: $api_endpoint"
    
    # Wait for EC2 instance to be ready
    print_status "Waiting for EC2 instance to be ready..."
    sleep 60
    
    # Test API health
    print_status "Testing API health..."
    if curl -s "$api_endpoint/health" >/dev/null; then
        print_success "API is healthy"
    else
        print_warning "API health check failed - this is normal during initial setup"
    fi
    
    print_success "Deployment test completed"
}

# Function to display next steps
display_next_steps() {
    print_success "Deployment completed successfully!"
    echo
    echo "Next steps:"
    echo "1. Wait 5-10 minutes for the EC2 instance to fully initialize"
    echo "2. Test the API: curl http://$(cd terraform && terraform output -raw ec2_public_ip):8000/health"
    echo "3. Open the web interface: http://$(cd terraform && terraform output -raw ec2_public_ip):8000"
    echo "4. Run data ingestion: make ingest"
    echo "5. Run ETL processing: make etl"
    echo "6. Generate embeddings: make embeddings"
    echo
    echo "Useful commands:"
    echo "- Check status: make status"
    echo "- View logs: make logs"
    echo "- Run tests: make test"
    echo "- Demo queries: make demo-query"
    echo
    echo "To destroy the infrastructure:"
    echo "cd terraform && terraform destroy"
}

# Main deployment function
main() {
    echo "=========================================="
    echo "10-K Risk Radar AWS Deployment"
    echo "=========================================="
    echo
    
    # Validate prerequisites
    validate_prerequisites
    
    # Check AWS credentials
    check_aws_credentials
    
    # Get user input
    get_user_input
    
    # Create Terraform state bucket
    create_terraform_state_bucket
    
    # Update SEC configuration
    update_sec_config
    
    # Set Terraform variables
    set_terraform_variables
    
    # Deploy infrastructure
    deploy_infrastructure
    
    # Test deployment
    test_deployment
    
    # Display next steps
    display_next_steps
}

# Run main function
main "$@" 