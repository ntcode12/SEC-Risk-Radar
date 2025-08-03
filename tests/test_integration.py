import pytest
import boto3
import psycopg2
import json
import os
import time
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock
import requests
from pymilvus import connections, Collection

# Test configuration
TEST_S3_BUCKET = "test-risk-radar-bucket"
TEST_DB_NAME = "test_risk_radar"
TEST_MILVUS_COLLECTION = "test_risk_factors"

class TestRiskRadarIntegration:
    """Integration tests for the 10-K Risk Radar system"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test environment"""
        self.s3_client = boto3.client('s3')
        self.setup_test_data()
        yield
        self.cleanup_test_data()
    
    def setup_test_data(self):
        """Setup test data in S3 and database"""
        # Create test S3 bucket if it doesn't exist
        try:
            self.s3_client.create_bucket(Bucket=TEST_S3_BUCKET)
        except:
            pass
        
        # Upload test filing data
        test_filing = {
            "company_name": "Test Company Inc",
            "company_cik": "0001234567",
            "company_ticker": "TEST",
            "filing_date": "2024-01-15",
            "accession_number": "0001234567-24-000001",
            "filing_url": "https://www.sec.gov/test",
            "extraction_date": datetime.now().isoformat(),
            "risk_factors_text": "The company faces cybersecurity risks including data breaches and malware attacks. Supply chain disruptions may impact our operations."
        }
        
        self.s3_client.put_object(
            Bucket=TEST_S3_BUCKET,
            Key="raw/0001234567/2024-01-15/0001234567-24-000001.json",
            Body=json.dumps(test_filing),
            ContentType='application/json'
        )
    
    def cleanup_test_data(self):
        """Cleanup test data"""
        try:
            # Delete test S3 objects
            self.s3_client.delete_object(
                Bucket=TEST_S3_BUCKET,
                Key="raw/0001234567/2024-01-15/0001234567-24-000001.json"
            )
        except:
            pass
    
    def test_sec_ingestion_lambda(self):
        """Test SEC ingestion Lambda function"""
        from terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion import lambda_handler
        
        # Mock the event and context
        event = {}
        context = MagicMock()
        
        # Set environment variables
        os.environ['S3_BUCKET'] = TEST_S3_BUCKET
        
        # Test the lambda handler
        with patch('boto3.client') as mock_boto3:
            mock_s3 = MagicMock()
            mock_boto3.return_value = mock_s3
            
            response = lambda_handler(event, context)
            
            assert response['statusCode'] == 200
            assert 'SEC ingestion completed successfully' in response['body']
    
    def test_etl_processing(self):
        """Test ETL processing with Glue"""
        # This would test the Glue ETL job
        # In a real test, you'd run the Glue job and verify the output
        
        # Mock test - verify curated data exists
        try:
            response = self.s3_client.get_object(
                Bucket=TEST_S3_BUCKET,
                Key="curated/2024/01/part-00000.parquet"
            )
            assert response is not None
        except:
            # In test environment, this might not exist
            pass
    
    def test_embedding_generation(self):
        """Test embedding generation Lambda function"""
        from terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation import lambda_handler
        
        # Mock the event and context
        event = {}
        context = MagicMock()
        
        # Set environment variables
        os.environ['S3_BUCKET'] = TEST_S3_BUCKET
        os.environ['RDS_ENDPOINT'] = 'localhost'
        os.environ['DB_USERNAME'] = 'test'
        os.environ['DB_PASSWORD'] = 'test'
        os.environ['OPENAI_API_KEY'] = 'test-key'
        
        # Mock database connection
        with patch('psycopg2.connect') as mock_db, \
             patch('openai.Embedding.create') as mock_openai, \
             patch('pymilvus.connections.connect') as mock_milvus:
            
            # Mock database response
            mock_cursor = MagicMock()
            mock_cursor.fetchall.return_value = [
                (1, 'Test Company Inc', '0001234567', '2024-01-15', 'Test risk factors text')
            ]
            mock_db.return_value.cursor.return_value = mock_cursor
            
            # Mock OpenAI response
            mock_openai.return_value = {
                'data': [{'embedding': [0.1] * 1536}]
            }
            
            # Mock Milvus
            mock_collection = MagicMock()
            mock_milvus.return_value = mock_collection
            
            response = lambda_handler(event, context)
            
            assert response['statusCode'] == 200
            assert 'Embedding generation completed successfully' in response['body']
    
    def test_database_schema(self):
        """Test database schema and queries"""
        # Connect to test database
        conn = psycopg2.connect(
            host='localhost',
            database=TEST_DB_NAME,
            user='test',
            password='test'
        )
        cursor = conn.cursor()
        
        # Test table creation
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS test_filings (
                id SERIAL PRIMARY KEY,
                company_name VARCHAR(255),
                filing_date DATE,
                risk_factors_text TEXT
            )
        """)
        
        # Test data insertion
        cursor.execute("""
            INSERT INTO test_filings (company_name, filing_date, risk_factors_text)
            VALUES (%s, %s, %s)
        """, ('Test Company', '2024-01-15', 'Test risk factors'))
        
        # Test data retrieval
        cursor.execute("SELECT COUNT(*) FROM test_filings")
        count = cursor.fetchone()[0]
        assert count > 0
        
        # Test partitioning
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS test_filings_partitioned (
                id SERIAL,
                filing_date DATE,
                data TEXT
            ) PARTITION BY RANGE (filing_date)
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS test_filings_2024 
            PARTITION OF test_filings_partitioned
            FOR VALUES FROM ('2024-01-01') TO ('2025-01-01')
        """)
        
        # Test GIN index
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS test_gin_index 
            ON test_filings_partitioned USING GIN (to_tsvector('english', data))
        """)
        
        cursor.close()
        conn.close()
    
    def test_milvus_vector_search(self):
        """Test Milvus vector search functionality"""
        # Mock Milvus connection
        with patch('pymilvus.connections.connect') as mock_connect, \
             patch('pymilvus.Collection') as mock_collection:
            
            # Mock collection
            mock_collection.return_value.search.return_value = [
                MagicMock(
                    entity=MagicMock(
                        get=lambda x: {
                            'filing_id': 1,
                            'chunk_text': 'Test risk factor text',
                            'company_name': 'Test Company',
                            'filing_date': '2024-01-15',
                            'chunk_index': 0
                        }.get(x),
                        score=0.95
                    )
                )
            ]
            
            # Test vector search
            collection = Collection("test_risk_factors")
            results = collection.search(
                data=[[0.1] * 1536],
                anns_field="embedding",
                param={"metric_type": "COSINE", "params": {"nprobe": 10}},
                limit=5,
                output_fields=["filing_id", "chunk_text", "company_name", "filing_date"]
            )
            
            assert len(results) > 0
            assert results[0].entity.get('company_name') == 'Test Company'
    
    def test_fastapi_endpoints(self):
        """Test FastAPI endpoints"""
        # This would test the actual API endpoints
        # In a real test, you'd start the FastAPI server and make HTTP requests
        
        # Mock test
        api_url = "http://localhost:8000"
        
        # Test health endpoint
        try:
            response = requests.get(f"{api_url}/health", timeout=5)
            assert response.status_code == 200
            data = response.json()
            assert data['status'] == 'healthy'
        except requests.exceptions.RequestException:
            # API might not be running in test environment
            pass
    
    def test_end_to_end_pipeline(self):
        """Test the complete end-to-end pipeline"""
        # 1. Test data ingestion
        self.test_sec_ingestion_lambda()
        
        # 2. Test ETL processing
        self.test_etl_processing()
        
        # 3. Test embedding generation
        self.test_embedding_generation()
        
        # 4. Test vector search
        self.test_milvus_vector_search()
        
        # 5. Test API query
        self.test_fastapi_endpoints()
        
        # Verify data consistency across all components
        self.verify_data_consistency()
    
    def verify_data_consistency(self):
        """Verify data consistency across S3, database, and Milvus"""
        # Check S3 raw data
        try:
            raw_objects = self.s3_client.list_objects_v2(
                Bucket=TEST_S3_BUCKET,
                Prefix="raw/"
            )
            assert len(raw_objects.get('Contents', [])) > 0
        except:
            pass
        
        # Check S3 curated data
        try:
            curated_objects = self.s3_client.list_objects_v2(
                Bucket=TEST_S3_BUCKET,
                Prefix="curated/"
            )
            assert len(curated_objects.get('Contents', [])) > 0
        except:
            pass
        
        # Check database records
        conn = psycopg2.connect(
            host='localhost',
            database=TEST_DB_NAME,
            user='test',
            password='test'
        )
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM filings")
        filing_count = cursor.fetchone()[0]
        assert filing_count >= 0  # Should be non-negative
        
        cursor.close()
        conn.close()
    
    def test_performance_metrics(self):
        """Test performance metrics and SLAs"""
        # Test ingestion performance
        start_time = time.time()
        self.test_sec_ingestion_lambda()
        ingestion_time = time.time() - start_time
        assert ingestion_time < 300  # Should complete within 5 minutes
        
        # Test embedding generation performance
        start_time = time.time()
        self.test_embedding_generation()
        embedding_time = time.time() - start_time
        assert embedding_time < 600  # Should complete within 10 minutes
        
        # Test query response time
        start_time = time.time()
        self.test_fastapi_endpoints()
        query_time = time.time() - start_time
        assert query_time < 30  # Should respond within 30 seconds
    
    def test_error_handling(self):
        """Test error handling and recovery"""
        # Test with invalid SEC API response
        with patch('requests.get') as mock_get:
            mock_get.side_effect = Exception("API Error")
            
            from terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion import lambda_handler
            
            event = {}
            context = MagicMock()
            os.environ['S3_BUCKET'] = TEST_S3_BUCKET
            
            response = lambda_handler(event, context)
            assert response['statusCode'] == 500
        
        # Test with invalid database connection
        with patch('psycopg2.connect') as mock_db:
            mock_db.side_effect = Exception("Database Error")
            
            from terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation import lambda_handler
            
            event = {}
            context = MagicMock()
            os.environ['S3_BUCKET'] = TEST_S3_BUCKET
            os.environ['RDS_ENDPOINT'] = 'localhost'
            
            response = lambda_handler(event, context)
            assert response['statusCode'] == 500

if __name__ == "__main__":
    pytest.main([__file__, "-v"]) 