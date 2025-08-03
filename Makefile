# 10-K Risk Radar Makefile
# Provides easy commands for building, testing, and deploying the system

.PHONY: help install test deploy clean infra-up infra-down api-start api-stop

# Default target
help:
	@echo "10-K Risk Radar - Available Commands:"
	@echo ""
	@echo "Infrastructure:"
	@echo "  infra-up     - Deploy infrastructure with Terraform"
	@echo "  infra-down   - Destroy infrastructure"
	@echo "  infra-plan   - Show Terraform plan"
	@echo ""
	@echo "Development:"
	@echo "  install      - Install Python dependencies"
	@echo "  test         - Run integration tests"
	@echo "  test-local   - Run tests with local services"
	@echo ""
	@echo "API:"
	@echo "  api-start    - Start FastAPI server"
	@echo "  api-stop     - Stop FastAPI server"
	@echo ""
	@echo "Data Pipeline:"
	@echo "  ingest       - Run SEC data ingestion"
	@echo "  etl          - Run ETL processing"
	@echo "  embeddings   - Generate embeddings"
	@echo ""
	@echo "Setup:"
	@echo "  setup-milvus     - Create Milvus collection and index"
	@echo "  setup-data       - Ingest sample data"
	@echo "  setup-embeddings - Generate embeddings"
	@echo "  setup-all        - Complete system setup"
	@echo "  demo             - Run system demonstration"
	@echo ""
	@echo "Utilities:"
	@echo "  clean        - Clean up temporary files"
	@echo "  logs         - View system logs"
	@echo "  status       - Check system status"

# Install dependencies
install:
	@echo "Installing Python dependencies..."
	pip install -r requirements.txt
	@echo "Installing Terraform dependencies..."
	cd terraform && terraform init

# Infrastructure management
infra-up:
	@echo "Deploying infrastructure..."
	cd terraform && terraform apply -auto-approve
	@echo "Infrastructure deployed successfully!"

infra-down:
	@echo "Destroying infrastructure..."
	cd terraform && terraform destroy -auto-approve
	@echo "Infrastructure destroyed!"

infra-plan:
	@echo "Showing Terraform plan..."
	cd terraform && terraform plan

# Testing
test:
	@echo "Running integration tests..."
	pytest tests/ -v --tb=short

test-local:
	@echo "Setting up local test environment..."
	docker-compose -f docker-compose.test.yml up -d
	@echo "Running tests with local services..."
	pytest tests/ -v --tb=short
	@echo "Cleaning up local test environment..."
	docker-compose -f docker-compose.test.yml down

# API management
api-start:
	@echo "Starting FastAPI server..."
	cd api && python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload

api-stop:
	@echo "Stopping FastAPI server..."
	pkill -f "uvicorn main:app"

# Data pipeline
ingest:
	@echo "Running SEC data ingestion..."
	aws lambda invoke --function-name risk-radar-sec-ingestion-dev response.json
	@echo "Ingestion completed!"

etl:
	@echo "Running ETL processing..."
	aws glue start-job-run --job-name risk-radar-etl-dev
	@echo "ETL job started!"

embeddings:
	@echo "Generating embeddings..."
	aws lambda invoke --function-name risk-radar-embedding-dev response.json
	@echo "Embedding generation completed!"

# Utilities
clean:
	@echo "Cleaning up temporary files..."
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type f -name "*.log" -delete
	find . -type f -name "response.json" -delete
	@echo "Cleanup completed!"

logs:
	@echo "Viewing system logs..."
	@echo "=== FastAPI Logs ==="
	tail -f /opt/risk-radar/logs/api.log 2>/dev/null || echo "No API logs found"
	@echo "=== Lambda Logs ==="
	aws logs tail /aws/lambda/risk-radar-sec-ingestion-dev --follow 2>/dev/null || echo "No Lambda logs found"

