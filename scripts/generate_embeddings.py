#!/usr/bin/env python3
"""
Generate embeddings for filings and insert into Milvus
"""

import boto3
import psycopg2
import openai
import logging
from pymilvus import connections, Collection
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# AWS SSM client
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
        return os.environ.get(parameter_name.split('/')[-1].replace('-', '_').upper())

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

def generate_embedding(text):
    """Generate embedding using OpenAI API"""
    try:
        from openai import OpenAI
        environment = os.environ.get('ENVIRONMENT', 'dev')
        api_key = get_ssm_parameter(f'/risk-radar/{environment}/openai-api-key')
        client = OpenAI(api_key=api_key)
        response = client.embeddings.create(
            input=text,
            model="text-embedding-ada-002"
        )
        return response.data[0].embedding
    except Exception as e:
        logger.error(f"Failed to generate embedding: {e}")
        raise

def chunk_text(text, chunk_size=1000, overlap=200):
    """Split text into overlapping chunks"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start = end - overlap
    return chunks

def main():
    """Generate embeddings for filings and insert into Milvus"""
    print("🚀 10-K Risk Radar Embedding Generation")
    print("=" * 50)
    
    try:
        # Connect to database
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Connect to Milvus
        connections.connect(host="localhost", port="19530")
        collection = Collection("risk_factors")
        
        # Get filings that don't have embeddings yet
        cursor.execute("""
            SELECT id, company_name, company_ticker, filing_date, risk_factors_text
            FROM filings 
            WHERE embedding_generated = FALSE
        """)
        
        filings = cursor.fetchall()
        logger.info(f"Found {len(filings)} filings to process")
        
        total_chunks = 0
        
        for filing in filings:
            filing_id, company_name, ticker, filing_date, risk_text = filing
            
            if not risk_text:
                continue
                
            # Chunk the risk factors text
            chunks = chunk_text(risk_text)
            
            # Generate embeddings for each chunk
            for chunk_index, chunk in enumerate(chunks):
                try:
                    # Generate embedding
                    embedding = generate_embedding(chunk)
                    
                    # Insert into Milvus
                    collection.insert([
                        [filing_id],  # filing_id
                        [chunk_index],  # chunk_index
                        [embedding],  # embedding
                        [chunk[:2048]],  # chunk_text (truncate to 2048 chars)
                        [company_name],  # company_name
                        [str(filing_date)]  # filing_date
                    ])
                    
                    total_chunks += 1
                    logger.info(f"Processed chunk {chunk_index} for filing {filing_id}")
                    
                except Exception as e:
                    logger.error(f"Error processing chunk {chunk_index} for filing {filing_id}: {e}")
                    continue
            
            # Mark filing as processed
            cursor.execute("""
                UPDATE filings 
                SET embedding_generated = TRUE, embedding_generated_at = NOW()
                WHERE id = %s
            """, (filing_id,))
        
        # Commit database changes
        conn.commit()
        
        # Flush Milvus collection
        collection.flush()
        
        logger.info(f"Successfully processed {total_chunks} chunks")
        
        cursor.close()
        conn.close()
        
        print("✅ Embedding generation completed successfully!")
        print(f"📊 Processed {total_chunks} text chunks")
        print("🔗 RAG query endpoint is now ready!")
        
    except Exception as e:
        logger.error(f"Error in embedding generation: {e}")
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()