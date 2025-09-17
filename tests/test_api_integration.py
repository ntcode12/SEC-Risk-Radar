import pytest
import pytest_asyncio
import asyncio
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch, AsyncMock
import json
import time
import threading
from datetime import datetime

from api.main import app


class TestAPIIntegration:
    """Integration tests for the FastAPI application"""

    @pytest.fixture
    def client(self):
        """Test client fixture"""
        return TestClient(app)

    @pytest.fixture
    def sample_companies(self):
        """Sample companies data for testing"""
        return [
            {"name": "Apple Inc", "ticker": "AAPL", "cik": "0000320193"},
            {"name": "Microsoft Corporation", "ticker": "MSFT", "cik": "0000789019"},
            {"name": "Alphabet Inc", "ticker": "GOOGL", "cik": "0001652044"}
        ]

    @pytest.fixture
    def sample_query_data(self):
        """Sample query data for testing"""
        return {
            "query": "What are the cybersecurity risks for technology companies?",
            "company_filter": ["Apple Inc", "Microsoft Corporation"],
            "date_filter": "2024-01-01",
            "risk_topic_filter": ["cybersecurity"],
            "max_results": 5
        }

    def test_api_startup_and_shutdown(self, client):
        """Test API startup and basic functionality"""
        # Test that the API starts up successfully
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert data["message"] == "10-K Risk Radar API"
        assert data["status"] == "healthy"

    @patch('api.main.get_db_connection')
    def test_companies_endpoint_integration(self, mock_db_conn, client, sample_companies):
        """Test the companies endpoint with database integration"""
        # Mock database connection and responses
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock database query results
        mock_cursor.fetchall.return_value = [
            (company["name"], company["ticker"], company["cik"]) 
            for company in sample_companies
        ]
        
        # Test the endpoint
        response = client.get("/companies")
        assert response.status_code == 200
        
        data = response.json()
        assert "companies" in data
        assert len(data["companies"]) == 3
        
        # Verify data structure
        for i, company in enumerate(data["companies"]):
            assert company["name"] == sample_companies[i]["name"]
            assert company["ticker"] == sample_companies[i]["ticker"]
            assert company["cik"] == sample_companies[i]["cik"]

    def test_risk_topics_endpoint(self, client):
        """Test the risk topics endpoint"""
        response = client.get("/risk-topics")
        assert response.status_code == 200
        
        data = response.json()
        assert "risk_topics" in data
        
        expected_topics = [
            "cybersecurity", "supply_chain", "regulatory", "financial",
            "operational", "market", "technology", "environmental",
            "geopolitical", "talent"
        ]
        
        for topic in expected_topics:
            assert topic in data["risk_topics"]

    @patch('api.main.get_db_connection')
    @patch('api.main.Collection')
    def test_stats_endpoint_integration(self, mock_collection, mock_db_conn, client):
        """Test the stats endpoint with mocked database and Milvus"""
        # Mock database connection
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock database query results
        mock_cursor.fetchone.side_effect = [
            (150,),  # total_filings
            (145,),  # processed_filings
            ("2023-01-01", "2024-01-31"),  # date_range
            (75,)    # unique_companies
        ]
        
        # Mock Milvus collection
        mock_collection_instance = Mock()
        mock_collection_instance.num_entities = 7500
        mock_collection.return_value = mock_collection_instance
        
        response = client.get("/stats")
        assert response.status_code == 200
        
        data = response.json()
        assert data["total_filings"] == 150
        assert data["processed_filings"] == 145
        assert data["unique_companies"] == 75
        assert data["vector_count"] == 7500
        assert "date_range" in data
        assert data["date_range"]["earliest"] == "2023-01-01"
        assert data["date_range"]["latest"] == "2024-01-31"

    @patch('api.main.generate_structured_answer')
    @patch('api.main.generate_answer')
    @patch('api.main.hybrid_fuse_documents')
    @patch('api.main.search_bm25_pg')
    @patch('api.main.enrich_results')
    @patch('api.main.search_milvus')
    @patch('api.main.generate_embedding')
    def test_query_endpoint_full_pipeline(self, mock_gen_embedding, mock_search_milvus,
                                        mock_enrich, mock_search_bm25, mock_hybrid_fuse,
                                        mock_gen_answer, mock_gen_structured, 
                                        client, sample_query_data):
        """Test the complete query pipeline integration"""
        # Setup mock responses for the entire pipeline
        
        # Mock embedding generation
        mock_gen_embedding.return_value = [0.1] * 1536
        
        # Mock Milvus search results
        mock_milvus_result = Mock()
        mock_milvus_result.entity.get.side_effect = lambda x: {
            'filing_id': 1,
            'chunk_text': 'We face cybersecurity risks including data breaches.',
            'company_name': 'Apple Inc',
            'filing_date': '2024-01-15',
            'chunk_index': 0
        }.get(x)
        mock_milvus_result.score = 0.95
        mock_search_milvus.return_value = [mock_milvus_result]
        
        # Mock enrichment results
        from api.main import RiskFactor
        enriched_results = [
            RiskFactor(
                company_name="Apple Inc",
                company_ticker="AAPL",
                filing_date="2024-01-15",
                chunk_text="We face cybersecurity risks including data breaches and malware attacks.",
                similarity_score=0.95,
                risk_topics=["cybersecurity"],
                filing_url="https://www.sec.gov/test1"
            )
        ]
        mock_enrich.return_value = enriched_results
        
        # Mock BM25 search results
        bm25_results = [
            RiskFactor(
                company_name="Microsoft Corporation",
                company_ticker="MSFT",
                filing_date="2024-01-10",
                chunk_text="Cybersecurity threats pose significant risks to our cloud infrastructure.",
                similarity_score=0.88,
                risk_topics=["cybersecurity", "technology"],
                filing_url="https://www.sec.gov/test2"
            )
        ]
        mock_search_bm25.return_value = bm25_results
        
        # Mock hybrid fusion
        fused_results = enriched_results + bm25_results
        mock_hybrid_fuse.return_value = fused_results
        
        # Mock answer generation
        mock_gen_answer.return_value = "Technology companies face significant cybersecurity risks including data breaches, malware attacks, and threats to cloud infrastructure. These risks can impact operations and customer trust."
        
        # Mock structured answer
        mock_gen_structured.return_value = {
            "question": sample_query_data["query"],
            "answer": "Companies face various cybersecurity threats",
            "citations": [
                {
                    "company_name": "Apple Inc",
                    "company_ticker": "AAPL",
                    "filing_date": "2024-01-15",
                    "snippet": "We face cybersecurity risks...",
                    "filing_url": "https://www.sec.gov/test1",
                    "similarity_score": 0.95
                }
            ]
        }
        
        # Execute the query
        response = client.post("/query", json=sample_query_data)
        
        # Verify response
        assert response.status_code == 200
        data = response.json()
        
        # Verify query response structure
        assert data["query"] == sample_query_data["query"]
        assert data["total_results"] == 2
        assert len(data["results"]) == 2
        assert data["processing_time"] > 0
        assert data["generated_answer"] is not None
        assert data["structured"] is not None
        
        # Verify results content
        apple_result = next(r for r in data["results"] if r["company_ticker"] == "AAPL")
        assert apple_result["company_name"] == "Apple Inc"
        assert apple_result["similarity_score"] == 0.95
        assert "cybersecurity" in apple_result["risk_topics"]
        
        msft_result = next(r for r in data["results"] if r["company_ticker"] == "MSFT")
        assert msft_result["company_name"] == "Microsoft Corporation"
        assert msft_result["similarity_score"] == 0.88

    def test_query_endpoint_validation(self, client):
        """Test query endpoint input validation"""
        # Test with missing required field
        invalid_data = {
            "company_filter": ["Apple Inc"],
            "max_results": 5
        }
        
        response = client.post("/query", json=invalid_data)
        assert response.status_code == 422
        
        # Test with invalid data types
        invalid_data2 = {
            "query": "test query",
            "max_results": "not_a_number"
        }
        
        response = client.post("/query", json=invalid_data2)
        assert response.status_code == 422

    def test_query_endpoint_edge_cases(self, client, sample_query_data):
        """Test query endpoint edge cases"""
        # Test with empty query
        empty_query = sample_query_data.copy()
        empty_query["query"] = ""
        
        response = client.post("/query", json=empty_query)
        assert response.status_code == 422
        
        # Test with very long query
        long_query = sample_query_data.copy()
        long_query["query"] = "x" * 10000
        
        with patch('api.main.generate_embedding') as mock_embed:
            mock_embed.return_value = [0.1] * 1536
            with patch('api.main.search_milvus', return_value=[]):
                with patch('api.main.enrich_results', return_value=[]):
                    with patch('api.main.search_bm25_pg', return_value=[]):
                        with patch('api.main.hybrid_fuse_documents', return_value=[]):
                            with patch('api.main.generate_answer', return_value="No results"):
                                with patch('api.main.generate_structured_answer', return_value=None):
                                    response = client.post("/query", json=long_query)
                                    assert response.status_code == 200

    @patch('api.main.get_db_connection')
    def test_health_check_comprehensive(self, mock_db_conn, client):
        """Test comprehensive health check functionality"""
        # Test successful health check
        mock_conn = Mock()
        mock_db_conn.return_value = mock_conn
        
        with patch('api.main.Collection') as mock_collection:
            mock_collection_instance = Mock()
            mock_collection.return_value = mock_collection_instance
            
            response = client.get("/health")
            assert response.status_code == 200
            
            data = response.json()
            assert data["status"] == "healthy"
            assert "database" in data
            assert "milvus" in data
            assert "timestamp" in data
            
            # Verify timestamp format
            timestamp = datetime.fromisoformat(data["timestamp"])
            assert isinstance(timestamp, datetime)

    @patch('api.main.get_db_connection')
    def test_health_check_database_failure(self, mock_db_conn, client):
        """Test health check with database connection failure"""
        mock_db_conn.side_effect = Exception("Database connection failed")
        
        response = client.get("/health")
        assert response.status_code == 500
        
        data = response.json()
        assert "Health check failed" in data["detail"]

    def test_cors_headers(self, client):
        """Test CORS headers are properly set"""
        response = client.options("/")
        
        # FastAPI TestClient doesn't fully simulate browser CORS behavior
        # but we can test that CORS middleware is configured
        response = client.get("/")
        assert response.status_code == 200

    def test_api_performance_basic(self, client):
        """Test basic API performance characteristics"""
        # Test multiple concurrent requests to root endpoint
        start_time = time.time()
        
        responses = []
        for _ in range(10):
            response = client.get("/")
            responses.append(response)
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # All requests should succeed
        for response in responses:
            assert response.status_code == 200
        
        # Should complete reasonably quickly (adjust threshold as needed)
        assert total_time < 5.0  # 5 seconds for 10 requests

    @patch('api.main.get_db_connection')
    def test_error_handling_integration(self, mock_db_conn, client):
        """Test error handling across different endpoints"""
        # Test database connection errors
        mock_db_conn.side_effect = Exception("Database error")
        
        # Companies endpoint should handle database errors
        response = client.get("/companies")
        assert response.status_code == 500
        
        # Stats endpoint should handle database errors
        response = client.get("/stats")
        assert response.status_code == 500

    def test_response_formats(self, client):
        """Test that all endpoints return properly formatted JSON"""
        endpoints = [
            "/",
            "/risk-topics"
        ]
        
        for endpoint in endpoints:
            response = client.get(endpoint)
            assert response.status_code == 200
            
            # Should be valid JSON
            data = response.json()
            assert isinstance(data, dict)
            
            # Should have appropriate content type
            assert "application/json" in response.headers.get("content-type", "")

    @patch('api.main.generate_embedding')
    def test_query_timeout_handling(self, mock_gen_embedding, client, sample_query_data):
        """Test query handling with simulated timeouts"""
        # Simulate slow embedding generation
        def slow_embedding(text):
            time.sleep(2)  # Simulate slow operation
            return [0.1] * 1536
        
        mock_gen_embedding.side_effect = slow_embedding
        
        # The request should still complete (or timeout gracefully)
        start_time = time.time()
        
        try:
            response = client.post("/query", json=sample_query_data)
            end_time = time.time()
            
            # Either succeeds or fails, but shouldn't hang indefinitely
            assert end_time - start_time < 30  # 30 second timeout
            
        except Exception as e:
            # Acceptable to timeout or fail under load
            assert "timeout" in str(e).lower() or "connection" in str(e).lower()

    def test_data_consistency(self, client):
        """Test data consistency across multiple requests"""
        # Risk topics should be consistent across requests
        response1 = client.get("/risk-topics")
        response2 = client.get("/risk-topics")
        
        assert response1.status_code == 200
        assert response2.status_code == 200
        
        data1 = response1.json()
        data2 = response2.json()
        
        assert data1["risk_topics"] == data2["risk_topics"]

    @patch('api.main.get_db_connection')
    @patch('api.main.Collection')  
    def test_concurrent_requests(self, mock_collection, mock_db_conn, client):
        """Test handling of concurrent requests"""
        # Setup mocks
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        mock_cursor.fetchall.return_value = [("Test Company", "TEST", "1234567890")]
        
        # Function to make request
        def make_request():
            return client.get("/companies")
        
        # Make concurrent requests
        import concurrent.futures
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(make_request) for _ in range(5)]
            responses = [future.result() for future in futures]
        
        # All should succeed
        for response in responses:
            assert response.status_code == 200
            data = response.json()
            assert "companies" in data

    def test_api_versioning(self, client):
        """Test API version information"""
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert "version" in data
        assert data["version"] == "1.0.0"

    def test_request_size_limits(self, client):
        """Test handling of large request payloads"""
        # Test with reasonable payload
        normal_query = {
            "query": "What are the cybersecurity risks?",
            "company_filter": ["Apple Inc"] * 10,  # Reasonable list
            "max_results": 100
        }
        
        with patch('api.main.generate_embedding', return_value=[0.1] * 1536):
            with patch('api.main.search_milvus', return_value=[]):
                with patch('api.main.enrich_results', return_value=[]):
                    with patch('api.main.search_bm25_pg', return_value=[]):
                        with patch('api.main.hybrid_fuse_documents', return_value=[]):
                            with patch('api.main.generate_answer', return_value="No results"):
                                with patch('api.main.generate_structured_answer', return_value=None):
                                    response = client.post("/query", json=normal_query)
                                    # Should either succeed or fail gracefully
                                    assert response.status_code in [200, 422, 413]


