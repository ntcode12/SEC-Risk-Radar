import pytest
import pytest_asyncio
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from fastapi.testclient import TestClient
import json
import psycopg2
from datetime import datetime
import openai

from api.main import app, get_db_connection, connect_to_milvus, generate_embedding, search_milvus, search_bm25_pg
from api.main import enrich_results, hybrid_fuse_documents, generate_answer, generate_structured_answer
from api.main import QueryRequest, RiskFactor


class TestMainAPI:
    """Unit tests for the main FastAPI application"""

    @pytest.fixture
    def client(self):
        """Test client fixture"""
        return TestClient(app)

    @pytest.fixture
    def sample_query_request(self):
        """Sample query request for testing"""
        return QueryRequest(
            query="What are the cybersecurity risks for tech companies?",
            company_filter=["Apple Inc", "Microsoft Corporation"],
            date_filter="2024-01-01",
            risk_topic_filter=["cybersecurity"],
            max_results=5
        )

    @pytest.fixture
    def sample_risk_factors(self):
        """Sample risk factors for testing"""
        return [
            RiskFactor(
                company_name="Apple Inc",
                company_ticker="AAPL",
                filing_date="2024-01-15",
                chunk_text="We face cybersecurity risks including data breaches and malware attacks that could harm our business.",
                similarity_score=0.95,
                risk_topics=["cybersecurity"],
                filing_url="https://www.sec.gov/test"
            ),
            RiskFactor(
                company_name="Microsoft Corporation",
                company_ticker="MSFT",
                filing_date="2024-01-10",
                chunk_text="Cybersecurity threats pose significant risks to our cloud infrastructure and customer data.",
                similarity_score=0.88,
                risk_topics=["cybersecurity", "technology"],
                filing_url="https://www.sec.gov/test2"
            )
        ]

    def test_root_endpoint(self, client):
        """Test the root endpoint"""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "10-K Risk Radar API"
        assert data["version"] == "1.0.0"
        assert data["status"] == "healthy"

    @patch('api.main.get_db_connection')
    @patch('api.main.Collection')
    def test_health_check_success(self, mock_collection, mock_db_conn, client):
        """Test successful health check"""
        # Mock database connection
        mock_conn = Mock()
        mock_db_conn.return_value = mock_conn
        
        # Mock Milvus collection
        mock_collection_instance = Mock()
        mock_collection.return_value = mock_collection_instance
        
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "database" in data
        assert "milvus" in data
        assert "timestamp" in data

    @patch('api.main.get_db_connection')
    def test_health_check_db_failure(self, mock_db_conn, client):
        """Test health check with database failure"""
        mock_db_conn.side_effect = psycopg2.Error("Database connection failed")
        
        response = client.get("/health")
        assert response.status_code == 500

    @patch('api.main.get_db_connection')
    def test_get_companies_success(self, mock_db_conn, client):
        """Test getting companies list"""
        # Mock database connection and cursor
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock query results
        mock_cursor.fetchall.return_value = [
            ("Apple Inc", "AAPL", "0000320193"),
            ("Microsoft Corporation", "MSFT", "0000789019")
        ]
        
        response = client.get("/companies")
        assert response.status_code == 200
        data = response.json()
        assert "companies" in data
        assert len(data["companies"]) == 2
        assert data["companies"][0]["name"] == "Apple Inc"
        assert data["companies"][0]["ticker"] == "AAPL"

    def test_get_risk_topics(self, client):
        """Test getting risk topics list"""
        response = client.get("/risk-topics")
        assert response.status_code == 200
        data = response.json()
        assert "risk_topics" in data
        expected_topics = ["cybersecurity", "supply_chain", "regulatory", "financial"]
        for topic in expected_topics:
            assert topic in data["risk_topics"]

    @patch('api.main.get_db_connection')
    @patch('api.main.Collection')
    def test_get_stats_success(self, mock_collection, mock_db_conn, client):
        """Test getting system statistics"""
        # Mock database connection
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock database queries
        mock_cursor.fetchone.side_effect = [
            (100,),  # total_filings
            (95,),   # processed_filings
            ("2024-01-01", "2024-12-31"),  # date_range
            (50,)    # unique_companies
        ]
        
        # Mock Milvus collection
        mock_collection_instance = Mock()
        mock_collection_instance.num_entities = 5000
        mock_collection.return_value = mock_collection_instance
        
        response = client.get("/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_filings"] == 100
        assert data["processed_filings"] == 95
        assert data["unique_companies"] == 50
        assert data["vector_count"] == 5000


