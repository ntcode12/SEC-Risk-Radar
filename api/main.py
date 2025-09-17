from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import psycopg2
import openai
import instructor
import boto3
from pymilvus import connections, Collection
import os
import logging
from datetime import datetime, timedelta
import json
from collections import defaultdict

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
    structured: Optional[dict] = None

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
    try:
        # Wrap OpenAI with Instructor for schema-constrained outputs
        from openai import OpenAI
        client = OpenAI(api_key=openai.api_key)
        instructor.patch(client)
    except Exception:
        pass

# Initialize OpenAI on startup
initialize_openai()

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
    """
    start_time = datetime.now()
    
    try:
        # Dense search (Milvus)
        query_embedding = generate_embedding(request.query)
        dense_results = search_milvus(
            query_embedding,
            request.max_results or 10,
            request.company_filter,
            request.date_filter,
            request.risk_topic_filter
        )
        dense_enriched = enrich_results(dense_results)

        # Sparse search (PostgreSQL BM25-like FTS)
        sparse_docs = search_bm25_pg(
            request.query,
            request.max_results or 10,
            request.company_filter,
            request.date_filter,
            request.risk_topic_filter
        )

        # Hybrid fuse at document level using filing_url as key
        fused = hybrid_fuse_documents(dense_enriched, sparse_docs, request.max_results or 10)

        # Generate answer using OpenAI
        generated_answer = generate_answer(request.query, fused)

        # Structured answer using Instructor + Pydantic schema
        structured = generate_structured_answer(request.query, fused)
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return QueryResponse(
            query=request.query,
            results=fused,
            total_results=len(fused),
            processing_time=processing_time,
            generated_answer=generated_answer,
            structured=structured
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

def search_bm25_pg(query_text, limit, company_filter=None, date_filter=None, risk_topic_filter=None):
    """Sparse retrieval using PostgreSQL full-text search with BM25-like ranking."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Build where clauses
        where = ["risk_factors_text IS NOT NULL AND risk_factors_text <> ''"]
        params = []

        if company_filter:
            where.append("company_name = ANY(%s)")
            params.append(company_filter)
        if date_filter:
            where.append("filing_date >= %s")
            params.append(date_filter)
        if risk_topic_filter:
            where.append("risk_topics && %s::text[]")
            params.append(risk_topic_filter)

        where_sql = (" WHERE " + " AND ".join(where)) if where else ""

        # Use plainto_tsquery for simplicity; for better recall, use to_tsquery or websearch_to_tsquery
        sql = f"""
            SELECT id, company_name, company_cik, filing_date, filing_url, risk_factors_text,
                   ts_rank_cd(to_tsvector('english', risk_factors_text), plainto_tsquery('english', %s)) AS rank
            FROM filings
            {where_sql}
            ORDER BY rank DESC
            LIMIT %s
        """
        params = [query_text] + params + [limit]
        cursor.execute(sql, params)

        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        # Convert to RiskFactor-like objects for fusion
        results = []
        for r in rows:
            results.append(RiskFactor(
                company_name=r[1],
                company_ticker="",  # filled during fusion via enrich if needed
                filing_date=str(r[3]),
                chunk_text=r[5],
                similarity_score=float(r[6]),
                risk_topics=[],
                filing_url=r[4]
            ))
        return results
    except Exception as e:
        logger.error(f"PostgreSQL BM25 search failed: {e}")
        return []

def hybrid_fuse_documents(dense_results, sparse_results, limit):
    """Fuse dense and sparse results using Reciprocal Rank Fusion (RRF)."""
    k = 60.0
    ranks = defaultdict(lambda: 0.0)
    doc_by_key = {}

    def add_list(lst, weight):
        for rank_idx, item in enumerate(lst):
            key = getattr(item, 'filing_url', None) or getattr(item, 'company_name', '') + str(getattr(item, 'filing_date', ''))
            if not key:
                continue
            doc_by_key[key] = item
            ranks[key] += weight * (1.0 / (k + rank_idx + 1))

    add_list(dense_results, 1.0)
    add_list(sparse_results, 1.0)

    ordered_keys = sorted(ranks.keys(), key=lambda x: ranks[x], reverse=True)[:limit]
    return [doc_by_key[k] for k in ordered_keys]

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

class StructuredCitation(BaseModel):
    company_name: str
    company_ticker: str
    filing_date: str
    snippet: str
    filing_url: str
    similarity_score: float

class StructuredAnswer(BaseModel):
    question: str
    answer: str
    citations: List[StructuredCitation]

def generate_structured_answer(query: str, results: List[RiskFactor]) -> Optional[dict]:
    try:
        if not results:
            return None
        from openai import OpenAI
        client = OpenAI(api_key=openai.api_key)
        instructor.patch(client)

        # Prepare citations
        citations = []
        for r in results[:5]:
            citations.append({
                'company_name': r.company_name,
                'company_ticker': r.company_ticker,
                'filing_date': r.filing_date,
                'snippet': r.chunk_text[:500],
                'filing_url': r.filing_url,
                'similarity_score': r.similarity_score,
            })

        system_msg = "You are a financial analyst assistant. Answer concisely with clear citations."
        user_msg = {
            'question': query,
            'citations': citations,
        }

        resp = client.chat.completions.create(
            model="gpt-3.5-turbo",
            response_model=StructuredAnswer,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": json.dumps(user_msg)},
            ],
            max_tokens=600,
            temperature=0.3,
        )
        return resp.dict()
    except Exception as e:
        logger.error(f"Structured answer failed: {e}")
        return None

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000) 