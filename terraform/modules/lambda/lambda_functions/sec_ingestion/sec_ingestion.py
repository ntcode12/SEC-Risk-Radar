import json
import boto3
import requests
import logging
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
import os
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
sec_api_key = get_ssm_parameter(f'/risk-radar/{environment}/sec-api-key')

def lambda_handler(event, context):
    """
    Lambda handler to fetch SEC 10-K filings and store in S3
    """
    try:
        # Get S&P 100 companies (simplified list for demo)
        sp100_companies = get_sp100_companies()
        
        # Get filings from the last 7 days
        end_date = datetime.now()
        start_date = end_date - timedelta(days=7)
        
        for company in sp100_companies:
            try:
                filings = get_company_filings(company['cik'], start_date, end_date)
                
                for filing in filings:
                    if filing['form'] == '10-K' or filing['form'] == '10-Q':
                        # Fetch and store the filing
                        store_filing(company, filing)
                        
            except Exception as e:
                logger.error(f"Error processing company {company['name']}: {str(e)}")
                continue
        
        return {
            'statusCode': 200,
            'body': json.dumps('SEC ingestion completed successfully')
        }
        
    except Exception as e:
        logger.error(f"Error in SEC ingestion: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps(f'Error: {str(e)}')
        }

def get_sp100_companies():
    """
    Get S&P 100 companies with their CIK numbers
    """
    # Simplified list for demo - in production, this would be a comprehensive list
    return [
        {'name': 'Apple Inc', 'cik': '0000320193', 'ticker': 'AAPL'},
        {'name': 'Microsoft Corporation', 'cik': '0000789019', 'ticker': 'MSFT'},
        {'name': 'Alphabet Inc', 'cik': '0001652044', 'ticker': 'GOOGL'},
        {'name': 'Amazon.com Inc', 'cik': '0001018724', 'ticker': 'AMZN'},
        {'name': 'NVIDIA Corporation', 'cik': '0001045810', 'ticker': 'NVDA'},
        {'name': 'Tesla Inc', 'cik': '0001318605', 'ticker': 'TSLA'},
        {'name': 'Meta Platforms Inc', 'cik': '0001326801', 'ticker': 'META'},
        {'name': 'Berkshire Hathaway Inc', 'cik': '0001067983', 'ticker': 'BRK.A'},
        {'name': 'Johnson & Johnson', 'cik': '0000200406', 'ticker': 'JNJ'},
        {'name': 'Walmart Inc', 'cik': '0000019830', 'ticker': 'WMT'},
        {'name': 'Home Depot Inc', 'cik': '0001081900', 'ticker': 'HD'},
        {'name': 'Procter & Gamble Co', 'cik': '0000010187', 'ticker': 'PG'},
        {'name': 'Cisco Systems Inc', 'cik': '0001010427', 'ticker': 'CSCO'},
        {'name': 'Coca-Cola Co', 'cik': '0000015645', 'ticker': 'KO'},
        {'name': 'Verizon Communications Inc', 'cik': '0000016520', 'ticker': 'VZ'},
        {'name': 'Cisco Systems Inc', 'cik': '0001010427', 'ticker': 'CSCO'},
    ]

def get_company_filings(cik, start_date, end_date):
    """
    Get company filings from SEC API
    """
    # SEC API endpoint for company filings
    url = f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json"
    
    headers = {
        'User-Agent': 'Risk Radar Bot (ntidow988@gmail.com)',
        'Accept': 'application/json',
        'Authorization': f'Bearer {sec_api_key}'
    }
    
    response = requests.get(url, headers=headers)
    response.raise_for_status()
    
    data = response.json()
    filings = data.get('filings', {}).get('recent', {})
    
    # Filter filings by date and form type
    filtered_filings = []
    if 'filingDate' in filings and 'form' in filings:
        for i, filing_date in enumerate(filings['filingDate']):
            if filings['form'][i] == '10-K' or filings['form'][i] == '10-Q':
                filing_date_obj = datetime.strptime(filing_date, '%Y-%m-%d')
                if start_date <= filing_date_obj <= end_date:
                    filtered_filings.append({
                        'accessionNumber': filings['accessionNumber'][i],
                        'filingDate': filing_date,
                        'form': filings['form'][i],
                        'primaryDocument': filings['primaryDocument'][i]
                    })
    
    return filtered_filings

def store_filing(company, filing):
    """
    Fetch filing content and store in S3
    """
    # Construct filing URL
    accession_number = filing['accessionNumber'].replace('-', '')
    filing_url = f"https://www.sec.gov/Archives/edgar/data/{company['cik']}/{accession_number}/{filing['primaryDocument']}"
    
    headers = {
        'User-Agent': 'Risk Radar Bot (ntidow988@gmail.com)',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Authorization': f'Bearer {sec_api_key}'
    }
    
    response = requests.get(filing_url, headers=headers)
    response.raise_for_status()
    
    # Parse HTML and extract risk factors section
    soup = BeautifulSoup(response.content, 'html.parser')
    risk_factors = extract_risk_factors(soup)
    
    if risk_factors:
        # Create metadata
        metadata = {
            'company_name': company['name'],
            'company_cik': company['cik'],
            'company_ticker': company['ticker'],
            'filing_date': filing['filingDate'],
            'accession_number': filing['accessionNumber'],
            'filing_url': filing_url,
            'extraction_date': datetime.now().isoformat(),
            'risk_factors_text': risk_factors
        }
        
        # Store in S3
        key = f"raw/{company['cik']}/{filing['filingDate']}/{filing['accessionNumber']}.json"
        s3_client.put_object(
            Bucket=s3_bucket,
            Key=key,
            Body=json.dumps(metadata, indent=2),
            ContentType='application/json'
        )
        
        logger.info(f"Stored filing for {company['name']} - {filing['filingDate']}")

