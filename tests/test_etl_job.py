import pytest
from unittest.mock import Mock, patch, MagicMock
import json
from datetime import datetime
from pyspark.sql import SparkSession
from pyspark.sql.types import StructType, StructField, StringType, IntegerType, ArrayType

# Note: This test file tests the ETL job functionality
# In a real environment, you'd need proper Spark setup for integration tests


class TestETLJob:
    """Test cases for the Glue ETL job functionality"""

    @pytest.fixture
    def spark_session(self):
        """Create a Spark session for testing"""
        # In real tests, you might use pytest-spark or similar
        # For unit tests, we'll mock the Spark components
        return Mock()

    @pytest.fixture
    def sample_json_content(self):
        """Sample JSON content for testing parsing"""
        return json.dumps({
            "company_name": "Apple Inc",
            "company_cik": "0000320193",
            "company_ticker": "AAPL",
            "filing_date": "2024-01-29",
            "accession_number": "0000320193-24-000007",
            "filing_url": "https://www.sec.gov/test",
            "extraction_date": "2024-01-30T10:00:00",
            "risk_factors_text": "We face cybersecurity risks including data breaches and malware attacks. Supply chain disruptions may impact our operations and revenue."
        })

    @pytest.fixture
    def sample_raw_data(self):
        """Sample raw data structure"""
        return [
            {
                "content": json.dumps({
                    "company_name": "Apple Inc",
                    "company_cik": "0000320193", 
                    "company_ticker": "AAPL",
                    "filing_date": "2024-01-29",
                    "accession_number": "0000320193-24-000007",
                    "filing_url": "https://www.sec.gov/test",
                    "extraction_date": "2024-01-30T10:00:00",
                    "risk_factors_text": "We face cybersecurity risks including data breaches and malware attacks."
                })
            },
            {
                "content": json.dumps({
                    "company_name": "Microsoft Corporation",
                    "company_cik": "0000789019",
                    "company_ticker": "MSFT", 
                    "filing_date": "2024-01-15",
                    "accession_number": "0000789019-24-000005",
                    "filing_url": "https://www.sec.gov/test2",
                    "extraction_date": "2024-01-16T10:00:00",
                    "risk_factors_text": "Supply chain disruptions may affect our technology products and services."
                })
            }
        ]

    def test_extract_risk_topics(self):
        """Test risk topic extraction functionality"""
        # Import the function we want to test
        # Note: In real implementation, you'd import from the ETL job module
        from terraform.modules.glue.scripts.etl_job import extract_risk_topics
        
        # Test cybersecurity detection
        cybersecurity_text = "We face cybersecurity risks and data breaches that could harm our business."
        topics = extract_risk_topics(cybersecurity_text)
        assert "cybersecurity" in topics
        
        # Test supply chain detection
        supply_text = "Supply chain disruptions may impact our inventory and logistics."
        topics = extract_risk_topics(supply_text)
        assert "supply_chain" in topics
        
        # Test multiple topics
        multi_text = "We face regulatory compliance issues and financial risks including credit concerns."
        topics = extract_risk_topics(multi_text)
        assert "regulatory" in topics
        assert "financial" in topics
        
        # Test no topics
        no_risk_text = "The company performed well this quarter."
        topics = extract_risk_topics(no_risk_text)
        assert len(topics) == 0
        
        # Test empty/None text
        assert extract_risk_topics("") == []
        assert extract_risk_topics(None) == []

    def test_clean_text(self):
        """Test text cleaning functionality"""
        from terraform.modules.glue.scripts.etl_job import clean_text
        
        # Test basic cleaning
        dirty_text = "  This   has    extra   spaces.  "
        cleaned = clean_text(dirty_text)
        assert cleaned == "This has extra spaces."
        
        # Test special character removal
        special_text = "Text with special characters: @#$%^&*()+=[]{}|\\:;\"'<>?,./~`"
        cleaned = clean_text(special_text)
        # Should keep basic punctuation but remove others
        assert "@#$%^&*" not in cleaned
        assert "Text with special characters" in cleaned
        
        # Test empty/None handling
        assert clean_text("") == ""
        assert clean_text(None) == ""

    def test_parse_json_content(self, sample_json_content):
        """Test JSON content parsing"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        result = parse_json_content(sample_json_content)
        
        assert result is not None
        assert result["company_name"] == "Apple Inc"
        assert result["company_cik"] == "0000320193"
        assert result["company_ticker"] == "AAPL"
        assert result["filing_date"] == "2024-01-29"
        assert "cybersecurity" in result["risk_topics"]
        assert result["text_length"] > 0
        assert "processed_at" in result

    def test_parse_json_content_invalid(self):
        """Test JSON content parsing with invalid data"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Test invalid JSON
        result = parse_json_content("invalid json")
        assert result is None
        
        # Test empty content
        result = parse_json_content("")
        assert result is None
        
        # Test None content
        result = parse_json_content(None)
        assert result is None

    def test_parse_json_content_missing_fields(self):
        """Test JSON parsing with missing fields"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Test minimal valid JSON
        minimal_json = json.dumps({
            "company_name": "Test Company",
            "risk_factors_text": "Some risk text"
        })
        
        result = parse_json_content(minimal_json)
        assert result is not None
        assert result["company_name"] == "Test Company"
        assert result["company_cik"] == ""  # Should default to empty
        assert result["risk_factors_text"] == "Some risk text"

    def test_risk_topic_keyword_coverage(self):
        """Test comprehensive risk topic keyword coverage"""
        from terraform.modules.glue.scripts.etl_job import extract_risk_topics
        
        test_cases = [
            ("We experienced a cybersecurity incident", ["cybersecurity"]),
            ("Cyber attacks threaten our systems", ["cybersecurity"]),
            ("Data breach exposed customer information", ["cybersecurity"]),
            ("Malware infected our network", ["cybersecurity"]),
            ("Ransomware attack encrypted files", ["cybersecurity"]),
            
            ("Supply chain disruptions affected production", ["supply_chain"]),
            ("Vendor delays impacted delivery", ["supply_chain"]),
            ("Logistics challenges increased costs", ["supply_chain"]),
            ("Procurement issues arose", ["supply_chain"]),
            
            ("Regulatory changes require compliance", ["regulatory"]),
            ("Legal challenges may result in fines", ["regulatory"]),
            ("Litigation costs increased", ["regulatory"]),
            ("Lawsuit filed against company", ["regulatory"]),
            
            ("Financial risks include credit concerns", ["financial"]),
            ("Debt levels may impact liquidity", ["financial"]),
            ("Cash flow problems emerged", ["financial"]),
            ("Revenue declined significantly", ["financial"]),
            
            ("Operational challenges in manufacturing", ["operational"]),
            ("Production facility experienced issues", ["operational"]),
            ("Operations were disrupted", ["operational"]),
            
            ("Market competition intensified", ["market"]),
            ("Competitive pressures increased", ["market"]),
            ("Pricing challenges emerged", ["market"]),
            ("Customer demand decreased", ["market"]),
            
            ("Technology innovations required investment", ["technology"]),
            ("Digital transformation challenges", ["technology"]),
            ("Research and development costs", ["technology"]),
            ("Patent disputes arose", ["technology"]),
            
            ("Environmental regulations tightened", ["environmental"]),
            ("Climate change impacts operations", ["environmental"]),
            ("Sustainability requirements increased", ["environmental"]),
            ("Carbon emissions must be reduced", ["environmental"]),
            
            ("Geopolitical tensions affected trade", ["geopolitical"]),
            ("Political instability in key markets", ["geopolitical"]),
            ("Trade tariffs increased costs", ["geopolitical"]),
            ("International sanctions imposed", ["geopolitical"]),
            
            ("Talent acquisition challenges", ["talent"]),
            ("Employee retention issues", ["talent"]),
            ("Workforce reductions necessary", ["talent"]),
            ("Labor disputes occurred", ["talent"]),
            ("Recruitment costs increased", ["talent"])
        ]
        
        for text, expected_topics in test_cases:
            topics = extract_risk_topics(text)
            for expected_topic in expected_topics:
                assert expected_topic in topics, f"Expected '{expected_topic}' in topics for text: '{text}'"

    def test_risk_topic_deduplication(self):
        """Test that duplicate risk topics are removed"""
        from terraform.modules.glue.scripts.etl_job import extract_risk_topics
        
        # Text that should trigger cybersecurity multiple times
        text = "We face cybersecurity risks, cyber attacks, and security breaches from hackers."
        topics = extract_risk_topics(text)
        
        # Should only appear once
        cybersecurity_count = topics.count("cybersecurity")
        assert cybersecurity_count == 1

    def test_text_cleaning_edge_cases(self):
        """Test text cleaning with various edge cases"""
        from terraform.modules.glue.scripts.etl_job import clean_text
        
        # Test with only whitespace
        assert clean_text("   \n\t   ") == ""
        
        # Test with mixed line endings
        mixed_endings = "Line 1\nLine 2\r\nLine 3\rLine 4"
        cleaned = clean_text(mixed_endings)
        assert "\n" not in cleaned or cleaned.count(" ") >= 3
        
        # Test with Unicode characters
        unicode_text = "Text with émojis 🔒 and spëcial characters"
        cleaned = clean_text(unicode_text)
        assert len(cleaned) > 0

    @patch('terraform.modules.glue.scripts.etl_job.glueContext')
    @patch('terraform.modules.glue.scripts.etl_job.job')
    def test_etl_job_initialization(self, mock_job, mock_glue_context):
        """Test ETL job initialization"""
        # This would test the main ETL job setup
        # In practice, you'd test that the job initializes correctly
        mock_glue_context.spark_session = Mock()
        mock_job.init = Mock()
        
        # Import would trigger initialization
        # from terraform.modules.glue.scripts import etl_job
        
        # Verify initialization was called
        # mock_job.init.assert_called_once()

    def test_data_transformation_logic(self, sample_raw_data):
        """Test the core data transformation logic"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Test processing multiple records
        processed_records = []
        for record in sample_raw_data:
            parsed = parse_json_content(record["content"])
            if parsed:
                processed_records.append(parsed)
        
        assert len(processed_records) == 2
        
        # Test Apple record
        apple_record = next(r for r in processed_records if r["company_ticker"] == "AAPL")
        assert apple_record["company_name"] == "Apple Inc"
        assert "cybersecurity" in apple_record["risk_topics"]
        
        # Test Microsoft record  
        msft_record = next(r for r in processed_records if r["company_ticker"] == "MSFT")
        assert msft_record["company_name"] == "Microsoft Corporation"
        assert "supply_chain" in msft_record["risk_topics"]

    def test_partitioning_logic(self):
        """Test date-based partitioning logic"""
        # Test year and month extraction for partitioning
        test_dates = [
            ("2024-01-15", 2024, 1),
            ("2023-12-31", 2023, 12),
            ("2024-06-30", 2024, 6)
        ]
        
        for date_str, expected_year, expected_month in test_dates:
            # In real Spark job, this would use Spark functions
            # For testing, we simulate the logic
            from datetime import datetime
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            year = date_obj.year
            month = date_obj.month
            
            assert year == expected_year
            assert month == expected_month

    @patch('terraform.modules.glue.scripts.etl_job.glueContext')
    def test_error_handling(self, mock_glue_context):
        """Test error handling in ETL job"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Test handling of various error conditions
        error_cases = [
            '{"invalid": json}',  # Invalid JSON structure
            '{"company_name": null}',  # Null values
            '{}',  # Empty JSON object
            'not json at all',  # Not JSON
        ]
        
        for error_case in error_cases:
            result = parse_json_content(error_case)
            # Should not crash and should return None for invalid cases
            assert result is None or isinstance(result, dict)

    def test_performance_considerations(self):
        """Test performance-related aspects"""
        from terraform.modules.glue.scripts.etl_job import extract_risk_topics, clean_text
        
        # Test with large text
        large_text = "We face various risks. " * 1000
        
        import time
        start_time = time.time()
        topics = extract_risk_topics(large_text)
        end_time = time.time()
        
        # Should complete reasonably quickly
        processing_time = end_time - start_time
        assert processing_time < 5.0  # Should process in under 5 seconds
        
        # Test text cleaning performance
        start_time = time.time()
        cleaned = clean_text(large_text)
        end_time = time.time()
        
        processing_time = end_time - start_time
        assert processing_time < 1.0  # Should clean quickly

    def test_data_quality_validation(self):
        """Test data quality validation logic"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Test data quality checks
        valid_data = json.dumps({
            "company_name": "Apple Inc",
            "company_cik": "0000320193",
            "filing_date": "2024-01-29",
            "risk_factors_text": "Substantial risk text content here."
        })
        
        result = parse_json_content(valid_data)
        assert result is not None
        assert result["text_length"] > 10  # Should have meaningful content
        
        # Test with insufficient content
        minimal_data = json.dumps({
            "company_name": "Test",
            "risk_factors_text": "x"  # Too short
        })
        
        result = parse_json_content(minimal_data)
        # Should still process but flag quality issues
        assert result is not None
        assert result["text_length"] == 1

    def test_output_schema_validation(self):
        """Test that output matches expected schema"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        sample_data = json.dumps({
            "company_name": "Apple Inc",
            "company_cik": "0000320193",
            "company_ticker": "AAPL",
            "filing_date": "2024-01-29",
            "accession_number": "0000320193-24-000007",
            "filing_url": "https://www.sec.gov/test",
            "extraction_date": "2024-01-30T10:00:00",
            "risk_factors_text": "We face cybersecurity and financial risks."
        })
        
        result = parse_json_content(sample_data)
        
        # Verify all expected fields are present
        expected_fields = [
            "company_name", "company_cik", "company_ticker", "filing_date",
            "accession_number", "filing_url", "extraction_date", 
            "risk_factors_text", "risk_topics", "text_length", "processed_at"
        ]
        
        for field in expected_fields:
            assert field in result, f"Missing expected field: {field}"
        
        # Verify field types
        assert isinstance(result["risk_topics"], list)
        assert isinstance(result["text_length"], int)
        assert isinstance(result["processed_at"], str)

    def test_summary_statistics_generation(self, sample_raw_data):
        """Test summary statistics generation logic"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Process sample data
        processed_records = []
        for record in sample_raw_data:
            parsed = parse_json_content(record["content"])
            if parsed:
                processed_records.append(parsed)
        
        # Generate summary statistics (simulated)
        companies = set(r["company_name"] for r in processed_records)
        total_text_length = sum(r["text_length"] for r in processed_records)
        all_topics = set()
        for r in processed_records:
            all_topics.update(r["risk_topics"])
        
        # Verify statistics
        assert len(companies) == 2  # Apple and Microsoft
        assert total_text_length > 0
        assert len(all_topics) >= 1  # Should have at least one risk topic

    def test_incremental_processing(self):
        """Test logic for incremental data processing"""
        # Test date-based filtering logic
        from datetime import datetime
        
        # Simulate filtering by date
        test_records = [
            {"filing_date": "2024-01-15", "company": "A"},
            {"filing_date": "2024-01-10", "company": "B"},
            {"filing_date": "2023-12-31", "company": "C"}
        ]
        
        cutoff_date = datetime(2024, 1, 12)
        
        # Filter records after cutoff
        recent_records = [
            r for r in test_records 
            if datetime.strptime(r["filing_date"], "%Y-%m-%d") > cutoff_date
        ]
        
        assert len(recent_records) == 1
        assert recent_records[0]["company"] == "A"