class TestDatabaseFunctions:
    """Test database-related functions"""

    @patch('api.main.get_ssm_parameter')
    @patch('psycopg2.connect')
    def test_get_db_connection_success(self, mock_connect, mock_ssm):
        """Test successful database connection"""
        mock_ssm.side_effect = [
            'test-endpoint',
            'test-user',
            'test-password'
        ]
        mock_conn = Mock()
        mock_connect.return_value = mock_conn
        
        with patch('os.environ.get', return_value='dev'):
            conn = get_db_connection()
            assert conn == mock_conn
            mock_connect.assert_called_once_with(
                host='test-endpoint',
                database='risk_radar',
                user='test-user',
                password='test-password'
            )

    @patch('api.main.get_ssm_parameter')
    @patch('api.main.connections')
    def test_connect_to_milvus_success(self, mock_connections, mock_ssm):
        """Test successful Milvus connection"""
        mock_ssm.side_effect = ['localhost', '19530']
        
        with patch('os.environ.get', return_value='dev'):
            connect_to_milvus()
            mock_connections.connect.assert_called_once_with(
                alias="default",
                host='localhost',
                port=19530
            )


class TestEmbeddingFunctions:
    """Test embedding-related functions"""

    @patch('api.main.OpenAI')
    def test_generate_embedding_success(self, mock_openai_class):
        """Test successful embedding generation"""
        # Mock OpenAI client
        mock_client = Mock()
        mock_openai_class.return_value = mock_client
        
        # Mock embedding response
        mock_response = Mock()
        mock_response.data = [Mock(embedding=[0.1] * 1536)]
        mock_client.embeddings.create.return_value = mock_response
        
        with patch('api.main.openai.api_key', 'test-key'):
            result = generate_embedding("test text")
            assert len(result) == 1536
            assert result[0] == 0.1

    @patch('api.main.OpenAI')
    def test_generate_embedding_failure(self, mock_openai_class):
        """Test embedding generation failure"""
        mock_client = Mock()
        mock_openai_class.return_value = mock_client
        mock_client.embeddings.create.side_effect = Exception("API Error")
        
        with patch('api.main.openai.api_key', 'test-key'):
            with pytest.raises(Exception):
                generate_embedding("test text")


class TestSearchFunctions:
    """Test search-related functions"""

    @patch('api.main.Collection')
    def test_search_milvus_success(self, mock_collection_class):
        """Test successful Milvus search"""
        # Mock collection
        mock_collection = Mock()
        mock_collection_class.return_value = mock_collection
        
        # Mock search results
        mock_result = Mock()
        mock_result.entity = Mock()
        mock_result.entity.get.side_effect = lambda x: {
            'filing_id': 1,
            'chunk_text': 'Test chunk',
            'company_name': 'Test Company',
            'filing_date': '2024-01-15',
            'chunk_index': 0
        }.get(x)
        mock_result.score = 0.95
        
        mock_collection.search.return_value = [[mock_result]]
        
        query_embedding = [0.1] * 1536
        results = search_milvus(query_embedding, 10)
        
        assert len(results) == 1
        assert results[0].entity.get('company_name') == 'Test Company'

    @patch('api.main.get_db_connection')
    def test_search_bm25_pg_success(self, mock_db_conn):
        """Test successful PostgreSQL BM25 search"""
        # Mock database connection
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock query results
        mock_cursor.fetchall.return_value = [
            (1, 'Test Company', '0001234567', '2024-01-15', 'https://test.com', 'Test risk factors text', 0.85)
        ]
        
        results = search_bm25_pg("cybersecurity risks", 10)
        
        assert len(results) == 1
        assert results[0].company_name == 'Test Company'
        assert results[0].similarity_score == 0.85

    def test_hybrid_fuse_documents(self, sample_risk_factors):
        """Test hybrid fusion of dense and sparse results"""
        dense_results = sample_risk_factors[:1]
        sparse_results = sample_risk_factors[1:]
        
        fused = hybrid_fuse_documents(dense_results, sparse_results, 5)
        
        assert len(fused) <= 5
        assert len(fused) >= 1


class TestAnswerGeneration:
    """Test answer generation functions"""

    @patch('api.main.OpenAI')
    def test_generate_answer_success(self, mock_openai_class, sample_risk_factors):
        """Test successful answer generation"""
        mock_client = Mock()
        mock_openai_class.return_value = mock_client
        
        # Mock OpenAI response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Test answer about cybersecurity risks"
        mock_client.chat.completions.create.return_value = mock_response
        
        with patch('api.main.openai.api_key', 'test-key'):
            answer = generate_answer("What are cybersecurity risks?", sample_risk_factors)
            assert "Test answer about cybersecurity risks" == answer

    def test_generate_answer_no_results(self):
        """Test answer generation with no results"""
        answer = generate_answer("What are cybersecurity risks?", [])
        assert answer == "No relevant risk factors found for your query."

    @patch('api.main.OpenAI')
    @patch('api.main.instructor')
    def test_generate_structured_answer_success(self, mock_instructor, mock_openai_class, sample_risk_factors):
        """Test successful structured answer generation"""
        mock_client = Mock()
        mock_openai_class.return_value = mock_client
        mock_instructor.patch.return_value = mock_client
        
        # Mock structured response
        mock_structured = Mock()
        mock_structured.dict.return_value = {
            "question": "What are cybersecurity risks?",
            "answer": "Companies face various cybersecurity threats",
            "citations": []
        }
        mock_client.chat.completions.create.return_value = mock_structured
        
        with patch('api.main.openai.api_key', 'test-key'):
            result = generate_structured_answer("What are cybersecurity risks?", sample_risk_factors)
            assert result is not None
            assert "question" in result


