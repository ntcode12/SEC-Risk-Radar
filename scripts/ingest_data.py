#!/usr/bin/env python3
"""
Sample data ingestion script for 10-K Risk Radar
Inserts sample company and filing data into PostgreSQL database
"""

import boto3
import psycopg2
import logging
from datetime import datetime, timedelta
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# AWS SSM client
ssm_client = boto3.client('ssm', region_name='us-east-1')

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
        return os.environ.get(parameter_name.split('/')[-1].replace('-', '_').upper())

def get_db_connection():
    """Get PostgreSQL database connection"""
    environment = os.environ.get('ENVIRONMENT', 'dev')
    
    rds_endpoint = get_ssm_parameter(f'/risk-radar/{environment}/rds-endpoint')
    db_username = get_ssm_parameter(f'/risk-radar/{environment}/db-username')
    db_password = get_ssm_parameter(f'/risk-radar/{environment}/db-password')
    
    return psycopg2.connect(
        host=rds_endpoint,
        database='risk_radar',
        user=db_username,
        password=db_password
    )

def create_sample_data():
    """Create sample companies and risk factors data"""
    companies = [
        {
            'name': 'Apple Inc.',
            'ticker': 'AAPL',
            'cik': '0000320193',
            'sector': 'Technology'
        },
        {
            'name': 'Microsoft Corporation',
            'ticker': 'MSFT',
            'cik': '0000789019',
            'sector': 'Technology'
        },
        {
            'name': 'Amazon.com Inc.',
            'ticker': 'AMZN',
            'cik': '0001018724',
            'sector': 'Consumer Discretionary'
        },
        {
            'name': 'Alphabet Inc.',
            'ticker': 'GOOGL',
            'cik': '0001652044',
            'sector': 'Technology'
        },
        {
            'name': 'Tesla Inc.',
            'ticker': 'TSLA',
            'cik': '0001318605',
            'sector': 'Consumer Discretionary'
        },
        {
            'name': 'NVIDIA Corporation',
            'ticker': 'NVDA',
            'cik': '0001045810',
            'sector': 'Technology'
        },
        {
            'name': 'JPMorgan Chase & Co.',
            'ticker': 'JPM',
            'cik': '0000019617',
            'sector': 'Financial Services'
        },
        {
            'name': 'Johnson & Johnson',
            'ticker': 'JNJ',
            'cik': '0000200404',
            'sector': 'Healthcare'
        },
        {
            'name': 'UnitedHealth Group Inc.',
            'ticker': 'UNH',
            'cik': '0000731766',
            'sector': 'Healthcare'
        },
        {
            'name': 'Berkshire Hathaway Inc.',
            'ticker': 'BRK.A',
            'cik': '0001067983',
            'sector': 'Financial Services'
        }
    ]
    
    sample_risk_factors = [
        "Cybersecurity risks pose significant threats to our business operations and customer data. We face increasing sophisticated cyber attacks that could result in data breaches, system disruptions, and reputational damage.",
        "Financial market volatility and economic uncertainty may adversely affect our business results, financial condition, and stock price performance.",
        "Operational risks including natural disasters, pandemics, and geopolitical tensions could disrupt our global operations and supply chain networks.",
        "Regulatory changes in key markets could significantly impact our business model and compliance costs. New data privacy regulations and antitrust scrutiny may require substantial operational changes.",
        "Competition from both established companies and new market entrants continues to intensify, potentially affecting our market share and profitability.",
        "Technology disruption and rapid innovation cycles require continuous investment in research and development, and may render existing products obsolete.",
        "Climate change and environmental regulations may require significant capital expenditures for compliance and sustainability initiatives.",
        "Supply chain disruptions from various factors including natural disasters, geopolitical events, and supplier failures could impact our ability to deliver products and services.",
        "Market competition from both established players and emerging startups continues to intensify, potentially affecting our market share and pricing power.",
        "Technology disruption and rapid innovation cycles require continuous investment in R&D and may render existing products obsolete.",
        "Environmental regulations and climate change policies may require significant capital expenditures for compliance and sustainability initiatives.",
        "Geopolitical tensions and trade disputes between major economies could impact our international operations and market access.",
        "Talent acquisition and retention challenges in competitive labor markets may affect our ability to execute strategic initiatives and maintain innovation."
    ]
    
    return companies, sample_risk_factors

def insert_sample_data():
    """Insert sample data into the database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        companies, risk_factors = create_sample_data()
        
        # Insert companies
        logger.info("Inserting sample companies...")
        for company in companies:
            cursor.execute("""
                INSERT INTO companies (company_name, ticker, cik, sector)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (cik) DO NOTHING
            """, (company['name'], company['ticker'], company['cik'], company['sector']))
        
        # Insert sample filings
        logger.info("Inserting sample filings...")
        base_date = datetime.now() - timedelta(days=30)
        
        for i, company in enumerate(companies):
            # Create multiple filings per company
            for j in range(3):
                filing_date = base_date + timedelta(days=(i * 3 + j) * 2)
                
                # Get a sample risk factor
                risk_factor_text = risk_factors[i % len(risk_factors)]
                
                # Insert filing
                cursor.execute("""
                    INSERT INTO filings (
                        company_name, company_ticker, company_cik, 
                        filing_date, accession_number, filing_url,
                        risk_factors_text, embedding_generated
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                """, (
                    company['name'], company['ticker'], company['cik'],
                    filing_date.date(), f"000{company['cik']}-{j+1:06d}",
                    f"https://www.sec.gov/Archives/edgar/data/{company['cik']}/sample-filing-{j+1}.htm",
                    risk_factor_text, False
                ))
                
                filing_id = cursor.fetchone()[0]
                
                # Update filings with risk topics array
                topics = ["cybersecurity", "supply_chain", "regulatory", "financial", "operational"]
                cursor.execute("""
                    UPDATE filings 
                    SET risk_topics = %s
                    WHERE id = %s
                """, (topics[:3], filing_id))
        
        conn.commit()
        logger.info("Sample data inserted successfully!")
        
        # Show summary
        cursor.execute("SELECT COUNT(*) FROM companies")
        company_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM filings")
        filing_count = cursor.fetchone()[0]
        
        logger.info(f"Database now contains {company_count} companies and {filing_count} filings")
        
        cursor.close()
        conn.close()
        
        return True
        
    except Exception as e:
        logger.error(f"Error inserting sample data: {e}")
        return False

def main():
    """Main function to run data ingestion"""
    print("🚀 10-K Risk Radar Data Ingestion")
    print("=" * 50)
    
    try:
        success = insert_sample_data()
        if success:
            print("✅ Sample data ingestion completed successfully!")
            print("📊 Database now contains sample companies and filings")
            print("🔗 You can now test the API endpoints with real data")
        else:
            print("❌ Data ingestion failed")
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()