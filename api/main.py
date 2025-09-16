from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import psycopg2
import openai
import boto3
from pymilvus import connections, Collection
import os
import logging
from datetime import datetime, timedelta
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="10-K Risk Radar API",
    description="RAG-powered API for querying SEC 10-K risk factors",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class QueryRequest(BaseModel):
    query: str
    company_filter: Optional[List[str]] = None
    date_filter: Optional[str] = None
    risk_topic_filter: Optional[List[str]] = None
    max_results: Optional[int] = 10
    use_agentic: Optional[bool] = False

class RiskFactor(BaseModel):
    company_name: str
    company_ticker: str
    filing_date: str
    chunk_text: str
    similarity_score: float
    risk_topics: List[str]
    filing_url: str

class QueryResponse(BaseModel):
    query: str
    results: List[RiskFactor]
    total_results: int
    processing_time: float
    generated_answer: Optional[str] = None

# AWS SSM client for parameter retrieval
ssm_client = boto3.client('ssm', region_name='us-east-1')

def get_ssm_parameter(parameter_name):
    """Get parameter from SSM Parameter Store"""
    try:
        response = ssm_client.get_parameter(
            Name=parameter_name,
            WithDecryption=True
        )
        return response['Parameter']['Value']
    except Exception as e:
        logger.error(f"Error getting SSM parameter {parameter_name}: {str(e)}")
        # Fallback to environment variables for local development
        return os.environ.get(parameter_name.split('/')[-1].replace('-', '_').upper())

# Database connection
def get_db_connection():
    """Get PostgreSQL database connection"""
    environment = os.environ.get('ENVIRONMENT', 'dev')
    
    rds_endpoint = get_ssm_parameter(f'/risk-radar/{environment}/rds-endpoint')
    db_username = get_ssm_parameter(f'/risk-radar/{environment}/db-username')
    db_password = get_ssm_parameter(f'/risk-radar/{environment}/db-password')
    
    return psycopg2.connect(
        host=rds_endpoint,
        database='risk_radar',
        user=db_username,
        password=db_password
    )

# Milvus connection
def connect_to_milvus():
    """Connect to Milvus vector database"""
    environment = os.environ.get('ENVIRONMENT', 'dev')
    
    milvus_host = get_ssm_parameter(f'/risk-radar/{environment}/milvus-host')
    milvus_port = get_ssm_parameter(f'/risk-radar/{environment}/milvus-port')
    
    connections.connect(
        alias="default",
        host=milvus_host,
        port=int(milvus_port)
    )

# OpenAI client
def initialize_openai():
    """Initialize OpenAI client with API key from SSM"""
    environment = os.environ.get('ENVIRONMENT', 'dev')
    openai.api_key = get_ssm_parameter(f'/risk-radar/{environment}/openai-api-key')

# Initialize OpenAI on startup
initialize_openai()

# Initialize Agentic RAG
try:
    from agentic_rag import integrate_agentic_rag
    # Get the OpenAI API key from SSM (will be set after initialize_openai)
    environment = os.environ.get('ENVIRONMENT', 'dev')
    openai_key = get_ssm_parameter(f'/risk-radar/{environment}/openai-api-key')
    integrate_agentic_rag(app, openai_key)
    logger.info("Agentic RAG integrated successfully")
except Exception as e:
    logger.warning(f"Agentic RAG integration failed: {e} - using standard RAG only")

@app.on_event("startup")
async def startup_event():
    """Initialize connections on startup"""
    try:
        connect_to_milvus()
        logger.info("Connected to Milvus")
    except Exception as e:
        logger.error(f"Failed to connect to Milvus: {e}")

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "message": "10-K Risk Radar API",
        "version": "1.0.0",
        "status": "healthy"
    }

