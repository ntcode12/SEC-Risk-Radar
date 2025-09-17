"""
Shared pytest configuration and fixtures for the Risk Radar test suite.
"""

import pytest
import os
import tempfile
import json
from datetime import datetime
from unittest.mock import Mock, patch


@pytest.fixture(scope="session")
def test_environment():
    """Set up test environment variables"""
    original_env = os.environ.copy()
    
    # Set test environment variables
    test_env_vars = {
        'ENVIRONMENT': 'test',
        'MILVUS_HOST': 'localhost',
        'MILVUS_PORT': '19530',
        'AWS_DEFAULT_REGION': 'us-east-1'
    }
    
    for key, value in test_env_vars.items():
        os.environ[key] = value
    
    yield test_env_vars
    
    # Restore original environment
    os.environ.clear()
    os.environ.update(original_env)


@pytest.fixture
def mock_ssm_parameters():
    """Mock SSM parameter store responses"""
    parameters = {
        '/risk-radar/test/s3-bucket': 'test-risk-radar-bucket',
        '/risk-radar/test/rds-endpoint': 'test-db.amazonaws.com',
        '/risk-radar/test/db-username': 'test_user',
        '/risk-radar/test/db-password': 'test_password',
        '/risk-radar/test/openai-api-key': 'test-openai-key',
        '/risk-radar/test/milvus-host': 'localhost',
        '/risk-radar/test/milvus-port': '19530',
        '/risk-radar/test/sec-api-key': 'test-sec-key'
    }
    
    def mock_get_parameter(parameter_name):
        if parameter_name in parameters:
            return parameters[parameter_name]
        raise Exception(f"Parameter {parameter_name} not found")
    
    return mock_get_parameter


@pytest.fixture
def mock_database_connection():
    """Mock database connection and cursor"""
    mock_conn = Mock()
    mock_cursor = Mock()
    mock_conn.cursor.return_value = mock_cursor
    mock_cursor.fetchall.return_value = []
    mock_cursor.fetchone.return_value = None
    return mock_conn, mock_cursor


@pytest.fixture
def sample_company_data():
    """Sample company data for testing"""
    return {
        'name': 'Apple Inc',
        'cik': '0000320193',
        'ticker': 'AAPL',
        'sector': 'Technology'
    }


@pytest.fixture
def sample_filing_data():
    """Sample SEC filing data for testing"""
    return {
        'id': 1,
        'company_name': 'Apple Inc',
        'company_cik': '0000320193',
        'company_ticker': 'AAPL',
        'filing_date': '2024-01-29',
        'accession_number': '0000320193-24-000007',
        'filing_url': 'https://www.sec.gov/test',
        'risk_factors_text': 'We face cybersecurity risks including data breaches and malware attacks. Supply chain disruptions may impact our operations.',
        'risk_topics': ['cybersecurity', 'supply_chain'],
        'embedding_generated': False
    }


@pytest.fixture
def sample_risk_factor():
    """Sample risk factor data for testing"""
    from api.main import RiskFactor
    return RiskFactor(
        company_name="Apple Inc",
        company_ticker="AAPL",
        filing_date="2024-01-29",
        chunk_text="We face cybersecurity risks including data breaches and malware attacks.",
        similarity_score=0.95,
        risk_topics=["cybersecurity"],
        filing_url="https://www.sec.gov/test"
    )


@pytest.fixture
def sample_embedding():
    """Sample embedding vector for testing"""
    return [0.1] * 1536  # OpenAI ada-002 dimension


@pytest.fixture
def sample_json_filing():
    """Sample JSON filing content"""
    return {
        "company_name": "Apple Inc",
        "company_cik": "0000320193",
        "company_ticker": "AAPL",
        "filing_date": "2024-01-29",
        "accession_number": "0000320193-24-000007",
        "filing_url": "https://www.sec.gov/test",
        "extraction_date": datetime.now().isoformat(),
        "risk_factors_text": "We face significant cybersecurity risks including data breaches, malware attacks, and unauthorized access to our systems. These risks could result in financial losses, regulatory penalties, and damage to our reputation."
    }


@pytest.fixture
def mock_openai_response():
    """Mock OpenAI API response"""
    return {
        'data': [
            {
                'embedding': [0.1] * 1536,
                'index': 0
            }
        ]
    }


@pytest.fixture
def mock_milvus_search_result():
    """Mock Milvus search result"""
    mock_result = Mock()
    mock_result.entity = Mock()
    mock_result.entity.get.side_effect = lambda x: {
        'filing_id': 1,
        'chunk_text': 'We face cybersecurity risks including data breaches.',
        'company_name': 'Apple Inc',
        'filing_date': '2024-01-29',
        'chunk_index': 0
    }.get(x)
    mock_result.score = 0.95
    return mock_result


