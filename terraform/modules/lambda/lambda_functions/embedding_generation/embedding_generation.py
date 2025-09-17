import json
import boto3
import psycopg2
import logging
import os
from datetime import datetime
import openai
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
import re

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
        SELECT id, company_name, company_cik, filing_date, risk_factors_text, accession_number, filing_url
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
            'risk_factors_text': row[4],
            'accession_number': row[5],
            'filing_url': row[6]
        })
    
    cursor.close()
    return filings

def process_filing(filing, conn):
    """
    Process a single filing: delta detection, chunk text, generate embeddings, store in Milvus
    """
    # Delta detection against prior filing for this company
    try:
        prior = get_prior_filing(conn, filing['company_cik'], filing['filing_date'])
        if prior and prior.get('risk_factors_text'):
            diff = compute_semantic_diff(filing['risk_factors_text'], prior['risk_factors_text'])
            store_diff_to_s3(filing, prior, diff)
            logger.info(f"Stored semantic diff for filing {filing['id']}")
        else:
            logger.info(f"No prior filing found for CIK {filing['company_cik']}; skipping diff")
    except Exception as e:
        logger.error(f"Delta detection failed for filing {filing['id']}: {str(e)}")

    # Chunk the risk factors text
    chunks = chunk_text(filing['risk_factors_text'])

    # Load sector boilerplate once per filing
    sector = get_company_sector(conn, filing['company_cik'])
    boilerplate = {}
    try:
        if sector:
            boilerplate = load_boilerplate_from_s3(sector)
    except Exception as e:
        logger.error(f"Failed to load boilerplate for sector {sector}: {e}")
    
    # Generate embeddings for each chunk and compute metrics
    embeddings = []
    metrics = []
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

            # Materiality scoring
            mat = compute_materiality(chunk, boilerplate)

            # Novelty vs prior filing
            novelty = None
            try:
                prior = get_prior_filing(conn, filing['company_cik'], filing['filing_date'])
                if prior and prior.get('risk_factors_text'):
                    novelty = compute_novelty(embedding, prior['risk_factors_text'])
            except Exception as e:
                logger.error(f"Novelty computation failed for chunk {i}: {e}")

            metrics.append({
                'chunk_index': i,
                'materiality': mat['score'],
                'materiality_components': mat['components'],
                'materiality_rationale': mat['rationale'],
                'materiality_citations': mat['citations'],
                'novelty_percent': novelty if novelty is not None else None
            })
        except Exception as e:
            logger.error(f"Error generating embedding for chunk {i}: {str(e)}")
            continue
    
    if embeddings:
        # Store embeddings in Milvus
        store_embeddings(embeddings)
        
        # Store per-chunk metrics to S3
        try:
            store_metrics_to_s3(filing, metrics)
        except Exception as e:
            logger.error(f"Failed to store metrics for filing {filing['id']}: {e}")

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

def generate_embeddings_batch(texts):
    """
    Batch embedding generation for efficiency.
    """
    if not texts:
        return []
    try:
        response = openai.Embedding.create(
            input=texts,
            model="text-embedding-ada-002"
        )
        # Ensure results are in the same order as inputs
        vectors = [item['embedding'] for item in sorted(response['data'], key=lambda x: x['index'])]
        return vectors
    except Exception as e:
        logger.error(f"Batch embedding failed: {str(e)}")
        # Fallback to per-item
        return [generate_embedding(t) for t in texts]