def split_into_sentences(text):
    """
    Split text into sentences using a light-weight regex while avoiding
    common abbreviations. Returns a list of sentence strings.
    """
    abbreviations = r'(?:Mr|Mrs|Ms|Dr|Prof|Inc|Ltd|Jr|Sr|Co|Corp|No|Nos|Art|Sec|Fig|Eq|vs|U\.S|U\.K|e\.g|i\.e)'
    pattern = re.compile(r'(?<!' + abbreviations + r')(?<=[.!?])\s+(?=[A-Z(0-9])')
    sentences = re.split(pattern, text)
    sentences = [s.strip() for s in sentences if s and s.strip()]
    return sentences

def clean_risk_text(raw_text):
    """
    Clean extracted risk text:
    - Remove common headers/footers and page numbers
    - Remove footnote markers like [1] and (1)
    - Fix hyphenated line breaks across wrapped lines
    - Normalize whitespace
    - Preserve sentence boundaries by returning one sentence per line
    """
    text = raw_text.replace('\xa0', ' ')

    # Drop header/footer/page number lines
    lines = text.splitlines()
    header_footer_patterns = [
        r'^\s*Table of Contents\s*$',
        r'^\s*TABLE OF CONTENTS\s*$',
        r'^\s*UNITED STATES SECURITIES AND EXCHANGE COMMISSION\s*$',
        r'^\s*SECURITIES AND EXCHANGE COMMISSION\s*$',
        r'^\s*Form\s+10-[KQ](?:/A)?\s*$',
        r'^\s*PART\s+[IVXLC]+\s*$',
        r'^\s*Item\s+1A\.\s*Risk Factors\s*$',
        r'^\s*ITEM\s+1A\.\s*RISK FACTORS\s*$',
        r'^\s*SIGNATURES\s*$',
        r'^\s*Forward[- ]Looking Statements\s*$',
        r'^\s*INDEX\s*$'
    ]
    page_number_patterns = [
        r'^\s*Page\s+\d+(\s+of\s+\d+)?\s*$',
        r'^\s*\[\s*Page\s*\d+\s*\]\s*$',
        r'^\s*-\s*\d+\s*-\s*$',
        r'^\s*\d+\s*$'
    ]
    compiled_line_patterns = [re.compile(p) for p in (header_footer_patterns + page_number_patterns)]
    kept_lines = []
    for line in lines:
        if any(p.match(line) for p in compiled_line_patterns):
            continue
        kept_lines.append(line)
    text = '\n'.join(kept_lines)

    # Remove inline footnote markers like [1] or (1)
    text = re.sub(r'(?<=\w)\s*\[\d+\]', '', text)
    text = re.sub(r'(?<=\w)\s*\(\d+\)', '', text)

    # Fix hyphenated line breaks: e.g., "invest-\nments" -> "investments"
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)

    # Collapse newlines then normalize whitespace
    text = re.sub(r'\n+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()

    # Ensure space after sentence punctuation when followed by a letter
    text = re.sub(r'([.!?])([A-Z])', r'\1 \2', text)

    # Split into sentences and return one per line
    sentences = split_into_sentences(text)
    return '\n'.join(sentences)

def extract_risk_factors(soup):
    """
    Extract Risk Factors section from 10-K or 10-Q filing
    """
    # Look for Risk Factors section
    risk_section = None
    
    # Common patterns for Risk Factors section
    patterns = [
        'Item 1A. Risk Factors',
        'ITEM 1A. RISK FACTORS',
        'Risk Factors',
        'RISK FACTORS'
    ]
    
    for pattern in patterns:
        # Find elements containing the pattern
        elements = soup.find_all(text=lambda text: text and pattern in text)
        for element in elements:
            # Find the parent section
            section = element.parent
            while section and section.name not in ['div', 'section']:
                section = section.parent
            
            if section:
                # Extract text from this section
                text = section.get_text()
                if len(text) > 1000:  # Ensure we have substantial content
                    risk_section = text
                    break
        
        if risk_section:
            break
    
    # If no structured section found, try to extract from the entire document
    if not risk_section:
        full_text = soup.get_text()
        # Look for risk-related keywords
        risk_keywords = ['risk', 'Risk', 'RISK']
        for keyword in risk_keywords:
            if keyword in full_text:
                # Extract a reasonable portion around risk mentions
                start_idx = full_text.find(keyword)
                if start_idx > 0:
                    end_idx = min(start_idx + 50000, len(full_text))  # 50KB limit
                    risk_section = full_text[start_idx:end_idx]
                    break
    
    if not risk_section:
        return None

    return clean_risk_text(risk_section)