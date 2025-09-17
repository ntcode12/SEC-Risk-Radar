import pytest
from unittest.mock import Mock, patch, MagicMock
import json
import psycopg2
from datetime import datetime

from terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation import (
    lambda_handler, connect_to_postgres, connect_to_milvus, ensure_collection_exists,
    get_new_filings, process_filing, chunk_text, generate_embedding, generate_embeddings_batch,
    store_embeddings, update_filing_status, compute_semantic_diff, compute_materiality,
    compute_novelty, get_prior_filing, cosine_similarity, sentences_from_text,
    get_company_sector, load_boilerplate_from_s3, store_diff_to_s3, store_metrics_to_s3
)


class TestEmbeddingGeneration:
    """Test cases for embedding generation Lambda function"""

    @pytest.fixture
    def mock_context(self):
        """Mock Lambda context"""
        context = MagicMock()
        context.function_name = "test-function"
        context.function_version = "1.0"
        context.invoked_function_arn = "arn:aws:lambda:us-east-1:123456789012:function:test"
        context.memory_limit_in_mb = 512
        context.remaining_time_in_millis = lambda: 300000
        return context

    @pytest.fixture
    def sample_filing(self):
        """Sample filing data"""
        return {
            'id': 1,
            'company_name': 'Apple Inc',
            'company_cik': '0000320193',
            'filing_date': '2024-01-29',
            'risk_factors_text': 'We face cybersecurity risks including data breaches and malware attacks. Supply chain disruptions may impact our operations.',
            'accession_number': '0000320193-24-000007',
            'filing_url': 'https://www.sec.gov/test'
        }

    @pytest.fixture
    def sample_embeddings(self):
        """Sample embeddings data"""
        return [
            {
                'filing_id': 1,
                'chunk_text': 'We face cybersecurity risks including data breaches.',
                'embedding': [0.1] * 1536,
                'company_name': 'Apple Inc',
                'filing_date': '2024-01-29',
                'chunk_index': 0
            },
            {
                'filing_id': 1,
                'chunk_text': 'Supply chain disruptions may impact our operations.',
                'embedding': [0.2] * 1536,
                'company_name': 'Apple Inc',
                'filing_date': '2024-01-29',
                'chunk_index': 1
            }
        ]

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_ssm_parameter')
    @patch('psycopg2.connect')
    def test_connect_to_postgres_success(self, mock_connect, mock_ssm):
        """Test successful PostgreSQL connection"""
        mock_ssm.side_effect = ['test-user', 'test-password']
        mock_conn = Mock()
        mock_connect.return_value = mock_conn
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.rds_endpoint', 'test-endpoint'):
            conn = connect_to_postgres()
            assert conn == mock_conn

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connections')
    def test_connect_to_milvus(self, mock_connections):
        """Test Milvus connection"""
        with patch('os.environ.get') as mock_env:
            mock_env.side_effect = lambda key, default: {'MILVUS_HOST': 'localhost', 'MILVUS_PORT': '19530'}.get(key, default)
            connect_to_milvus()
            mock_connections.connect.assert_called_once()

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.utility')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.Collection')
    def test_ensure_collection_exists_new(self, mock_collection_class, mock_utility):
        """Test creating new collection when it doesn't exist"""
        mock_utility.has_collection.return_value = False
        mock_collection = Mock()
        mock_collection_class.return_value = mock_collection
        
        ensure_collection_exists()
        
        mock_collection.create_index.assert_called_once()

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.utility')
    def test_ensure_collection_exists_existing(self, mock_utility):
        """Test when collection already exists"""
        mock_utility.has_collection.return_value = True
        
        ensure_collection_exists()
        
        # Should not attempt to create new collection
        mock_utility.has_collection.assert_called_once()

    def test_get_new_filings(self):
        """Test getting new filings from database"""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchall.return_value = [
            (1, 'Apple Inc', '0000320193', '2024-01-29', 'Test risk factors', 'acc123', 'https://test.com')
        ]
        
        filings = get_new_filings(mock_conn)
        
        assert len(filings) == 1
        assert filings[0]['id'] == 1
        assert filings[0]['company_name'] == 'Apple Inc'

    def test_chunk_text_basic(self):
        """Test basic text chunking"""
        text = "This is the first sentence. This is the second sentence. This is the third sentence."
        chunks = chunk_text(text, max_chunk_size=50, overlap=10)
        
        assert len(chunks) >= 1
        assert all(len(chunk) <= 60 for chunk in chunks)  # Allow for sentence boundary

    def test_chunk_text_empty(self):
        """Test chunking empty text"""
        chunks = chunk_text("")
        assert chunks == []
        
        chunks = chunk_text(None)
        assert chunks == []

    def test_chunk_text_sentence_boundary(self):
        """Test chunking respects sentence boundaries"""
        text = "First sentence. Second sentence that is quite long and exceeds the chunk size limit significantly. Third sentence."
        chunks = chunk_text(text, max_chunk_size=30, overlap=5)
        
        # Should break at sentence boundaries when possible
        assert len(chunks) >= 2
        assert any("First sentence." in chunk for chunk in chunks)

    @patch('openai.Embedding.create')
    def test_generate_embedding_success(self, mock_openai):
        """Test successful embedding generation"""
        mock_response = {
            'data': [{'embedding': [0.1] * 1536}]
        }
        mock_openai.return_value = mock_response
        
        result = generate_embedding("test text")
        
        assert len(result) == 1536
        assert result[0] == 0.1

    @patch('openai.Embedding.create')
    def test_generate_embedding_error(self, mock_openai):
        """Test embedding generation error"""
        mock_openai.side_effect = Exception("OpenAI API Error")
        
        with pytest.raises(Exception):
            generate_embedding("test text")

    @patch('openai.Embedding.create')
    def test_generate_embeddings_batch_success(self, mock_openai):
        """Test successful batch embedding generation"""
        mock_response = {
            'data': [
                {'embedding': [0.1] * 1536, 'index': 0},
                {'embedding': [0.2] * 1536, 'index': 1}
            ]
        }
        mock_openai.return_value = mock_response
        
        texts = ["first text", "second text"]
        results = generate_embeddings_batch(texts)
        
        assert len(results) == 2
        assert results[0][0] == 0.1
        assert results[1][0] == 0.2

    @patch('openai.Embedding.create')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embedding')
    def test_generate_embeddings_batch_fallback(self, mock_single, mock_openai):
        """Test batch embedding fallback to single generation"""
        mock_openai.side_effect = Exception("Batch failed")
        mock_single.side_effect = [[0.1] * 1536, [0.2] * 1536]
        
        texts = ["first text", "second text"]
        results = generate_embeddings_batch(texts)
        
        assert len(results) == 2
        assert mock_single.call_count == 2

    def test_cosine_similarity(self):
        """Test cosine similarity calculation"""
        vec_a = [1.0, 0.0, 0.0]
        vec_b = [0.0, 1.0, 0.0]
        vec_c = [1.0, 0.0, 0.0]
        
        # Orthogonal vectors
        sim_ab = cosine_similarity(vec_a, vec_b)
        assert abs(sim_ab - 0.0) < 1e-10
        
        # Identical vectors
        sim_ac = cosine_similarity(vec_a, vec_c)
        assert abs(sim_ac - 1.0) < 1e-10

    def test_cosine_similarity_edge_cases(self):
        """Test cosine similarity edge cases"""
        # Empty vectors
        assert cosine_similarity([], []) == 0.0
        
        # Different lengths
        assert cosine_similarity([1, 2], [1, 2, 3]) == 0.0
        
        # Zero vectors
        assert cosine_similarity([0, 0], [0, 0]) == 0.0

    def test_sentences_from_text(self):
        """Test sentence extraction from text"""
        text = "First sentence.\nSecond sentence.\nThird sentence."
        sentences = sentences_from_text(text)
        
        assert len(sentences) == 3
        assert sentences[0] == "First sentence."
        assert sentences[1] == "Second sentence."

    def test_sentences_from_text_fallback(self):
        """Test sentence extraction fallback method"""
        text = "First sentence. Second sentence! Third sentence?"
        sentences = sentences_from_text(text)
        
        assert len(sentences) >= 3

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embeddings_batch')
    def test_compute_semantic_diff(self, mock_batch_embed):
        """Test semantic difference computation"""
        mock_batch_embed.side_effect = [
            [[0.1] * 10, [0.2] * 10],  # current embeddings
            [[0.1] * 10, [0.9] * 10]   # prior embeddings
        ]
        
        current_text = "First sentence.\nSecond sentence."
        prior_text = "First sentence.\nDifferent sentence."
        
        diff = compute_semantic_diff(current_text, prior_text)
        
        assert 'current' in diff
        assert 'removed' in diff
        assert 'summary' in diff
        assert diff['summary']['total_current'] == 2
        assert diff['summary']['total_prior'] == 2

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.Collection')
    def test_store_embeddings(self, mock_collection_class, sample_embeddings):
        """Test storing embeddings in Milvus"""
        mock_collection = Mock()
        mock_collection_class.return_value = mock_collection
        
        store_embeddings(sample_embeddings)
        
        mock_collection.insert.assert_called_once()
        mock_collection.flush.assert_called_once()

    def test_update_filing_status(self):
        """Test updating filing status in database"""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        
        update_filing_status(mock_conn, 1)
        
        mock_cursor.execute.assert_called_once()
        mock_conn.commit.assert_called_once()

    def test_get_prior_filing(self):
        """Test getting prior filing from database"""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchone.return_value = (
            1, '2023-12-31', 'Prior risk factors', 'acc456', 'https://prior.com'
        )
        
        prior = get_prior_filing(mock_conn, '0000320193', '2024-01-29')
        
        assert prior is not None
        assert prior['id'] == 1
        assert prior['filing_date'] == '2023-12-31'

    def test_get_prior_filing_none(self):
        """Test getting prior filing when none exists"""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchone.return_value = None
        
        prior = get_prior_filing(mock_conn, '0000320193', '2024-01-29')
        
        assert prior is None

    def test_get_company_sector(self):
        """Test getting company sector"""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchone.return_value = ('Technology',)
        
        sector = get_company_sector(mock_conn, '0000320193')
        
        assert sector == 'Technology'

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_client')
    def test_load_boilerplate_from_s3(self, mock_s3):
        """Test loading boilerplate data from S3"""
        mock_obj = {
            'Body': Mock()
        }
        mock_obj['Body'].read.return_value = json.dumps({
            'ngrams': {'common phrase': 0.8}
        }).encode()
        mock_s3.get_object.return_value = mock_obj
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_bucket', 'test-bucket'):
            boilerplate = load_boilerplate_from_s3('Technology')
            
            assert 'common phrase' in boilerplate
            assert boilerplate['common phrase'] == 0.8

    def test_compute_materiality_basic(self):
        """Test basic materiality computation"""
        chunk_text = "We face significant cybersecurity risks that could result in $10 million in losses annually."
        boilerplate = {}
        
        result = compute_materiality(chunk_text, boilerplate)
        
        assert 'score' in result
        assert 'components' in result
        assert 'rationale' in result
        assert 'citations' in result
        assert 0 <= result['score'] <= 100

    def test_compute_materiality_with_boilerplate(self):
        """Test materiality computation with boilerplate detection"""
        chunk_text = "We may face various risks that could potentially impact our business operations."
        boilerplate = {
            'may face various': 1.0,
            'risks that could': 1.0,
            'potentially impact our': 1.0
        }
        
        result = compute_materiality(chunk_text, boilerplate)
        
        # Should detect high boilerplate ratio and lower specificity score
        assert result['components']['specificity'] < 50

    def test_compute_materiality_quantified(self):
        """Test materiality computation with quantified impacts"""
        chunk_text = "Cybersecurity breaches could cost us $50 million and reduce revenue by 15% over the next 2 years."
        boilerplate = {}
        
        result = compute_materiality(chunk_text, boilerplate)
        
        # Should score high on quantified impact and timeframe
        assert result['components']['quantified_impact'] > 0
        assert result['components']['timeframe'] > 0
        assert len(result['citations']) > 0

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embeddings_batch')
    def test_compute_novelty(self, mock_batch_embed):
        """Test novelty computation"""
        chunk_vector = [0.5] * 10
        prior_text = "This is prior risk text."
        
        mock_batch_embed.return_value = [[0.1] * 10]  # Low similarity
        
        novelty = compute_novelty(chunk_vector, prior_text)
        
        assert 0 <= novelty <= 100
        assert novelty > 50  # Should be novel since low similarity

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_client')
    def test_store_diff_to_s3(self, mock_s3, sample_filing):
        """Test storing semantic diff to S3"""
        prior_filing = {
            'filing_date': '2023-12-31',
            'accession_number': 'prior-acc',
            'filing_url': 'https://prior.com'
        }
        diff = {'summary': {'added': 5, 'removed': 2}}
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_bucket', 'test-bucket'):
            store_diff_to_s3(sample_filing, prior_filing, diff)
            
            mock_s3.put_object.assert_called_once()

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_client')
    def test_store_metrics_to_s3(self, mock_s3, sample_filing):
        """Test storing metrics to S3"""
        metrics = [
            {
                'chunk_index': 0,
                'materiality': 75.5,
                'novelty_percent': 85.2
            }
        ]
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.s3_bucket', 'test-bucket'):
            store_metrics_to_s3(sample_filing, metrics)
            
            mock_s3.put_object.assert_called_once()

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.store_metrics_to_s3')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.store_embeddings')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.update_filing_status')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.compute_materiality')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embedding')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.chunk_text')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_company_sector')
    def test_process_filing_success(self, mock_sector, mock_chunk, mock_embed, 
                                  mock_materiality, mock_update, mock_store_emb, 
                                  mock_store_metrics, sample_filing):
        """Test successful filing processing"""
        mock_conn = Mock()
        mock_sector.return_value = 'Technology'
        mock_chunk.return_value = ['First chunk', 'Second chunk']
        mock_embed.side_effect = [[0.1] * 1536, [0.2] * 1536]
        mock_materiality.return_value = {
            'score': 75.0,
            'components': {},
            'rationale': {},
            'citations': []
        }
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.load_boilerplate_from_s3', return_value={}):
            with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_prior_filing', return_value=None):
                process_filing(sample_filing, mock_conn)
        
        mock_store_emb.assert_called_once()
        mock_update.assert_called_once()

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.ensure_collection_exists')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_milvus')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.process_filing')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_new_filings')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_postgres')
    def test_lambda_handler_success(self, mock_connect_pg, mock_get_filings, 
                                  mock_process, mock_connect_milvus, 
                                  mock_ensure_collection, mock_context, sample_filing):
        """Test successful lambda handler execution"""
        mock_conn = Mock()
        mock_connect_pg.return_value = mock_conn
        mock_get_filings.return_value = [sample_filing]
        mock_process.return_value = None
        
        response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 200
        assert 'Embedding generation completed successfully' in response['body']
        mock_process.assert_called_once_with(sample_filing, mock_conn)

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_postgres')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_new_filings')
    def test_lambda_handler_no_filings(self, mock_get_filings, mock_connect_pg, mock_context):
        """Test lambda handler with no new filings"""
        mock_conn = Mock()
        mock_connect_pg.return_value = mock_conn
        mock_get_filings.return_value = []
        
        response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 200
        assert 'No new filings to process' in response['body']

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_postgres')
    def test_lambda_handler_error(self, mock_connect_pg, mock_context):
        """Test lambda handler with error"""
        mock_connect_pg.side_effect = Exception("Database connection failed")
        
        response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 500
        assert 'Error:' in response['body']

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.process_filing')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.get_new_filings')
    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_postgres')
    def test_lambda_handler_partial_failure(self, mock_connect_pg, mock_get_filings, 
                                          mock_process, mock_context, sample_filing):
        """Test lambda handler with partial processing failure"""
        mock_conn = Mock()
        mock_connect_pg.return_value = mock_conn
        
        # Two filings, one fails
        filing2 = sample_filing.copy()
        filing2['id'] = 2
        mock_get_filings.return_value = [sample_filing, filing2]
        mock_process.side_effect = [None, Exception("Processing failed")]
        
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.connect_to_milvus'):
            with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.ensure_collection_exists'):
                response = lambda_handler({}, mock_context)
        
        assert response['statusCode'] == 200  # Should still succeed overall
        assert mock_process.call_count == 2