@app.get("/health")
async def health_check():
    """Detailed health check"""
    try:
        # Test database connection
        conn = get_db_connection()
        conn.close()
        
        # Test Milvus connection (without requiring collection)
        try:
            collection = Collection("risk_factors")
            collection.load()
            milvus_status = "connected"
        except Exception as e:
            milvus_status = f"connected (no data yet: {str(e)})"
        
        return {
            "status": "healthy",
            "database": "connected",
            "milvus": milvus_status,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")

@app.post("/query", response_model=QueryResponse)
async def query_risk_factors(request: QueryRequest):
    """
    Query risk factors using RAG (Retrieval-Augmented Generation)
    Supports both traditional and agentic RAG modes
    """
    start_time = datetime.now()
    
    try:
        # Check if agentic RAG is requested and available
        if request.use_agentic:
            try:
                from agentic_rag import AgenticRAGService
                # Try to use agentic RAG
                environment = os.environ.get('ENVIRONMENT', 'dev')
                openai_key = get_ssm_parameter(f'/risk-radar/{environment}/openai-api-key')
                agentic_service = AgenticRAGService(openai_key)
                
                # Convert to agentic request format
                from agentic_rag.api_integration import AgenticQueryRequest
                agentic_request = AgenticQueryRequest(
                    query=request.query,
                    conversation_id=f"query_{datetime.now().isoformat()}",
                    enable_reflection=True,
                    max_iterations=2
                )
                
                agentic_response = await agentic_service.process_agentic_query(agentic_request)
                
                # Also get traditional results for detailed view
                query_embedding = generate_embedding(request.query)
                search_results = search_milvus(
                    query_embedding, 
                    request.max_results or 10,
                    request.company_filter,
                    request.date_filter,
                    request.risk_topic_filter
                )
                enriched_results = enrich_results(search_results)
                
                # Convert agentic response to standard format with enhanced results
                return QueryResponse(
                    query=request.query,
                    results=enriched_results,  # Include traditional results for detail view
                    total_results=len(enriched_results),
                    processing_time=agentic_response.processing_time,
                    generated_answer=agentic_response.answer
                )
                
            except Exception as e:
                logger.warning(f"Agentic RAG failed, falling back to traditional: {e}")
                # Fall through to traditional RAG
        
        # Traditional RAG processing
        # Generate embedding for the query
        query_embedding = generate_embedding(request.query)
        
        # Search in Milvus
        search_results = search_milvus(
            query_embedding, 
            request.max_results or 10,
            request.company_filter,
            request.date_filter,
            request.risk_topic_filter
        )
        
        # Get additional metadata from PostgreSQL
        enriched_results = enrich_results(search_results)
        
        # Generate answer using OpenAI
        generated_answer = generate_answer(request.query, enriched_results)
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return QueryResponse(
            query=request.query,
            results=enriched_results,
            total_results=len(enriched_results),
            processing_time=processing_time,
            generated_answer=generated_answer
        )
        
    except Exception as e:
        logger.error(f"Query failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/companies")
async def get_companies():
    """Get list of companies in the database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT DISTINCT company_name, company_ticker, company_cik
            FROM filings 
            ORDER BY company_name
        """)
        
        companies = []
        for row in cursor.fetchall():
            companies.append({
                "name": row[0],
                "ticker": row[1],
                "cik": row[2]
            })
        
        cursor.close()
        conn.close()
        
        return {"companies": companies}
        
    except Exception as e:
        logger.error(f"Failed to get companies: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/risk-topics")
async def get_risk_topics():
    """Get list of risk topics"""
    risk_topics = [
        "cybersecurity", "supply_chain", "regulatory", "financial",
        "operational", "market", "technology", "environmental",
        "geopolitical", "talent"
    ]
    return {"risk_topics": risk_topics}

