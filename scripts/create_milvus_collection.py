from pymilvus import connections, FieldSchema, CollectionSchema, DataType, Collection
from pymilvus import list_collections

# Connect to Milvus
connections.connect(host="localhost", port="19530")

# Define fields
fields = [
    FieldSchema(name="filing_id", dtype=DataType.INT64, is_primary=True, auto_id=False),
    FieldSchema(name="chunk_index", dtype=DataType.INT64),
    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1536),
    FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=2048),
    FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=128),
    FieldSchema(name="filing_date", dtype=DataType.VARCHAR, max_length=32),
]

schema = CollectionSchema(fields, description="SEC 10-K risk factor chunks")

# Create collection
collection_name = "risk_factors"
if collection_name in list_collections():
    print(f"Collection '{collection_name}' already exists.")
else:
    Collection(name=collection_name, schema=schema)
    print(f"Collection '{collection_name}' created successfully.")