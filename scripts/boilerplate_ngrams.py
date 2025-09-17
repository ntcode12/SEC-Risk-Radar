#!/usr/bin/env python3
"""
Build sector-specific boilerplate n-grams from Item 1A sentences and
provide a scoring helper to downweight boilerplate-heavy sentences.

Output is written to S3: s3://{bucket}/boilerplate/{sector}.json

Usage:
  python scripts/boilerplate_ngrams.py --years 5 --top-k 5000
"""

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Sequence, Set, Tuple

import boto3
import psycopg2


# ------------------------- AWS helpers -------------------------

ssm_client = boto3.client('ssm', region_name=os.environ.get('AWS_REGION', 'us-east-1'))
s3_client = boto3.client('s3')


def get_ssm_parameter(parameter_name: str) -> str:
    try:
        response = ssm_client.get_parameter(Name=parameter_name, WithDecryption=True)
        return response['Parameter']['Value']
    except Exception:
        return os.environ.get(parameter_name.split('/')[-1].replace('-', '_').upper())


def get_s3_bucket() -> str:
    environment = os.environ.get('ENVIRONMENT', 'dev')
    return get_ssm_parameter(f'/risk-radar/{environment}/s3-bucket')


def get_db_connection():
    environment = os.environ.get('ENVIRONMENT', 'dev')
    rds_endpoint = get_ssm_parameter(f'/risk-radar/{environment}/rds-endpoint')
    db_username = get_ssm_parameter(f'/risk-radar/{environment}/db-username')
    db_password = get_ssm_parameter(f'/risk-radar/{environment}/db-password')
    return psycopg2.connect(host=rds_endpoint, database='risk_radar', user=db_username, password=db_password)


# ------------------------- Text helpers -------------------------

STOPWORDS: Set[str] = set(
    [
        'a', 'an', 'the', 'and', 'or', 'but', 'if', 'while', 'of', 'at', 'by', 'for', 'to', 'in', 'on', 'with',
        'as', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'from', 'that', 'this', 'these', 'those',
        'it', 'its', 'we', 'our', 'ours', 'you', 'your', 'yours', 'they', 'their', 'theirs', 'he', 'she', 'him',
        'her', 'his', 'hers', 'them', 'us', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may',
        'might', 'can', 'cannot', "can't", "won't", 'not', 'no'
    ]
)

GENERIC_BANLIST: Set[str] = set([
    'may',
    'could',
    'materially affect',
])


WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")


def normalize(text: str) -> str:
    return text.replace('\xa0', ' ').strip()


def tokenize(text: str) -> List[str]:
    return [t.lower() for t in WORD_RE.findall(text)]


def extract_ngrams(tokens: Sequence[str], n_min: int = 2, n_max: int = 5) -> List[Tuple[str, int]]:
    """Return list of (ngram_string, n) for n in [n_min, n_max], skipping if edges are stopwords."""
    ngrams: List[Tuple[str, int]] = []
    length = len(tokens)
    for n in range(n_min, n_max + 1):
        if length < n:
            continue
        for i in range(0, length - n + 1):
            window = tokens[i:i + n]
            if not window:
                continue
            if window[0] in STOPWORDS or window[-1] in STOPWORDS:
                continue
            ngram = ' '.join(window)
            if ngram in GENERIC_BANLIST:
                continue
            ngrams.append((ngram, n))
    return ngrams


def build_company_dictionary(rows: Iterable[Tuple[str, str, str]]) -> Set[str]:
    """Build a set of company-specific terms to exclude (names, tickers, CIKs)."""
    terms: Set[str] = set()
    for name, ticker, cik in rows:
        if name:
            for t in tokenize(name):
                terms.add(t)
        if ticker:
            terms.add(ticker.lower())
        if cik:
            terms.add(cik.lower())
    # Common corporate suffixes
    terms.update({'inc', 'corp', 'co', 'corporation', 'llc', 'plc', 'ltd', 'company'})
    return terms


def remove_company_terms(ngram: str, company_terms: Set[str]) -> bool:
    return any(token in company_terms for token in ngram.split())


