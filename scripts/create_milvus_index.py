from pymilvus import connections, Collection

connections.connect(host="localhost", port="19530")

collection = Collection("risk_factors")
index_params = {
    "metric_type": "L2",  # Use L2 for distance-based similarity
    "index_type": "IVF_FLAT",
    "params": {"nlist": 128}
}
collection.create_index(field_name="embedding", index_params=index_params)
print("Index created on 'embedding' field.")