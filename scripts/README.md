# 🛠️ Scripts Directory

This directory contains utility scripts for setting up and managing the 10-K Risk Radar system.

## 📋 Script Overview

### **Setup Scripts (Run in Order)**

1. **`create_milvus_collection.py`** - Creates the vector database collection
   - Sets up the Milvus collection schema for embeddings
   - Defines fields for risk factor chunks and metadata
   - **Run first** before generating embeddings

2. **`create_milvus_index.py`** - Creates vector search index
   - Creates L2 distance index for fast similarity search
   - Optimizes vector search performance
   - **Run after** creating the collection

3. **`ingest_data.py`** - Populates database with sample data
   - Inserts sample companies and SEC filings
   - Creates foundational data for testing and demos
   - **Run after** database schema is created

4. **`generate_embeddings.py`** - Generates OpenAI embeddings
   - Creates vector embeddings for all risk factor text
   - Inserts embeddings into Milvus for RAG functionality
   - **Run last** after data ingestion

### **Demo & Testing**

5. **`demo.py`** - Live system demonstration
   - Tests all API endpoints
   - Shows system capabilities
   - **Run after** full system setup

## 🚀 Quick Setup Commands

```bash
# 1. Create Milvus collection
python scripts/create_milvus_collection.py

# 2. Create vector index
python scripts/create_milvus_index.py

# 3. Ingest sample data
python scripts/ingest_data.py

# 4. Generate embeddings
python scripts/generate_embeddings.py

# 5. Run demo
python scripts/demo.py
```

## 🔧 Script Dependencies

### **Prerequisites**
- AWS credentials configured
- PostgreSQL database running
- Milvus vector database running
- OpenAI API key configured in SSM Parameter Store

### **Python Dependencies**
All scripts use the main project requirements:
```bash
pip install -r requirements.txt
```

## 📊 Expected Output

### **Successful Setup Flow**
```
1. create_milvus_collection.py → "Collection 'risk_factors' created successfully."
2. create_milvus_index.py      → "Index created on 'embedding' field."
3. ingest_data.py             → "Database now contains 10 companies and 30 filings"
4. generate_embeddings.py     → "Processed 30 text chunks"
5. demo.py                    → "System Status: DEPLOYED AND RUNNING!"
```

## 🔍 Troubleshooting

### **Common Issues**

**Connection Errors:**
- Ensure Milvus is running: `docker-compose up milvus`
- Check database connectivity: verify RDS endpoint in SSM
- Verify AWS credentials: `aws sts get-caller-identity`

**Permission Errors:**
- Check SSM Parameter Store permissions
- Verify IAM roles for EC2 instance
- Ensure OpenAI API key is valid

**Data Issues:**
- Run scripts in correct order (collection → index → data → embeddings)
- Check database schema exists: `psql -f database/schema.sql`
- Verify Milvus collection: scripts will show existing collections

## 📝 Script Modification

These scripts are designed to be:
- **Configurable** - Uses environment variables and SSM parameters
- **Reusable** - Can be run multiple times safely
- **Extensible** - Easy to modify for additional data sources

## 🎯 Production Usage

For production deployments:
- Replace sample data in `ingest_data.py` with real SEC filings
- Modify `generate_embeddings.py` for batch processing
- Add error handling and retry logic
- Implement monitoring and logging