def cosine_similarity(a, b):
    """Compute cosine similarity between two vectors without numpy."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for i in range(len(a)):
        va = float(a[i])
        vb = float(b[i])
        dot += va * vb
        norm_a += va * va
        norm_b += vb * vb
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / ((norm_a ** 0.5) * (norm_b ** 0.5))

def sentences_from_text(text):
    """Expect one sentence per line; fallback to simple split if needed."""
    if not text:
        return []
    candidates = [s.strip() for s in text.split('\n') if s and s.strip()]
    if candidates:
        return candidates
    # Fallback: split on punctuation
    out = []
    buf = []
    for ch in text:
        buf.append(ch)
        if ch in '.!?\n':
            seg = ''.join(buf).strip()
            if seg:
                out.append(seg)
            buf = []
    if buf:
        seg = ''.join(buf).strip()
        if seg:
            out.append(seg)
    return out

def compute_semantic_diff(current_text, prior_text, unchanged_thresh=0.85, modified_thresh=0.60):
    """
    Align sentences by cosine similarity and label added/removed/modified/unchanged.
    Returns a dict with per-sentence labels and summary counts.
    """
    curr_sents = sentences_from_text(current_text)
    prior_sents = sentences_from_text(prior_text)

    curr_vecs = generate_embeddings_batch(curr_sents)
    prior_vecs = generate_embeddings_batch(prior_sents)

    # For each current sentence, find best prior match
    curr_labels = []
    prior_best_hits = [0.0 for _ in prior_sents]
    prior_matched = [-1 for _ in prior_sents]

    for i, vec in enumerate(curr_vecs):
        best_j = -1
        best_sim = 0.0
        for j, pvec in enumerate(prior_vecs):
            sim = cosine_similarity(vec, pvec)
            if sim > best_sim:
                best_sim = sim
                best_j = j
        if best_sim >= unchanged_thresh:
            label = 'unchanged'
        elif best_sim >= modified_thresh:
            label = 'modified'
        else:
            label = 'added'
        curr_labels.append({
            'index': i,
            'text': curr_sents[i],
            'best_match_index': best_j,
            'similarity': round(best_sim, 4),
            'label': label,
        })
        if best_j >= 0 and best_sim > prior_best_hits[best_j]:
            prior_best_hits[best_j] = best_sim
            prior_matched[best_j] = i

    # Prior sentences that are not matched >= modified_thresh are "removed"
    removed = []
    for j, sent in enumerate(prior_sents):
        if prior_best_hits[j] < modified_thresh:
            removed.append({
                'index': j,
                'text': sent,
                'best_match_index': prior_matched[j],
                'similarity': round(prior_best_hits[j], 4),
                'label': 'removed',
            })

    summary = {
        'added': sum(1 for x in curr_labels if x['label'] == 'added'),
        'modified': sum(1 for x in curr_labels if x['label'] == 'modified'),
        'unchanged': sum(1 for x in curr_labels if x['label'] == 'unchanged'),
        'removed': len(removed),
        'total_current': len(curr_sents),
        'total_prior': len(prior_sents),
    }

    return {
        'current': curr_labels,
        'removed': removed,
        'summary': summary,
        'thresholds': {
            'unchanged': unchanged_thresh,
            'modified': modified_thresh,
        }
    }

def get_prior_filing(conn, company_cik, current_filing_date):
    """Fetch the most recent prior filing for the same company before the given date."""
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, filing_date, risk_factors_text, accession_number, filing_url
        FROM filings
        WHERE company_cik = %s AND filing_date < %s
        ORDER BY filing_date DESC
        LIMIT 1
        """,
        (company_cik, current_filing_date,),
    )
    row = cursor.fetchone()
    cursor.close()
    if not row:
        return None
    return {
        'id': row[0],
        'filing_date': row[1],
        'risk_factors_text': row[2],
        'accession_number': row[3],
        'filing_url': row[4],
    }

def store_diff_to_s3(current_filing, prior_filing, diff):
    """Store semantic diff JSON to S3 next to raw data hierarchy."""
    cik = current_filing.get('company_cik', 'unknown')
    date_str = str(current_filing.get('filing_date'))
    accession = current_filing.get('accession_number', 'unknown')
    key = f"diffs/{cik}/{date_str}/{accession}.json"

    payload = {
        'company_name': current_filing.get('company_name'),
        'company_cik': cik,
        'current': {
            'filing_date': date_str,
            'accession_number': accession,
            'filing_url': current_filing.get('filing_url')
        },
        'prior': {
            'filing_date': str(prior_filing.get('filing_date')) if prior_filing else None,
            'accession_number': prior_filing.get('accession_number') if prior_filing else None,
            'filing_url': prior_filing.get('filing_url') if prior_filing else None
        },
        'generated_at': datetime.utcnow().isoformat(),
        'diff': diff
    }

    s3_client.put_object(
        Bucket=s3_bucket,
        Key=key,
        Body=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        ContentType='application/json'
    )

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