@pytest.fixture
def temporary_test_file():
    """Create a temporary file for testing"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        test_data = {
            "test": "data",
            "timestamp": datetime.now().isoformat()
        }
        json.dump(test_data, f)
        temp_path = f.name
    
    yield temp_path
    
    # Cleanup
    try:
        os.unlink(temp_path)
    except OSError:
        pass


@pytest.fixture
def mock_s3_client():
    """Mock S3 client for testing"""
    mock_client = Mock()
    
    # Mock common S3 operations
    mock_client.put_object.return_value = {'ETag': 'test-etag'}
    mock_client.get_object.return_value = {
        'Body': Mock(read=lambda: json.dumps({'test': 'data'}).encode())
    }
    mock_client.list_objects_v2.return_value = {
        'Contents': [{'Key': 'test-key', 'LastModified': datetime.now()}]
    }
    
    return mock_client


@pytest.fixture
def mock_lambda_context():
    """Mock AWS Lambda context"""
    context = Mock()
    context.function_name = "test-function"
    context.function_version = "1.0"
    context.invoked_function_arn = "arn:aws:lambda:us-east-1:123456789012:function:test"
    context.memory_limit_in_mb = 512
    context.remaining_time_in_millis = lambda: 300000
    context.log_group_name = "/aws/lambda/test-function"
    context.log_stream_name = "2024/01/29/test-stream"
    context.aws_request_id = "test-request-id"
    return context


@pytest.fixture(autouse=True)
def mock_logging():
    """Mock logging to reduce test output noise"""
    with patch('logging.getLogger') as mock_logger:
        mock_logger_instance = Mock()
        mock_logger.return_value = mock_logger_instance
        yield mock_logger_instance


@pytest.fixture
def sample_query_request():
    """Sample query request for API testing"""
    return {
        "query": "What are the cybersecurity risks for technology companies?",
        "company_filter": ["Apple Inc", "Microsoft Corporation"],
        "date_filter": "2024-01-01",
        "risk_topic_filter": ["cybersecurity"],
        "max_results": 10
    }


@pytest.fixture
def sample_companies_list():
    """Sample list of companies for testing"""
    return [
        {"name": "Apple Inc", "ticker": "AAPL", "cik": "0000320193"},
        {"name": "Microsoft Corporation", "ticker": "MSFT", "cik": "0000789019"},
        {"name": "Alphabet Inc", "ticker": "GOOGL", "cik": "0001652044"},
        {"name": "Amazon.com Inc", "ticker": "AMZN", "cik": "0001018724"},
        {"name": "Tesla Inc", "ticker": "TSLA", "cik": "0001318605"}
    ]


@pytest.fixture
def sample_metrics_data():
    """Sample metrics data for testing"""
    return {
        "chunk_index": 0,
        "materiality": 75.5,
        "materiality_components": {
            "specificity": 80.0,
            "quantified_impact": 60.0,
            "timeframe": 70.0,
            "controls": 90.0
        },
        "materiality_rationale": {
            "specificity_boilerplate_ratio": 0.15,
            "quantified_features": ["currency", "percent"],
            "timeframe_signals": True,
            "controls_signals": True
        },
        "materiality_citations": [
            "Cybersecurity breaches could cost $50 million annually."
        ],
        "novelty_percent": 85.2
    }


@pytest.fixture
def sample_semantic_diff():
    """Sample semantic diff data for testing"""
    return {
        "current": [
            {
                "index": 0,
                "text": "We face new cybersecurity challenges.",
                "best_match_index": 0,
                "similarity": 0.75,
                "label": "modified"
            },
            {
                "index": 1,
                "text": "Supply chain risks have increased.",
                "best_match_index": -1,
                "similarity": 0.0,
                "label": "added"
            }
        ],
        "removed": [
            {
                "index": 0,
                "text": "Previous risk that no longer applies.",
                "best_match_index": -1,
                "similarity": 0.0,
                "label": "removed"
            }
        ],
        "summary": {
            "added": 1,
            "modified": 1,
            "unchanged": 0,
            "removed": 1,
            "total_current": 2,
            "total_prior": 1
        },
        "thresholds": {
            "unchanged": 0.85,
            "modified": 0.60
        }
    }


@pytest.fixture
def sample_boilerplate_data():
    """Sample boilerplate n-grams data for testing"""
    return {
        "we may face": 0.95,
        "various risks that": 0.90,
        "could potentially impact": 0.88,
        "our business operations": 0.92,
        "risks and uncertainties": 0.94,
        "forward looking statements": 0.98
    }


# Test markers for different test categories
pytest.mark.unit = pytest.mark.unit
pytest.mark.integration = pytest.mark.integration
pytest.mark.slow = pytest.mark.slow
pytest.mark.api = pytest.mark.api
pytest.mark.etl = pytest.mark.etl
pytest.mark.lambda_function = pytest.mark.lambda_function


def pytest_configure(config):
    """Configure pytest with custom markers"""
    config.addinivalue_line("markers", "unit: mark test as a unit test")
    config.addinivalue_line("markers", "integration: mark test as an integration test")
    config.addinivalue_line("markers", "slow: mark test as slow running")
    config.addinivalue_line("markers", "api: mark test as API test")
    config.addinivalue_line("markers", "etl: mark test as ETL test")
    config.addinivalue_line("markers", "lambda_function: mark test as Lambda function test")


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers based on file paths"""
    for item in items:
        # Add markers based on test file names
        if "test_main_api" in item.nodeid:
            item.add_marker(pytest.mark.api)
            item.add_marker(pytest.mark.unit)
        elif "test_api_integration" in item.nodeid:
            item.add_marker(pytest.mark.api)
            item.add_marker(pytest.mark.integration)
        elif "test_sec_ingestion" in item.nodeid:
            item.add_marker(pytest.mark.lambda_function)
            item.add_marker(pytest.mark.unit)
        elif "test_embedding_generation" in item.nodeid:
            item.add_marker(pytest.mark.lambda_function)
            item.add_marker(pytest.mark.unit)
        elif "test_etl_job" in item.nodeid:
            item.add_marker(pytest.mark.etl)
            item.add_marker(pytest.mark.unit)
        elif "test_integration" in item.nodeid:
            item.add_marker(pytest.mark.integration)
            item.add_marker(pytest.mark.slow)