# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is the **10-K Risk Radar** - an AI-powered RAG (Retrieval-Augmented Generation) system that analyzes SEC 10-K filings to identify and search risk factors. The system includes both a traditional RAG implementation and an advanced **Agentic RAG** system with memory, tools, and self-healing capabilities.

## Key Architecture Components

### Data Pipeline
- **SEC Data Ingestion**: AWS Lambda functions fetch 10-K filings from SEC EDGAR API
- **ETL Processing**: AWS Glue jobs extract and clean risk factors from HTML filings
- **Storage**: Raw data in S3, structured data in PostgreSQL, vectors in Milvus
- **Embedding Generation**: OpenAI text-embedding-ada-002 for semantic search

### API Layer
- **FastAPI**: Main API (`api/main.py`) with traditional RAG endpoints
- **Agentic RAG**: Enhanced system (`agentic_rag/`) with memory and self-healing
- **Database**: PostgreSQL with partitioned tables optimized for time-series queries
- **Vector Store**: Milvus for high-performance semantic similarity search

### Infrastructure
- **Terraform**: Complete Infrastructure as Code in `terraform/` directory
- **AWS Services**: EC2 (Red Hat), RDS, S3, Lambda, Glue, SSM Parameter Store
- **Containerization**: Docker support for local development

## Development Commands

### Infrastructure Management
```bash
make infra-up          # Deploy complete AWS infrastructure
make infra-down        # Destroy infrastructure 
make infra-plan        # Show terraform plan
```

### Development Environment
```bash
make install           # Install Python dependencies
make dev-setup         # Setup local Docker services (PostgreSQL + Milvus)
make api-start         # Start FastAPI server (uvicorn on port 8000)
make api-stop          # Stop FastAPI server
```

### Data Pipeline
```bash
make ingest           # Trigger SEC data ingestion Lambda
make etl              # Start Glue ETL job
make embeddings       # Generate vector embeddings
make setup-all        # Complete system setup (Milvus + data + embeddings)
```

### Testing
```bash
make test             # Run integration tests with pytest
make test-local       # Run tests with local Docker services
make demo-query       # Run example queries against API
make perf-test        # Performance testing with concurrent queries
python test_agentic_rag.py  # Test agentic RAG components
```

### System Administration
```bash
make status           # Check infrastructure and API health
make logs             # View system logs
make monitor          # Resource usage dashboard
make clean            # Clean temporary files
```

## Code Structure

### Traditional RAG (`api/main.py`)
- FastAPI endpoints: `/query`, `/health`, `/stats`, `/companies`
- Vector search via Milvus with OpenAI embeddings
- PostgreSQL metadata retrieval and response generation
- Integrated with existing infrastructure

### Agentic RAG (`agentic_rag/`)
- **`agents.py`**: Main AgenticRAG class with memory management, tool orchestration
- **`reflection_agent.py`**: Self-healing reasoning and quality assessment
- **`api_integration.py`**: FastAPI integration with endpoints `/agentic/query`, `/agentic/insights`
- **Memory**: SQLite-based short/long-term memory with conversation continuity
- **Tools**: Vector search, database queries, web search with dynamic selection
- **Self-Healing**: Automatic quality assessment and query reformulation

### Infrastructure (`terraform/`)
- **Modular structure**: VPC, RDS, S3, Lambda, Glue, EC2 modules
- **Environment support**: Dev/staging/prod with SSM Parameter Store
- **Security**: IAM roles, VPC security groups, encrypted storage

### Data Schema (`database/schema.sql`)
- **Partitioned tables**: Filings partitioned by year for performance
- **Optimized indexes**: GIN indexes for array searches, B-tree for common queries
- **Risk categorization**: Automated topic classification in risk_topics arrays

## Key Configuration

### Environment Variables
The system uses AWS SSM Parameter Store for secure configuration:
- `/risk-radar/{env}/openai-api-key`
- `/risk-radar/{env}/rds-endpoint`
- `/risk-radar/{env}/milvus-host`

### Database Connections
- PostgreSQL: Production via RDS, local via Docker (port 5432)
- Milvus: Production on EC2, local via Docker (port 19530)
- Connection pooling and retry logic implemented

### OpenAI Integration
- Embeddings: `text-embedding-ada-002` model
- Text generation: `gpt-3.5-turbo` for responses, `gpt-4` for reflection
- Rate limiting and error handling implemented

## Testing Strategy

### Unit Tests
- Individual component testing for agents, tools, memory management
- Mock external dependencies (OpenAI, databases)

### Integration Tests
- End-to-end RAG pipeline testing
- Database and vector store integration
- API endpoint validation

### Performance Tests
- Concurrent query handling
- Vector search performance
- Memory usage optimization

## Deployment Considerations

### Local Development
1. Use `make dev-setup` for Docker-based local services
2. Set `OPENAI_API_KEY` environment variable
3. Local services: PostgreSQL (5432), Milvus (19530), API (8000)

### AWS Deployment
1. Terraform manages complete infrastructure
2. Lambda functions require dependency packaging
3. RDS requires VPC security group configuration
4. SSM Parameter Store holds secrets

### Data Pipeline Dependencies
- SEC API rate limiting (10 requests/second)
- OpenAI API rate limits for embeddings
- Milvus collection must exist before indexing
- PostgreSQL schema must be applied before ETL

## Security Notes

- Never commit API keys or secrets to repository
- Use SSM Parameter Store for production secrets
- Lambda functions use IAM roles, not access keys
- RDS uses encrypted storage and private subnets
- All data transmission uses TLS/SSL encryption

## Performance Optimization

### Vector Search
- Milvus uses IVF_FLAT indexing for optimal similarity search
- Index parameters tuned for 1536-dimensional OpenAI embeddings
- Collection sharding for horizontal scaling

### Database Queries
- Partitioned tables by filing year reduce query time
- GIN indexes on array fields (risk_topics)
- Connection pooling prevents connection exhaustion

### API Response Times
- Sub-second response goals for typical queries
- Async processing for non-blocking operations
- Memory caching for frequent queries