def collect_sentences_by_sector(years: int = 5) -> Dict[str, List[str]]:
    """Collect Item 1A sentences per sector from DB over the last N years."""
    conn = get_db_connection()
    cursor = conn.cursor()
    start_date = (datetime.utcnow() - timedelta(days=365 * years)).date()

    cursor.execute(
        """
        SELECT f.company_name, f.company_ticker, f.company_cik, f.filing_date, f.risk_factors_text, c.sector
        FROM filings f
        LEFT JOIN companies c ON f.company_cik = c.cik
        WHERE f.risk_factors_text IS NOT NULL
          AND f.filing_date >= %s
        ORDER BY f.filing_date DESC
        """,
        (start_date,),
    )

    sector_to_sentences: Dict[str, List[str]] = defaultdict(list)
    company_rows: List[Tuple[str, str, str]] = []

    for row in cursor.fetchall():
        company_name, ticker, cik, filing_date, risk_text, sector = row
        if not risk_text or not sector:
            continue
        company_rows.append((company_name, ticker, cik))
        # Sentences are expected to be one per line from sec_ingestion cleaner
        for sent in normalize(risk_text).split('\n'):
            s = sent.strip()
            if len(s) == 0:
                continue
            sector_to_sentences[sector].append(s)

    cursor.close()
    conn.close()

    return sector_to_sentences, build_company_dictionary(company_rows)


def build_boilerplate(sector_to_sentences: Dict[str, List[str]], company_terms: Set[str], top_k: int = 5000) -> Dict[str, Dict[str, int]]:
    """Build per-sector n-gram frequency dicts, filtering out company terms and generic n-grams."""
    per_sector_counts: Dict[str, Counter] = {}

    for sector, sentences in sector_to_sentences.items():
        counts: Counter = Counter()
        for sentence in sentences:
            tokens = tokenize(sentence)
            for ngram, n in extract_ngrams(tokens, 2, 5):
                if remove_company_terms(ngram, company_terms):
                    continue
                counts[ngram] += 1
        # Keep top_k
        per_sector_counts[sector] = Counter(dict(counts.most_common(top_k)))

    # Convert to plain dict[str, dict[str, int]]
    result: Dict[str, Dict[str, int]] = {sector: dict(counter) for sector, counter in per_sector_counts.items()}
    return result


def save_boilerplate_to_s3(boilerplate: Dict[str, Dict[str, int]], bucket: str) -> None:
    timestamp = datetime.utcnow().isoformat()
    for sector, ngrams in boilerplate.items():
        key = f"boilerplate/{sector}.json"
        body = json.dumps({
            'sector': sector,
            'generated_at': timestamp,
            'ngrams': ngrams,
        }, separators=(',', ':'), ensure_ascii=False)
        s3_client.put_object(Bucket=bucket, Key=key, Body=body.encode('utf-8'), ContentType='application/json')


def load_boilerplate_from_s3(bucket: str, sector: str) -> Dict[str, int]:
    key = f"boilerplate/{sector}.json"
    obj = s3_client.get_object(Bucket=bucket, Key=key)
    data = json.loads(obj['Body'].read())
    return data.get('ngrams', {})


def score_sentence(sentence: str, boilerplate: Dict[str, int]) -> Tuple[float, float]:
    """
    Compute (boilerplate_ratio, weight) for a sentence given a boilerplate n-gram dict.

    boilerplate_ratio = (# matched n-gram tokens) / (total tokens)
    weight = 1 - min(boilerplate_ratio, 0.8)
    """
    sentence_norm = normalize(sentence)
    tokens = tokenize(sentence_norm)
    if not tokens:
        return 0.0, 1.0

    token_count = len(tokens)
    matched_tokens = 0

    # Build set for faster lookup
    boilerplate_set = set(boilerplate.keys())

    # Generate sentence n-grams and accumulate token lengths for matches
    for n in range(2, 6):
        if token_count < n:
            break
        for i in range(0, token_count - n + 1):
            window = tokens[i:i + n]
            if window[0] in STOPWORDS or window[-1] in STOPWORDS:
                continue
            ngram = ' '.join(window)
            if ngram in boilerplate_set:
                matched_tokens += n

    ratio = matched_tokens / float(token_count)
    weight = 1.0 - min(ratio, 0.8)
    return ratio, weight


def main():
    parser = argparse.ArgumentParser(description='Build sector-specific boilerplate n-grams')
    parser.add_argument('--years', type=int, default=5, help='Years of history to include')
    parser.add_argument('--top-k', type=int, default=5000, help='Top K n-grams per sector to keep')
    args = parser.parse_args()

    print(f"Building boilerplate sets for last {args.years} years, top_k={args.top_k}...")
    sector_to_sentences, company_terms = collect_sentences_by_sector(years=args.years)
    boilerplate = build_boilerplate(sector_to_sentences, company_terms, top_k=args.top_k)
    bucket = get_s3_bucket()
    save_boilerplate_to_s3(boilerplate, bucket)
    print(f"Saved boilerplate sets for {len(boilerplate)} sectors to s3://{bucket}/boilerplate/")


if __name__ == '__main__':
    main()