status:
	@echo "Checking system status..."
	@echo "=== Infrastructure Status ==="
	cd terraform && terraform show -json | jq -r '.values.outputs.api_endpoint.value' 2>/dev/null || echo "Infrastructure not deployed"
	@echo "=== API Health ==="
	curl -s http://localhost:8000/health 2>/dev/null | jq . || echo "API not running"
	@echo "=== Database Status ==="
	psql -h localhost -U postgres -d risk_radar -c "SELECT COUNT(*) FROM filings;" 2>/dev/null || echo "Database not accessible"

# Development helpers
dev-setup:
	@echo "Setting up development environment..."
	@echo "1. Installing dependencies..."
	$(MAKE) install
	@echo "2. Setting up local database..."
	docker-compose -f docker-compose.dev.yml up -d postgres
	@echo "3. Setting up local Milvus..."
	docker-compose -f docker-compose.dev.yml up -d milvus
	@echo "4. Running database migrations..."
	psql -h localhost -U postgres -d risk_radar -f database/schema.sql
	@echo "Development environment ready!"

dev-clean:
	@echo "Cleaning development environment..."
	docker-compose -f docker-compose.dev.yml down -v
	$(MAKE) clean

# Demo commands
demo-query:
	@echo "Running demo queries..."
	@echo "Query 1: Cybersecurity risks in tech companies"
	curl -X POST http://localhost:8000/query \
		-H "Content-Type: application/json" \
		-d '{"query": "Show me new cybersecurity risks in large-cap tech this quarter", "max_results": 5}'
	@echo ""
	@echo "Query 2: Supply chain risks in semiconductor firms"
	curl -X POST http://localhost:8000/query \
		-H "Content-Type: application/json" \
		-d '{"query": "Any new supply-chain risks in semiconductor firms filed last week?", "max_results": 5}'

# Performance testing
perf-test:
	@echo "Running performance tests..."
	@echo "Testing query response time..."
	time curl -X POST http://localhost:8000/query \
		-H "Content-Type: application/json" \
		-d '{"query": "cybersecurity risks", "max_results": 10}' > /dev/null
	@echo "Testing concurrent queries..."
	seq 1 10 | xargs -I {} -P 5 curl -X POST http://localhost:8000/query \
		-H "Content-Type: application/json" \
		-d '{"query": "regulatory risks", "max_results": 5}' > /dev/null

# Documentation
docs:
	@echo "Generating documentation..."
	@echo "=== API Documentation ==="
	curl -s http://localhost:8000/docs 2>/dev/null && echo "API docs available at http://localhost:8000/docs" || echo "API not running"
	@echo "=== System Architecture ==="
	@echo "SEC API → Lambda → S3 (raw) → Glue/Spark → S3 (curated) → Lambda → Milvus → FastAPI"
	@echo "                                    ↓"
	@echo "                                Postgres (metadata)"

# Monitoring
monitor:
	@echo "System monitoring dashboard..."
	@echo "=== Resource Usage ==="
	df -h | grep -E "(Filesystem|/dev)"
	@echo "=== Memory Usage ==="
	free -h
	@echo "=== CPU Usage ==="
	top -bn1 | grep "Cpu(s)"
	@echo "=== Database Connections ==="
	psql -h localhost -U postgres -d risk_radar -c "SELECT count(*) FROM pg_stat_activity;" 2>/dev/null || echo "Database not accessible"

# Setup scripts
setup-milvus:
	@echo "Setting up Milvus collection and index..."
	python scripts/create_milvus_collection.py
	python scripts/create_milvus_index.py

setup-data:
	@echo "Ingesting sample data..."
	python scripts/ingest_data.py

setup-embeddings:
	@echo "Generating embeddings..."
	python scripts/generate_embeddings.py

# Full setup
setup-all: setup-milvus setup-data setup-embeddings
	@echo "✅ Complete system setup finished!"

# Run demo
demo:
	@echo "Running system demo..."
	python scripts/demo.py 