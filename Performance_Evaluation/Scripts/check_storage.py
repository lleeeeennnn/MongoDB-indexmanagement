
from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["InventoryManagement"]

collections = [
    "Products_WriteTest",
    "Sales_WriteTest",
    "StockTransactions_WriteTest"
]

for name in collections:

    stats = db.command("collStats", name)

    print("\nCollection:", name)
    print("Document count:", stats.get("count"))
    print("Logical data size:", stats.get("size"))
    print("Storage size:", stats.get("storageSize"))
    print("Total index size:", stats.get("totalIndexSize"))
    print("Index details:", stats.get("indexSizes"))

client.close()