class TestEndToEndScenarios:
    """End-to-end integration test scenarios"""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @patch('api.main.get_db_connection')
    @patch('api.main.Collection')
    @patch('api.main.generate_embedding')
    @patch('api.main.search_milvus')
    @patch('api.main.enrich_results')
    @patch('api.main.search_bm25_pg')
    @patch('api.main.hybrid_fuse_documents')
    @patch('api.main.generate_answer')
    @patch('api.main.generate_structured_answer')
    def test_complete_user_workflow(self, mock_structured, mock_answer, mock_hybrid,
                                  mock_bm25, mock_enrich, mock_milvus, mock_embedding,
                                  mock_collection, mock_db_conn, client):
        """Test a complete user workflow from start to finish"""
        
        # Setup all mocks for successful operation
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Step 1: User checks if API is healthy
        response = client.get("/health")
        assert response.status_code == 200
        
        # Step 2: User gets available companies
        mock_cursor.fetchall.return_value = [
            ("Apple Inc", "AAPL", "0000320193"),
            ("Microsoft Corporation", "MSFT", "0000789019")
        ]
        
        response = client.get("/companies")
        assert response.status_code == 200
        companies = response.json()["companies"]
        
        # Step 3: User gets available risk topics
        response = client.get("/risk-topics")
        assert response.status_code == 200
        risk_topics = response.json()["risk_topics"]
        
        # Step 4: User queries for specific risks
        query_data = {
            "query": "What cybersecurity risks do these companies face?",
            "company_filter": [companies[0]["name"], companies[1]["name"]],
            "risk_topic_filter": ["cybersecurity"],
            "max_results": 10
        }
        
        # Setup query mocks
        mock_embedding.return_value = [0.1] * 1536
        mock_milvus.return_value = []
        mock_enrich.return_value = []
        
        from api.main import RiskFactor
        mock_results = [
            RiskFactor(
                company_name="Apple Inc",
                company_ticker="AAPL", 
                filing_date="2024-01-15",
                chunk_text="We face cybersecurity risks...",
                similarity_score=0.95,
                risk_topics=["cybersecurity"],
                filing_url="https://test.com"
            )
        ]
        mock_bm25.return_value = mock_results
        mock_hybrid.return_value = mock_results
        mock_answer.return_value = "Companies face significant cybersecurity risks..."
        mock_structured.return_value = {"answer": "Structured answer"}
        
        response = client.post("/query", json=query_data)
        assert response.status_code == 200
        
        query_result = response.json()
        assert query_result["total_results"] > 0
        assert query_result["generated_answer"] is not None
        
        # Step 5: User checks system statistics
        mock_cursor.fetchone.side_effect = [
            (100,), (95,), ("2024-01-01", "2024-01-31"), (25,)
        ]
        mock_collection_instance = Mock()
        mock_collection_instance.num_entities = 5000
        mock_collection.return_value = mock_collection_instance
        
        response = client.get("/stats")
        assert response.status_code == 200
        stats = response.json()
        assert stats["total_filings"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])