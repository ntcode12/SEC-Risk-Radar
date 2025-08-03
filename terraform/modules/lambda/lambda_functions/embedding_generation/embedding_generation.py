import json
import boto3
import psycopg2
import logging
import os
from datetime import datetime
import openai
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients
s3_client = boto3.client('s3')
ssm_client = boto3.client('ssm')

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
        raise

# Get parameters from SSM
environment = os.environ.get('ENVIRONMENT', 'dev')
s3_bucket = get_ssm_parameter(f'/risk-radar/{environment}/s3-bucket')
rds_endpoint = get_ssm_parameter(f'/risk-radar/{environment}/rds-endpoint')

# Initialize OpenAI client
openai.api_key = get_ssm_parameter(f'/risk-radar/{environment}/openai-api-key')

def lambda_handler(event, context):
    """
    Lambda handler to generate embeddings and store in Milvus
    """
    try:
        # Connect to PostgreSQL
        conn = connect_to_postgres()
        
        # Get new filings that need embeddings
        new_filings = get_new_filings(conn)
        
        if not new_filings:
            logger.info("No new filings to process")
            return {
                'statusCode': 200,
                'body': json.dumps('No new filings to process')
            }
        
        # Connect to Milvus
        connect_to_milvus()
        
        # Ensure collection exists
        ensure_collection_exists()
        
        # Process each filing
        for filing in new_filings:
            try:
                process_filing(filing, conn)
            except Exception as e:
                logger.error(f"Error processing filing {filing['id']}: {str(e)}")
                continue
        
        conn.close()
        
        return {
            'statusCode': 200,
            'body': json.dumps('Embedding generation completed successfully')
        }
        
    except Exception as e:
        logger.error(f"Error in embedding generation: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps(f'Error: {str(e)}')
        }

def connect_to_postgres():
    """
    Connect to PostgreSQL database
    """
    db_username = get_ssm_parameter(f'/risk-radar/{environment}/db-username')
    db_password = get_ssm_parameter(f'/risk-radar/{environment}/db-password')
    
    conn = psycopg2.connect(
        host=rds_endpoint,
        database='risk_radar',
        user=db_username,
        password=db_password
    )
    return conn

def connect_to_milvus():
    """
    Connect to Milvus vector database
    """
    connections.connect(
        alias="default",
        host=os.environ.get('MILVUS_HOST', 'localhost'),
        port=os.environ.get('MILVUS_PORT', '19530')
    )

def ensure_collection_exists():
    """
    Ensure the risk_factors collection exists in Milvus
    """
    collection_name = "risk_factors"
    
    if utility.has_collection(collection_name):
        return
    
    # Define collection schema
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="filing_id", dtype=DataType.INT64),
        FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1536),  # OpenAI ada-002 dimension
        FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=255),
        FieldSchema(name="filing_date", dtype=DataType.VARCHAR, max_length=10),
        FieldSchema(name="chunk_index", dtype=DataType.INT64)
    ]
    
    schema = CollectionSchema(fields, collection_name)
    collection = Collection(collection_name, schema)
    
    # Create index
    index_params = {
        "metric_type": "COSINE",
        "index_type": "IVF_FLAT",
        "params": {"nlist": 1024}
    }
    collection.create_index("embedding", index_params)
    
    logger.info(f"Created collection {collection_name}")

def get_new_filings(conn):
    """
    Get filings that don't have embeddings yet
    """
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, company_name, company_cik, filing_date, risk_factors_text
        FROM filings 
        WHERE embedding_generated = FALSE
        ORDER BY filing_date DESC
        LIMIT 10
    """)
    
    filings = []
    for row in cursor.fetchall():
        filings.append({
            'id': row[0],
            'company_name': row[1],
            'company_cik': row[2],
            'filing_date': row[3],
            'risk_factors_text': row[4]
        })
    
    cursor.close()
    return filings

def process_filing(filing, conn):
    """
    Process a single filing: chunk text, generate embeddings, store in Milvus
    """
    # Chunk the risk factors text
    chunks = chunk_text(filing['risk_factors_text'])
    
    # Generate embeddings for each chunk
    embeddings = []
    for i, chunk in enumerate(chunks):
        try:
            embedding = generate_embedding(chunk)
            embeddings.append({
                'filing_id': filing['id'],
                'chunk_text': chunk,
                'embedding': embedding,
                'company_name': filing['company_name'],
                'filing_date': filing['filing_date'],
                'chunk_index': i
            })
        except Exception as e:
            logger.error(f"Error generating embedding for chunk {i}: {str(e)}")
            continue
    
    if embeddings:
        # Store embeddings in Milvus
        store_embeddings(embeddings)
        
        # Update database to mark as processed
        update_filing_status(conn, filing['id'])
        
        logger.info(f"Processed filing {filing['id']} with {len(embeddings)} chunks")

def chunk_text(text, max_chunk_size=1000, overlap=100):
    """
    Split text into overlapping chunks
    """
    if not text:
        return []
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + max_chunk_size
        
        # Try to break at sentence boundary
        if end < len(text):
            # Look for sentence endings
            for i in range(end, max(start, end - 200), -1):
                if text[i] in '.!?':
                    end = i + 1
                    break
        
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        
        start = end - overlap
        if start >= len(text):
            break
    
    return chunks

def generate_embedding(text):
    """
    Generate embedding using OpenAI API
    """
    try:
        response = openai.Embedding.create(
            input=text,
            model="text-embedding-ada-002"
        )
        return response['data'][0]['embedding']
    except Exception as e:
        logger.error(f"Error generating embedding: {str(e)}")
        raise

def store_embeddings(embeddings):
    """
    Store embeddings in Milvus collection
    """
    collection = Collection("risk_factors")
    
    # Prepare data for insertion
    data = {
        'filing_id': [emb['filing_id'] for emb in embeddings],
        'chunk_text': [emb['chunk_text'] for emb in embeddings],
        'embedding': [emb['embedding'] for emb in embeddings],
        'company_name': [emb['company_name'] for emb in embeddings],
        'filing_date': [emb['filing_date'] for emb in embeddings],
        'chunk_index': [emb['chunk_index'] for emb in embeddings]
    }
    
    # Insert data
    collection.insert(data)
    collection.flush()
    
    logger.info(f"Stored {len(embeddings)} embeddings in Milvus")

def update_filing_status(conn, filing_id):
    """
    Update filing status to mark embedding generation as complete
    """
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE filings 
        SET embedding_generated = TRUE, 
            embedding_generated_at = NOW()
        WHERE id = %s
    """, (filing_id,))
    conn.commit()
    cursor.close() 