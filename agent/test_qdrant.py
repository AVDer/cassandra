import os
import dotenv

from qdrant_client import QdrantClient, models

dotenv.load_dotenv()

# 1. Connect to the local Docker instance
client = QdrantClient(url="http://localhost:6333", api_key=os.getenv("QDRANT_API_KEY"))

collection_name = "demo_collection"

# 2. Create a collection (recreate cleanly if re-running the script)
if client.collection_exists(collection_name):
    client.delete_collection(collection_name)

client.create_collection(
    collection_name=collection_name,
    vectors_config=models.VectorParams(
        size=4,
        distance=models.Distance.COSINE,
    ),
)

# 3. Insert points (id, vector, and optional JSON payload)
client.upsert(
    collection_name=collection_name,
    points=[
        models.PointStruct(
            id=1,
            vector=[0.05, 0.61, 0.76, 0.74],
            payload={"title": "Document A", "category": "notes"},
        ),
        models.PointStruct(
            id=2,
            vector=[0.19, 0.81, 0.75, 0.11],
            payload={"title": "Document B", "category": "docs"},
        ),
        models.PointStruct(
            id=3,
            vector=[0.92, 0.04, 0.12, 0.08],
            payload={"title": "Document C", "category": "notes"},
        ),
    ],
)

# 4. Search for nearest neighbors
results = client.query_points(
    collection_name=collection_name,
    query=[0.20, 0.80, 0.70, 0.15],
    limit=2,
)

for point in results.points:
    print(f"ID={point.id}, score={point.score:.4f}, payload={point.payload}")