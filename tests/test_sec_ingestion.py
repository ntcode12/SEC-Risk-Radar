import pytest
from unittest.mock import Mock, patch, MagicMock
import json
import requests
from datetime import datetime, timedelta
from bs4 import BeautifulSoup

from terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion import (
    lambda_handler, get_sp100_companies, get_company_filings, store_filing,
    extract_risk_factors, clean_risk_text, split_into_sentences, get_ssm_parameter
)


class TestSECIngestion:
    """Test cases for SEC ingestion Lambda function"""

    @pytest.fixture
    def mock_context(self):
        """Mock Lambda context"""
        context = MagicMock()
        context.function_name = "test-function"
        context.function_version = "1.0"
        context.invoked_function_arn = "arn:aws:lambda:us-east-1:123456789012:function:test"
        context.memory_limit_in_mb = 128
        context.remaining_time_in_millis = lambda: 30000
        return context

    @pytest.fixture
    def sample_sp100_companies(self):
        """Sample S&P 100 companies data"""
        return [
            {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'},
            {'name': 'Microsoft Corporation', 'cik': '0000789019', 'ticker': 'MSFT'}
        ]

    @pytest.fixture
    def sample_filing_data(self):
        """Sample SEC filing data"""
        return {
            'accessionNumber': '0000320193-24-000007',
            'filingDate': '2024-01-29',
            'form': '10-K',
            'primaryDocument': '10-k.htm'
        }

    @pytest.fixture
    def sample_html_content(self):
        """Sample HTML content with risk factors"""
        return """
        <html>
            <body>
                <div>
                    <h2>Item 1A. Risk Factors</h2>
                    <p>We face cybersecurity risks including data breaches and malware attacks.</p>
                    <p>Supply chain disruptions may impact our operations and revenue.</p>
                    <p>Regulatory changes could affect our business model and profitability.</p>
                </div>
            </body>
        </html>
        """

    def test_get_sp100_companies(self, sample_sp100_companies):
        """Test getting S&P 100 companies list"""
        companies = get_sp100_companies()
        
        assert isinstance(companies, list)
        assert len(companies) > 0
        
        # Check structure of first company
        company = companies[0]
        assert 'name' in company
        assert 'cik' in company
        assert 'ticker' in company
        assert len(company['cik']) == 10  # CIK should be 10 digits

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.requests.get')
    def test_get_company_filings_success(self, mock_get, sample_filing_data):
        """Test successful retrieval of company filings"""
        # Mock SEC API response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            'filings': {
                'recent': {
                    'accessionNumber': ['0000320193-24-000007', '0000320193-24-000006'],
                    'filingDate': ['2024-01-29', '2024-01-15'],
                    'form': ['10-K', '10-Q'],
                    'primaryDocument': ['10-k.htm', '10-q.htm']
                }
            }
        }
        mock_get.return_value = mock_response
        
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 2, 1)
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
            filings = get_company_filings('0000320193', start_date, end_date)
        
        assert len(filings) == 2
        assert filings[0]['form'] == '10-K'
        assert filings[0]['accessionNumber'] == '0000320193-24-000007'

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.requests.get')
    def test_get_company_filings_no_data(self, mock_get):
        """Test company filings with no data in date range"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            'filings': {
                'recent': {
                    'accessionNumber': ['0000320193-23-000007'],
                    'filingDate': ['2023-01-29'],
                    'form': ['10-K'],
                    'primaryDocument': ['10-k.htm']
                }
            }
        }
        mock_get.return_value = mock_response
        
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 2, 1)
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
            filings = get_company_filings('0000320193', start_date, end_date)
        
        assert len(filings) == 0

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.requests.get')
    def test_get_company_filings_api_error(self, mock_get):
        """Test handling of SEC API errors"""
        mock_get.side_effect = requests.exceptions.RequestException("API Error")
        
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 2, 1)
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
            with pytest.raises(requests.exceptions.RequestException):
                get_company_filings('0000320193', start_date, end_date)

    def test_extract_risk_factors_with_section(self, sample_html_content):
        """Test extracting risk factors from HTML with proper section"""
        soup = BeautifulSoup(sample_html_content, 'html.parser')
        risk_factors = extract_risk_factors(soup)
        
        assert risk_factors is not None
        assert "cybersecurity risks" in risk_factors
        assert "Supply chain disruptions" in risk_factors

    def test_extract_risk_factors_no_section(self):
        """Test extracting risk factors from HTML without proper section"""
        html_content = """
        <html>
            <body>
                <p>This filing discusses various risks including market volatility.</p>
            </body>
        </html>
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        risk_factors = extract_risk_factors(soup)
        
        assert risk_factors is not None
        assert "risk" in risk_factors.lower()

    def test_extract_risk_factors_no_content(self):
        """Test extracting risk factors from empty HTML"""
        html_content = "<html><body></body></html>"
        soup = BeautifulSoup(html_content, 'html.parser')
        risk_factors = extract_risk_factors(soup)
        
        assert risk_factors is None

    def test_clean_risk_text_basic(self):
        """Test basic text cleaning functionality"""
        raw_text = """
        Table of Contents
        
        ITEM 1A. RISK FACTORS
        
        We face significant cybersecurity risks[1] including data breaches and malware attacks.
        Our operations depend on critical systems that could be compromised.
        
        Page 15
        """
        
        cleaned = clean_risk_text(raw_text)
        
        # Should remove headers and page numbers
        assert "Table of Contents" not in cleaned
        assert "ITEM 1A. RISK FACTORS" not in cleaned
        assert "Page 15" not in cleaned
        
        # Should remove footnote markers
        assert "[1]" not in cleaned
        
        # Should preserve content
        assert "cybersecurity risks" in cleaned
        assert "malware attacks" in cleaned

    def test_clean_risk_text_hyphenated_words(self):
        """Test handling of hyphenated line breaks"""
        raw_text = "We face invest-\nment risks that could impact our busi-\nness operations."
        
        cleaned = clean_risk_text(raw_text)
        
        assert "investment risks" in cleaned
        assert "business operations" in cleaned
        assert "invest-\n" not in cleaned

    def test_split_into_sentences(self):
        """Test sentence splitting functionality"""
        text = "We face risks. These include cybersecurity threats. Our Co. operates globally."
        
        sentences = split_into_sentences(text)
        
        assert len(sentences) == 3
        assert sentences[0] == "We face risks."
        assert sentences[1] == "These include cybersecurity threats."
        assert sentences[2] == "Our Co. operates globally."

    def test_split_into_sentences_abbreviations(self):
        """Test sentence splitting with abbreviations"""
        text = "We work with U.S. regulators. Dr. Smith leads our research. The Co. is expanding."
        
        sentences = split_into_sentences(text)
        
        # Should not split on abbreviations
        assert "U.S." in sentences[0]
        assert "Dr. Smith" in sentences[1]

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.s3_client')
    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.requests.get')
    def test_store_filing_success(self, mock_get, mock_s3, sample_html_content, sample_filing_data):
        """Test successful filing storage"""
        # Mock HTML response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.raise_for_status.return_value = None
        mock_response.content = sample_html_content.encode('utf-8')
        mock_get.return_value = mock_response
        
        # Mock S3 client
        mock_s3.put_object.return_value = {'ETag': 'test-etag'}
        
        company = {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'}
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.s3_bucket', 'test-bucket'):
            with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
                store_filing(company, sample_filing_data)
        
        # Verify S3 put_object was called
        mock_s3.put_object.assert_called_once()
        call_args = mock_s3.put_object.call_args
        
        assert call_args[1]['Bucket'] == 'test-bucket'
        assert 'raw/0000320193/2024-01-29/' in call_args[1]['Key']
        assert call_args[1]['ContentType'] == 'application/json'
        
        # Verify metadata content
        body_data = json.loads(call_args[1]['Body'])
        assert body_data['company_name'] == 'Apple Inc'
        assert body_data['company_ticker'] == 'AAPL'
        assert 'risk_factors_text' in body_data

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.requests.get')
    def test_store_filing_http_error(self, mock_get):
        """Test filing storage with HTTP error"""
        mock_get.side_effect = requests.exceptions.HTTPError("404 Not Found")
        
        company = {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'}
        filing = {'accessionNumber': 'test', 'filingDate': '2024-01-01', 'primaryDocument': 'test.htm'}
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
            with pytest.raises(requests.exceptions.HTTPError):
                store_filing(company, filing)

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.ssm_client')
    def test_get_ssm_parameter_success(self, mock_ssm):
        """Test successful SSM parameter retrieval"""
        mock_response = {
            'Parameter': {
                'Value': 'test-value'
            }
        }
        mock_ssm.get_parameter.return_value = mock_response
        
        result = get_ssm_parameter('/test/parameter')
        assert result == 'test-value'

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.ssm_client')
    def test_get_ssm_parameter_error(self, mock_ssm):
        """Test SSM parameter retrieval error"""
        mock_ssm.get_parameter.side_effect = Exception("Parameter not found")
        
        with pytest.raises(Exception):
            get_ssm_parameter('/test/parameter')

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_sp100_companies')
    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_company_filings')
    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.store_filing')
    def test_lambda_handler_success(self, mock_store, mock_get_filings, mock_get_companies, mock_context):
        """Test successful lambda handler execution"""
        # Setup mocks
        mock_get_companies.return_value = [
            {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'}
        ]
        mock_get_filings.return_value = [
            {'form': '10-K', 'filingDate': '2024-01-29', 'accessionNumber': 'test'}
        ]
        mock_store.return_value = None
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.s3_bucket', 'test-bucket'):
            with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
                response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 200
        assert 'SEC ingestion completed successfully' in response['body']

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_sp100_companies')
    def test_lambda_handler_error(self, mock_get_companies, mock_context):
        """Test lambda handler with error"""
        mock_get_companies.side_effect = Exception("Test error")
        
        response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 500
        assert 'Error:' in response['body']

    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_company_filings')
    @patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_sp100_companies')
    def test_lambda_handler_company_error(self, mock_get_companies, mock_get_filings, mock_context):
        """Test lambda handler with individual company processing error"""
        mock_get_companies.return_value = [
            {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'},
            {'name': 'Microsoft Corporation', 'cik': '0000789019', 'ticker': 'MSFT'}
        ]
        mock_get_filings.side_effect = [Exception("Error with Apple"), []]
        
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.s3_bucket', 'test-bucket'):
            with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.sec_api_key', 'test-key'):
                response = lambda_handler({}, mock_context)
        
        # Should still succeed overall even if one company fails
        assert response['statusCode'] == 200

    def test_lambda_handler_environment_variables(self, mock_context):
        """Test lambda handler with missing environment variables"""
        with patch('terraform.modules.lambda.lambda_functions.sec_ingestion.sec_ingestion.get_ssm_parameter') as mock_ssm:
            mock_ssm.side_effect = Exception("SSM parameter not found")
            
            response = lambda_handler({}, mock_context)
            assert response['statusCode'] == 500


class TestTextProcessing:
    """Test text processing utilities"""

    def test_clean_risk_text_comprehensive(self):
        """Test comprehensive text cleaning"""
        raw_text = """
        Table of Contents
        
        ITEM 1A. RISK FACTORS
        
        We face signifi-
        cant cybersecurity risks[1] including data breaches(2) and malware attacks.
        
        Our operations depend on critical 
        systems that could be 
        compromised.The company must address these issues.
        
        Page 15 of 200
        """
        
        cleaned = clean_risk_text(raw_text)
        
        # Test specific cleaning features
        assert "significant cybersecurity risks" in cleaned
        assert "[1]" not in cleaned
        assert "(2)" not in cleaned
        assert "Table of Contents" not in cleaned
        assert "Page 15" not in cleaned
        assert "compromised. The company" in cleaned  # Sentence boundary fix

    def test_clean_risk_text_edge_cases(self):
        """Test edge cases in text cleaning"""
        # Empty text
        assert clean_risk_text("") == ""
        assert clean_risk_text(None) == ""
        
        # Text with only headers
        header_only = "Table of Contents\nITEM 1A. RISK FACTORS\nPage 1"
        cleaned = clean_risk_text(header_only)
        assert len(cleaned.strip()) == 0

    def test_split_sentences_edge_cases(self):
        """Test edge cases in sentence splitting"""
        # Empty text
        assert split_into_sentences("") == []
        
        # Single sentence
        assert split_into_sentences("Single sentence.") == ["Single sentence."]
        
        # No punctuation
        result = split_into_sentences("No punctuation here")
        assert len(result) == 1

    def test_text_normalization(self):
        """Test text normalization in cleaning"""
        text_with_unicode = "We face risks\xa0including cyber\u2013security threats."
        cleaned = clean_risk_text(text_with_unicode)
        
        # Should normalize unicode characters
        assert "\xa0" not in cleaned
        assert "cyber security" in cleaned or "cyber-security" in cleaned


if __name__ == "__main__":
    pytest.main([__file__, "-v"])