def get_company_sector(conn, cik):
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT sector FROM companies WHERE cik = %s LIMIT 1
        """, (cik,))
        row = cursor.fetchone()
        return row[0] if row else None
    finally:
        cursor.close()

def load_boilerplate_from_s3(sector):
    key = f"boilerplate/{sector}.json"
    obj = s3_client.get_object(Bucket=s3_bucket, Key=key)
    data = json.loads(obj['Body'].read())
    return data.get('ngrams', {})

def split_sentences(text):
    sents = []
    buf = []
    for ch in text:
        buf.append(ch)
        if ch in '.!?\n':
            seg = ''.join(buf).strip()
            if seg:
                sents.append(seg)
            buf = []
    if buf:
        seg = ''.join(buf).strip()
        if seg:
            sents.append(seg)
    return sents

def compute_materiality(chunk_text, boilerplate):
    """
    Heuristic materiality scoring 0–100 with components:
      - specificity (anti-boilerplate)
      - quantified impact
      - timeframe
      - controls mentioned
    Returns dict with score, components, rationale, citations.
    """
    sentences = [s.strip() for s in split_sentences(chunk_text) if s.strip()]
    text_lower = chunk_text.lower()

    # Specificity via boilerplate ratio
    specificity = 50.0
    boilerplate_ratio = 0.0
    if boilerplate:
        tokens = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text_lower)
        token_count = max(len(tokens), 1)
        matched = 0
        bset = set(boilerplate.keys())
        for n in range(2, 6):
            if len(tokens) < n:
                break
            for i in range(0, len(tokens) - n + 1):
                window = tokens[i:i + n]
                if window[0] in {'a','an','the','and','or','but','if','while','of','at','by','for','to','in','on','with'} or window[-1] in {'a','an','the','and','or','but','if','while','of','at','by','for','to','in','on','with'}:
                    continue
                ngram = ' '.join(window)
                if ngram in bset:
                    matched += n
        boilerplate_ratio = matched / float(token_count)
        specificity = max(0.0, 100.0 * (1.0 - min(boilerplate_ratio, 0.8)))

    # Quantified impact: look for amounts and percentages
    quant_hits = []
    currency_re = re.compile(r"\$\s?\d+[\d,]*(?:\.\d+)?\s*(?:million|billion|m|bn)?", re.IGNORECASE)
    percent_re = re.compile(r"\b\d+(?:\.\d+)?%\b")
    number_re = re.compile(r"\b\d{2,}\b")
    if currency_re.search(chunk_text):
        quant_hits.append('currency')
    if percent_re.search(chunk_text):
        quant_hits.append('percent')
    # generic numbers as weak evidence
    if number_re.search(chunk_text):
        quant_hits.append('number')
    quantified = min(100.0, 30.0 * len(quant_hits))

    # Timeframe evidence
    time_hits = []
    time_patterns = [
        r"\bby\s+(?:20\d{2}|Q[1-4])\b",
        r"\bnext\s+(?:quarter|year|\d+\s+months)\b",
        r"\bwithin\s+\d+\s+(?:days|weeks|months|years)\b",
        r"\bover\s+the\s+next\s+\d+\s+(?:months|years)\b",
        r"\bannually|quarterly|monthly\b",
    ]
    for p in time_patterns:
        if re.search(p, text_lower):
            time_hits.append(p)
    timeframe = min(100.0, 35.0 if time_hits else 0.0)

    # Controls evidence
    controls_hits = []
    controls_terms = [
        'controls', 'mitigation', 'mitigate', 'we have implemented', 'policies', 'procedures',
        'risk management', 'insurance', 'hedging', 'monitoring', 'contingency', 'remediation'
    ]
    for term in controls_terms:
        if term in text_lower:
            controls_hits.append(term)
    controls = min(100.0, 25.0 if controls_hits else 0.0)

    # Weighted aggregation
    score = (
        0.4 * specificity +
        0.3 * quantified +
        0.15 * timeframe +
        0.15 * controls
    )
    score = max(0.0, min(100.0, score))

    # Citations: sentences that contain evidence
    citation_sents = []
    for s in sentences:
        s_low = s.lower()
        if currency_re.search(s) or percent_re.search(s):
            citation_sents.append(s)
        else:
            for term in controls_terms:
                if term in s_low:
                    citation_sents.append(s)
                    break
            for p in time_patterns:
                if re.search(p, s_low):
                    citation_sents.append(s)
                    break
    # Limit citations
    citation_sents = citation_sents[:5]

    rationale = {
        'specificity_boilerplate_ratio': round(boilerplate_ratio, 3),
        'quantified_features': list(set(quant_hits)),
        'timeframe_signals': len(time_hits) > 0,
        'controls_signals': len(controls_hits) > 0,
    }

    return {
        'score': round(score, 1),
        'components': {
            'specificity': round(specificity, 1),
            'quantified_impact': round(quantified, 1),
            'timeframe': round(timeframe, 1),
            'controls': round(controls, 1)
        },
        'rationale': rationale,
        'citations': citation_sents
    }

def compute_novelty(chunk_vector, prior_text):
    """Compute novelty percentage vs prior sentences: 100 * (1 - max cosine sim)."""
    sents = sentences_from_text(prior_text)
    if not sents:
        return 100.0
    prior_vecs = generate_embeddings_batch(sents)
    best = 0.0
    for vec in prior_vecs:
        sim = cosine_similarity(chunk_vector, vec)
        if sim > best:
            best = sim
    novelty = max(0.0, min(100.0, (1.0 - best) * 100.0))
    return round(novelty, 1)

def store_metrics_to_s3(current_filing, metrics):
    cik = current_filing.get('company_cik', 'unknown')
    date_str = str(current_filing.get('filing_date'))
    accession = current_filing.get('accession_number', 'unknown')
    key = f"metrics/{cik}/{date_str}/{accession}.json"
    payload = {
        'company_name': current_filing.get('company_name'),
        'company_cik': cik,
        'filing_date': date_str,
        'accession_number': accession,
        'generated_at': datetime.utcnow().isoformat(),
        'chunks': metrics
    }
    s3_client.put_object(
        Bucket=s3_bucket,
        Key=key,
        Body=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        ContentType='application/json'
    )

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