class TestAdvancedFeatures:
    """Test advanced features like semantic diff and materiality scoring"""

    def test_semantic_diff_thresholds(self):
        """Test semantic diff with different similarity thresholds"""
        with patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embeddings_batch') as mock_batch:
            # High similarity (unchanged)
            mock_batch.side_effect = [
                [[0.9] * 10],  # current
                [[0.9] * 10]   # prior
            ]
            
            diff = compute_semantic_diff("Similar text.", "Similar text.", 
                                       unchanged_thresh=0.85, modified_thresh=0.60)
            
            assert diff['current'][0]['label'] == 'unchanged'

    def test_materiality_components(self):
        """Test individual materiality scoring components"""
        # Test specificity (low boilerplate)
        specific_text = "Our proprietary quantum encryption technology faces regulatory challenges."
        result_specific = compute_materiality(specific_text, {})
        
        # Test quantified impact
        quantified_text = "Cyber attacks could cost $100 million annually and reduce margins by 25%."
        result_quantified = compute_materiality(quantified_text, {})
        
        # Test timeframe
        timeframe_text = "We must implement new controls by Q4 2024 to meet regulatory requirements."
        result_timeframe = compute_materiality(timeframe_text, {})
        
        # Test controls
        controls_text = "We have implemented comprehensive risk management and monitoring procedures."
        result_controls = compute_materiality(controls_text, {})
        
        # Verify different components contribute appropriately
        assert result_quantified['components']['quantified_impact'] > 0
        assert result_timeframe['components']['timeframe'] > 0
        assert result_controls['components']['controls'] > 0

    @patch('terraform.modules.lambda.lambda_functions.embedding_generation.embedding_generation.generate_embeddings_batch')
    def test_novelty_edge_cases(self, mock_batch):
        """Test novelty computation edge cases"""
        chunk_vector = [0.5] * 10
        
        # No prior text
        novelty = compute_novelty(chunk_vector, "")
        assert novelty == 100.0
        
        # Perfect match
        mock_batch.return_value = [[0.5] * 10]
        novelty = compute_novelty(chunk_vector, "Exact same text.")
        assert novelty < 50

    def test_text_processing_robustness(self):
        """Test robustness of text processing functions"""
        # Test with various text formats
        texts = [
            "Simple sentence.",
            "Multi-line\ntext with\nbreaks.",
            "Text with numbers 123 and symbols @#$.",
            "Very long sentence that goes on and on and continues for a while to test chunking behavior.",
            ""
        ]
        
        for text in texts:
            chunks = chunk_text(text, max_chunk_size=50)
            sentences = sentences_from_text(text)
            
            # Should not crash and return reasonable results
            assert isinstance(chunks, list)
            assert isinstance(sentences, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])