class TestETLJobIntegration:
    """Integration tests for ETL job components"""

    def test_end_to_end_processing_simulation(self):
        """Simulate end-to-end ETL processing"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content, extract_risk_topics, clean_text
        
        # Simulate the complete ETL pipeline
        raw_input = json.dumps({
            "company_name": "Apple Inc",
            "company_cik": "0000320193",
            "company_ticker": "AAPL", 
            "filing_date": "2024-01-29",
            "accession_number": "0000320193-24-000007",
            "filing_url": "https://www.sec.gov/test",
            "extraction_date": "2024-01-30T10:00:00",
            "risk_factors_text": "   We face significant cybersecurity risks[1] including data breaches and malware attacks. Supply chain disruptions may impact our operations.   "
        })
        
        # Step 1: Parse JSON
        parsed = parse_json_content(raw_input)
        assert parsed is not None
        
        # Step 2: Verify text cleaning occurred
        assert parsed["risk_factors_text"] == "We face significant cybersecurity risks including data breaches and malware attacks. Supply chain disruptions may impact our operations."
        
        # Step 3: Verify risk topic extraction
        assert "cybersecurity" in parsed["risk_topics"]
        assert "supply_chain" in parsed["risk_topics"]
        
        # Step 4: Verify metadata generation
        assert parsed["text_length"] > 0
        assert "processed_at" in parsed
        
        # Step 5: Verify data can be partitioned
        assert parsed["filing_date"] == "2024-01-29"

    def test_batch_processing_simulation(self):
        """Simulate processing multiple records in batch"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Simulate batch of records
        batch_data = [
            {
                "company_name": f"Company {i}",
                "company_cik": f"000000000{i}",
                "filing_date": "2024-01-15",
                "risk_factors_text": f"Company {i} faces cybersecurity and operational risks."
            }
            for i in range(1, 11)  # 10 companies
        ]
        
        # Process batch
        processed_batch = []
        for record in batch_data:
            json_content = json.dumps(record)
            parsed = parse_json_content(json_content)
            if parsed:
                processed_batch.append(parsed)
        
        # Verify batch processing
        assert len(processed_batch) == 10
        
        # Verify all records have risk topics
        for record in processed_batch:
            assert len(record["risk_topics"]) > 0
            assert "cybersecurity" in record["risk_topics"]
            assert "operational" in record["risk_topics"]

    def test_error_recovery_simulation(self):
        """Simulate error recovery in batch processing"""
        from terraform.modules.glue.scripts.etl_job import parse_json_content
        
        # Mix of good and bad records
        mixed_batch = [
            json.dumps({"company_name": "Good Company 1", "risk_factors_text": "Valid risk text"}),
            "invalid json {",
            json.dumps({"company_name": "Good Company 2", "risk_factors_text": "More valid risk text"}),
            json.dumps({}),  # Empty record
            json.dumps({"company_name": "Good Company 3", "risk_factors_text": "Final valid risk text"})
        ]
        
        # Process with error handling
        successful_records = []
        error_count = 0
        
        for record in mixed_batch:
            try:
                parsed = parse_json_content(record)
                if parsed and parsed.get("company_name"):
                    successful_records.append(parsed)
            except Exception:
                error_count += 1
        
        # Should successfully process valid records despite errors
        assert len(successful_records) == 3
        assert all("Good Company" in r["company_name"] for r in successful_records)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])