@app.get("/stats")
async def get_stats():
    """Get system statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get basic stats
        cursor.execute("SELECT COUNT(*) FROM filings")
        total_filings = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM filings WHERE embedding_generated = TRUE")
        processed_filings = cursor.fetchone()[0]
        
        cursor.execute("SELECT MIN(filing_date), MAX(filing_date) FROM filings")
        date_range = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(DISTINCT company_name) FROM filings")
        unique_companies = cursor.fetchone()[0]
        
        cursor.close()
        conn.close()
        
        # Get Milvus stats
        collection = Collection("risk_factors")
        collection.load()
        vector_count = collection.num_entities
        
        return {
            "total_filings": total_filings,
            "processed_filings": processed_filings,
            "unique_companies": unique_companies,
            "vector_count": vector_count,
            "date_range": {
                "earliest": date_range[0],
                "latest": date_range[1]
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def generate_embedding(text):
    """Generate embedding using OpenAI API"""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=openai.api_key)
        response = client.embeddings.create(
            input=text,
            model="text-embedding-ada-002"
        )
        return response.data[0].embedding
    except Exception as e:
        logger.error(f"Failed to generate embedding: {e}")
        raise

def search_milvus(query_embedding, limit, company_filter=None, date_filter=None, risk_topic_filter=None):
    """Search for similar vectors in Milvus"""
    try:
        collection = Collection("risk_factors")
        collection.load()
        
        # Build search parameters
        search_params = {
            "metric_type": "L2",
            "params": {"nprobe": 10}
        }
        
        # Execute search
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=limit,
            output_fields=["filing_id", "chunk_text", "company_name", "filing_date", "chunk_index"]
        )
        
        return results[0]  # Return first query results
        
    except Exception as e:
        logger.error(f"Milvus search failed: {e}")
        raise

def enrich_results(search_results):
    """Enrich search results with additional metadata from PostgreSQL"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        enriched_results = []
        
        logger.info(f"Processing {len(search_results)} search results")
        
        for i, result in enumerate(search_results):
            logger.info(f"Processing result {i}: {type(result)}")
            try:
                filing_id = result.entity.get('filing_id')
                logger.info(f"Got filing_id: {filing_id}")
            except Exception as e:
                logger.error(f"Error getting filing_id: {e}")
                continue
            
            # Get additional metadata from PostgreSQL
            logger.info(f"Querying database for filing_id: {filing_id}")
            cursor.execute("""
                SELECT company_ticker, filing_url, risk_topics
                FROM filings 
                WHERE id = %s
            """, (filing_id,))
            
            row = cursor.fetchone()
            logger.info(f"Database row: {row}")
            if row:
                logger.info("Creating RiskFactor object")
                # Convert score to float to ensure compatibility
                try:
                    similarity_score = float(result.score) if hasattr(result, 'score') else 0.0
                    logger.info(f"Score converted: {similarity_score}")
                except Exception as e:
                    logger.error(f"Error converting score: {e}")
                    similarity_score = 0.0
                
                try:
                    # Log entity data for debugging
                    logger.info(f"Entity type: {type(result.entity)}")
                    logger.info(f"Entity content: {result.entity}")
                    
                    # Try direct attribute access
                    company_name = getattr(result.entity, 'company_name', '')
                    filing_date = getattr(result.entity, 'filing_date', '')
                    chunk_text = getattr(result.entity, 'chunk_text', '')
                    
                    enriched_results.append(RiskFactor(
                        company_name=str(company_name),
                        company_ticker=row[0],
                        filing_date=str(filing_date),
                        chunk_text=str(chunk_text),
                        similarity_score=similarity_score,
                        risk_topics=row[2] if row[2] else [],
                        filing_url=row[1]
                    ))
                    logger.info("RiskFactor object created successfully")
                except Exception as e:
                    logger.error(f"Error creating RiskFactor object: {e}")
                    raise
        
        cursor.close()
        conn.close()
        
        return enriched_results
        
    except Exception as e:
        logger.error(f"Failed to enrich results: {e}")
        raise

def generate_answer(query, results):
    """Generate a natural language answer using OpenAI"""
    try:
        if not results:
            return "No relevant risk factors found for your query."
        
        # Prepare context from search results
        context = "\n\n".join([
            f"Company: {r.company_name} ({r.company_ticker})\n"
            f"Filing Date: {r.filing_date}\n"
            f"Risk Factor: {r.chunk_text[:500]}..."
            for r in results[:5]  # Use top 5 results
        ])
        
        # Generate answer using OpenAI
        from openai import OpenAI
        client = OpenAI(api_key=openai.api_key)
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {
                    "role": "system",
                    "content": "You are a financial analyst assistant. Answer questions about SEC 10-K risk factors based on the provided context. Be concise and professional."
                },
                {
                    "role": "user",
                    "content": f"Question: {query}\n\nContext:\n{context}\n\nPlease provide a comprehensive answer based on the risk factors shown above."
                }
            ],
            max_tokens=500,
            temperature=0.3
        )
        
        return response.choices[0].message.content
        
    except Exception as e:
        logger.error(f"Failed to generate answer: {e}")
        return "Unable to generate answer at this time."

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000) 