
import copy
import csv
import math
import statistics
import sys
import time

from pymongo import MongoClient

# ==================================================
# 1. CONFIGURATION
# ==================================================

if len(sys.argv) != 3:
    print("Usage:")
    print("py write_storage_test.py baseline 1")
    print("py write_storage_test.py static 1")
    sys.exit(1)

MODE = sys.argv[1].lower()
RUN = sys.argv[2]

if MODE not in ["baseline", "static"]:
    raise ValueError("Mode must be baseline or static.")

if RUN not in ["1", "2", "3"]:
    raise ValueError("Run must be 1, 2 or 3.")

RUN = int(RUN)

client = MongoClient("mongodb://localhost:27017/")
db = client["InventoryManagement"]

COLLECTIONS = {
    "Products": {
        "id_field": "productID",
        "indexes": [
            ("category", "category_1"),
            ("supplierID", "supplierID_1"),
            ("quantity", "quantity_1"),
            ("productID", "productID_1")
        ],
        "update_field": "quantity"
    },
    "Sales": {
        "id_field": "saleID",
        "indexes": [
            ("customerID", "customerID_1")
        ],
        "update_field": "customerID"
    },
    "StockTransactions": {
        "id_field": "transactionID",
        "indexes": [
            ("productID", "productID_1")
        ],
        "update_field": "productID"
    }
}

INSERTS_PER_COLLECTION = 100
UPDATES_PER_COLLECTION = 100

# ==================================================
# 2. CREATE FRESH TEST COLLECTIONS
# ==================================================

test_collections = {}

print(f"\nMode: {MODE.upper()}, Run: {RUN}")

for name, config in COLLECTIONS.items():

    source = db[name]
    test_name = f"{name}_WriteTest"

    if test_name in db.list_collection_names():
        db.drop_collection(test_name)

    target = db[test_name]

    # Copy original documents
    documents = list(source.find())

    if not documents:
        raise ValueError(f"{name} is empty.")

    target.insert_many(documents)

    # Apply the required index configuration
    if MODE == "static":

        for field, index_name in config["indexes"]:

            target.create_index(
                [(field, 1)],
                name=index_name
            )

    test_collections[name] = target

    print(
        f"{test_name}: {target.count_documents({})} "
        "documents copied."
    )

# ==================================================
# 3. PREPARE WRITE OPERATIONS
# ==================================================

operations = []

for name, config in COLLECTIONS.items():

    source_documents = list(db[name].find())

    id_field = config["id_field"]
    update_field = config["update_field"]

    target = test_collections[name]

    # Prepare inserts
    for i in range(INSERTS_PER_COLLECTION):

        document = copy.deepcopy(source_documents[i])

        document.pop("_id", None)

        document[id_field] = (
            f"WT{RUN}_{i}_{name}"
        )

        operations.append({
            "Collection": name,
            "Operation": "Insert",
            "Document": document
        })

    # Prepare updates
    for i in range(UPDATES_PER_COLLECTION):

        document = source_documents[i]

        identifier = document[id_field]

        if update_field == "quantity":
            update_value = document.get("quantity", 0) + 1

        elif update_field == "customerID":

            existing_customers = list(
                db["Customers"].distinct("customerID")
            )

            update_value = existing_customers[
                i % len(existing_customers)
            ]

        else:

            existing_products = list(
                db["Products"].distinct("productID")
            )

            update_value = existing_products[
                (i + 1) % len(existing_products)
            ]

        operations.append({
            "Collection": name,
            "Operation": "Update",
            "Identifier": identifier,
            "ID Field": id_field,
            "Update Field": update_field,
            "Update Value": update_value
        })

# ==================================================
# 4. WARM-UP
# ==================================================

print("\nPerforming warm-up operations...")

for operation in operations[:30]:

    collection = test_collections[
        operation["Collection"]
    ]

    if operation["Operation"] == "Insert":

        collection.insert_one(
            operation["Document"]
        )

        collection.delete_one({
            COLLECTIONS[
                operation["Collection"]
            ]["id_field"]:
            operation["Document"][
                COLLECTIONS[
                    operation["Collection"]
                ]["id_field"]
            ]
        })

    else:

        collection.update_one(
            {
                operation["ID Field"]:
                operation["Identifier"]
            },
            {
                "$set": {
                    operation["Update Field"]:
                    operation["Update Value"]
                }
            }
        )

# ==================================================
# 5. MEASURE INSERT AND UPDATE PERFORMANCE
# ==================================================

results = []

for operation in operations:

    collection = test_collections[
        operation["Collection"]
    ]

    start = time.perf_counter()

    if operation["Operation"] == "Insert":

        collection.insert_one(
            operation["Document"]
        )

    else:

        collection.update_one(
            {
                operation["ID Field"]:
                operation["Identifier"]
            },
            {
                "$set": {
                    operation["Update Field"]:
                    operation["Update Value"]
                }
            }
        )

    end = time.perf_counter()

    latency = (end - start) * 1000

    results.append({
        "Mode": MODE,
        "Run": RUN,
        "Collection": operation["Collection"],
        "Operation": operation["Operation"],
        "Latency (ms)": round(latency, 4)
    })

print("\nWrite testing completed.")

# ==================================================
# 6. COLLECT STORAGE STATISTICS
# ==================================================

storage_results = []

for name, target in test_collections.items():

    stats = db.command(
        "collStats",
        target.name
    )

    index_sizes = stats.get("indexSizes", {})

    total_index_size = sum(index_sizes.values())

    storage_results.append({
        "Mode": MODE,
        "Run": RUN,
        "Collection": name,
        "Documents": stats.get("count", 0),
        "Collection Size (bytes)": stats.get("size", 0),
        "Storage Size (bytes)": stats.get("storageSize", 0),
        "Total Index Size (bytes)": total_index_size,
        "Index Details": str(index_sizes)
    })

# ==================================================
# 7. SUMMARISE WRITE PERFORMANCE
# ==================================================

summary = []

groups = {}

for result in results:

    key = (
        result["Collection"],
        result["Operation"]
    )

    groups.setdefault(key, []).append(
        result["Latency (ms)"]
    )

for (collection, operation), latencies in groups.items():

    total_seconds = sum(latencies) / 1000

    summary.append({
        "Mode": MODE,
        "Run": RUN,
        "Collection": collection,
        "Operation": operation,
        "Operations": len(latencies),
        "Average Latency (ms)": round(
            statistics.mean(latencies), 4
        ),
        "Median Latency (ms)": round(
            statistics.median(latencies), 4
        ),
        "P95 Latency (ms)": round(
            sorted(latencies)[
                math.ceil(0.95 * len(latencies)) - 1
            ],
            4
        ),
        "Throughput (ops/sec)": round(
            len(latencies) / total_seconds, 4
        )
    })

# ==================================================
# 8. EXPORT RESULTS
# ==================================================

prefix = f"{MODE}_write_run{RUN}"

def export_csv(filename, data):

    with open(filename, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(data[0].keys())
        )

        writer.writeheader()
        writer.writerows(data)


export_csv(
    f"{prefix}_details.csv",
    results
)

export_csv(
    f"{prefix}_summary.csv",
    summary
)

export_csv(
    f"{prefix}_storage.csv",
    storage_results
)

print("\n====================================")
print("WRITE AND STORAGE TEST COMPLETED")
print("====================================")

print(f"Configuration: {MODE}")
print(f"Run: {RUN}")

print(f"Measured write operations: {len(results)}")

print("\nGenerated files:")
print(f"{prefix}_details.csv")
print(f"{prefix}_summary.csv")
print(f"{prefix}_storage.csv")

client.close()
