import sys
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from awsglue.dynamicframe import DynamicFrame
from pyspark.sql.functions import *
from pyspark.sql.types import *
import json
import re
from datetime import datetime

# Initialize Glue context
args = getResolvedOptions(sys.argv, ['JOB_NAME', 's3_bucket', 'database_name'])
sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

# Get parameters
s3_bucket = args['s3_bucket']
database_name = args['database_name']

def extract_risk_topics(text):
    """
    Extract risk topics from text using keyword matching
    """
    if not text:
        return []
    
    risk_topics = []
    
    # Define risk topic keywords
    topic_keywords = {
        'cybersecurity': ['cybersecurity', 'cyber', 'security', 'hack', 'breach', 'data breach', 'malware', 'ransomware'],
        'supply_chain': ['supply chain', 'supplier', 'logistics', 'inventory', 'procurement', 'vendor'],
        'regulatory': ['regulation', 'regulatory', 'compliance', 'legal', 'litigation', 'lawsuit', 'fines'],
        'financial': ['financial', 'credit', 'debt', 'liquidity', 'cash flow', 'revenue', 'profit'],
        'operational': ['operational', 'operations', 'production', 'manufacturing', 'facility'],
        'market': ['market', 'competition', 'competitive', 'pricing', 'demand', 'customer'],
        'technology': ['technology', 'digital', 'innovation', 'research', 'development', 'patent'],
        'environmental': ['environmental', 'climate', 'sustainability', 'carbon', 'emissions', 'green'],
        'geopolitical': ['geopolitical', 'political', 'trade', 'tariffs', 'sanctions', 'international'],
        'talent': ['talent', 'employee', 'workforce', 'labor', 'recruitment', 'retention']
    }
    
    text_lower = text.lower()
    
    for topic, keywords in topic_keywords.items():
        for keyword in keywords:
            if keyword in text_lower:
                risk_topics.append(topic)
                break
    
    return list(set(risk_topics))  # Remove duplicates

def clean_text(text):
    """
    Clean and normalize text
    """
    if not text:
        return ""
    
    # Remove extra whitespace
    text = re.sub(r'\s+', ' ', text)
    
    # Remove special characters but keep basic punctuation
    text = re.sub(r'[^\w\s\.\,\!\?\;\:\-\(\)]', '', text)
    
    return text.strip()

def parse_json_content(content):
    """
    Parse JSON content and extract relevant fields
    """
    try:
        data = json.loads(content)
        
        # Extract risk factors text
        risk_text = data.get('risk_factors_text', '')
        cleaned_text = clean_text(risk_text)
        
        # Extract risk topics
        risk_topics = extract_risk_topics(cleaned_text)
        
        return {
            'company_name': data.get('company_name', ''),
            'company_cik': data.get('company_cik', ''),
            'company_ticker': data.get('company_ticker', ''),
            'filing_date': data.get('filing_date', ''),
            'accession_number': data.get('accession_number', ''),
            'filing_url': data.get('filing_url', ''),
            'extraction_date': data.get('extraction_date', ''),
            'risk_factors_text': cleaned_text,
            'risk_topics': risk_topics,
            'text_length': len(cleaned_text),
            'processed_at': datetime.now().isoformat()
        }
    except Exception as e:
        print(f"Error parsing JSON content: {str(e)}")
        return None

# Read raw data from S3
raw_data = glueContext.create_dynamic_frame.from_catalog(
    database=database_name,
    table_name="raw_data"
)

# Convert to Spark DataFrame
raw_df = raw_data.toDF()

# Parse JSON content
parse_udf = udf(parse_json_content, StructType([
    StructField("company_name", StringType(), True),
    StructField("company_cik", StringType(), True),
    StructField("company_ticker", StringType(), True),
    StructField("filing_date", StringType(), True),
    StructField("accession_number", StringType(), True),
    StructField("filing_url", StringType(), True),
    StructField("extraction_date", StringType(), True),
    StructField("risk_factors_text", StringType(), True),
    StructField("risk_topics", ArrayType(StringType()), True),
    StructField("text_length", IntegerType(), True),
    StructField("processed_at", StringType(), True)
]))

# Apply parsing
parsed_df = raw_df.withColumn("parsed_data", parse_udf(col("content")))

# Extract fields from parsed data
curated_df = parsed_df.select(
    col("parsed_data.company_name").alias("company_name"),
    col("parsed_data.company_cik").alias("company_cik"),
    col("parsed_data.company_ticker").alias("company_ticker"),
    col("parsed_data.filing_date").alias("filing_date"),
    col("parsed_data.accession_number").alias("accession_number"),
    col("parsed_data.filing_url").alias("filing_url"),
    col("parsed_data.extraction_date").alias("extraction_date"),
    col("parsed_data.risk_factors_text").alias("risk_factors_text"),
    col("parsed_data.risk_topics").alias("risk_topics"),
    col("parsed_data.text_length").alias("text_length"),
    col("parsed_data.processed_at").alias("processed_at")
).filter(col("company_name").isNotNull())

# Add partition columns
curated_df = curated_df.withColumn("year", year(to_date(col("filing_date"), "yyyy-MM-dd")))
curated_df = curated_df.withColumn("month", month(to_date(col("filing_date"), "yyyy-MM-dd")))

# Write to S3 in Parquet format
curated_df.write \
    .mode("append") \
    .partitionBy("year", "month") \
    .parquet(f"s3://{s3_bucket}/curated/")

# Create risk topics table
risk_topics_df = curated_df.select(
    col("company_cik"),
    col("company_name"),
    col("filing_date"),
    col("accession_number"),
    explode(col("risk_topics")).alias("risk_topic")
).filter(col("risk_topic").isNotNull())

# Write risk topics to S3
risk_topics_df.write \
    .mode("append") \
    .partitionBy("risk_topic") \
    .parquet(f"s3://{s3_bucket}/curated/risk_topics/")

# Create summary statistics
summary_df = curated_df.groupBy("company_name", "filing_date") \
    .agg(
        count("*").alias("num_risk_sections"),
        sum("text_length").alias("total_text_length"),
        collect_list("risk_topics").alias("all_risk_topics")
    )

# Write summary to S3
summary_df.write \
    .mode("append") \
    .parquet(f"s3://{s3_bucket}/curated/summary/")

print(f"ETL job completed. Processed {curated_df.count()} records.")

job.commit() 