class TestResultEnrichment:
    """Test result enrichment functions"""

    @patch('api.main.get_db_connection')
    def test_enrich_results_success(self, mock_db_conn):
        """Test successful result enrichment"""
        # Mock database connection
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn
        
        # Mock search result
        mock_search_result = Mock()
        mock_search_result.entity.get.side_effect = lambda x: {
            'filing_id': 1,
            'company_name': 'Test Company',
            'filing_date': '2024-01-15',
            'chunk_text': 'Test risk factors'
        }.get(x)
        mock_search_result.score = 0.95
        
        # Mock database query result
        mock_cursor.fetchone.return_value = ('TEST', 'https://test.com', ['cybersecurity'])
        
        results = enrich_results([mock_search_result])
        
        assert len(results) == 1
        assert results[0].company_ticker == 'TEST'
        assert results[0].filing_url == 'https://test.com'


class TestQueryEndpoint:
    """Test the main query endpoint"""

    @patch('api.main.generate_structured_answer')
    @patch('api.main.generate_answer')
    @patch('api.main.hybrid_fuse_documents')
    @patch('api.main.search_bm25_pg')
    @patch('api.main.enrich_results')
    @patch('api.main.search_milvus')
    @patch('api.main.generate_embedding')
    def test_query_endpoint_success(self, mock_gen_embedding, mock_search_milvus, 
                                  mock_enrich, mock_search_bm25, mock_hybrid_fuse,
                                  mock_gen_answer, mock_gen_structured, client, 
                                  sample_query_request, sample_risk_factors):
        """Test successful query processing"""
        # Setup mocks
        mock_gen_embedding.return_value = [0.1] * 1536
        mock_search_milvus.return_value = []
        mock_enrich.return_value = sample_risk_factors[:1]
        mock_search_bm25.return_value = sample_risk_factors[1:]
        mock_hybrid_fuse.return_value = sample_risk_factors
        mock_gen_answer.return_value = "Test answer"
        mock_gen_structured.return_value = {"structured": "answer"}
        
        # Make request
        response = client.post("/query", json=sample_query_request.dict())
        
        assert response.status_code == 200
        data = response.json()
        assert data["query"] == sample_query_request.query
        assert len(data["results"]) == 2
        assert data["generated_answer"] == "Test answer"
        assert data["structured"] == {"structured": "answer"}

    def test_query_endpoint_validation_error(self, client):
        """Test query endpoint with invalid request"""
        invalid_request = {"invalid": "data"}
        
        response = client.post("/query", json=invalid_request)
        assert response.status_code == 422

    @patch('api.main.generate_embedding')
    def test_query_endpoint_server_error(self, mock_gen_embedding, client, sample_query_request):
        """Test query endpoint with server error"""
        mock_gen_embedding.side_effect = Exception("Server error")
        
        response = client.post("/query", json=sample_query_request.dict())
        assert response.status_code == 500


class TestUtilityFunctions:
    """Test utility functions"""

    @patch('api.main.ssm_client')
    def test_get_ssm_parameter_success(self, mock_ssm_client):
        """Test successful SSM parameter retrieval"""
        from api.main import get_ssm_parameter
        
        mock_response = {
            'Parameter': {
                'Value': 'test-value'
            }
        }
        mock_ssm_client.get_parameter.return_value = mock_response
        
        result = get_ssm_parameter('/test/parameter')
        assert result == 'test-value'

    @patch('api.main.ssm_client')
    @patch('os.environ.get')
    def test_get_ssm_parameter_fallback(self, mock_env_get, mock_ssm_client):
        """Test SSM parameter fallback to environment variable"""
        from api.main import get_ssm_parameter
        
        mock_ssm_client.get_parameter.side_effect = Exception("SSM Error")
        mock_env_get.return_value = 'env-value'
        
        result = get_ssm_parameter('/test/parameter-name')
        assert result == 'env-value'

    def test_pydantic_models(self):
        """Test Pydantic model validation"""
        # Test QueryRequest
        query_data = {
            "query": "test query",
            "company_filter": ["Apple Inc"],
            "max_results": 10
        }
        query_request = QueryRequest(**query_data)
        assert query_request.query == "test query"
        assert query_request.max_results == 10
        
        # Test RiskFactor
        risk_data = {
            "company_name": "Test Company",
            "company_ticker": "TEST",
            "filing_date": "2024-01-15",
            "chunk_text": "Test risk text",
            "similarity_score": 0.95,
            "risk_topics": ["cybersecurity"],
            "filing_url": "https://test.com"
        }
        risk_factor = RiskFactor(**risk_data)
        assert risk_factor.company_name == "Test Company"
        assert risk_factor.similarity_score == 0.95


if __name__ == "__main__":
    pytest.main([__file__, "-v"])