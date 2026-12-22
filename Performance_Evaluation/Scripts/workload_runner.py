
import csv
import json
import sys
import time
import math
import statistics
from collections import defaultdict

from pymongo import MongoClient

# ==================================================
# 1. CONFIGURATION
# ==================================================

if len(sys.argv) != 3:
    print("Usage:")
    print("py workload_runner.py baseline 1")
    print("py workload_runner.py static 1")
    sys.exit(1)

MODE = sys.argv[1].lower()
RUN_NUMBER = sys.argv[2]

if MODE not in ["baseline", "static"]:
    raise ValueError("Mode must be baseline or static.")

if RUN_NUMBER not in ["1", "2", "3"]:
    raise ValueError("Run number must be 1, 2 or 3.")

RUN_NUMBER = int(RUN_NUMBER)

client = MongoClient("mongodb://localhost:27017/")
db = client["InventoryManagement"]

WARMUP_OPERATIONS = 30

query_collections = {
    "Q1_Category": db["Products"],
    "Q2_Supplier": db["Products"],
    "Q3_Low_Stock": db["Products"],
    "Q4_Product_ID": db["Products"],
    "Q5_Customer_Sales": db["Sales"],
    "Q6_Stock_Transactions": db["StockTransactions"]
}

index_definitions = {
    "Products": [
        ("category", "category_1"),
        ("supplierID", "supplierID_1"),
        ("quantity", "quantity_1"),
        ("productID", "productID_1")
    ],
    "Sales": [
        ("customerID", "customerID_1")
    ],
    "StockTransactions": [
        ("productID", "productID_1")
    ]
}

# ==================================================
# 2. CONFIGURE INDEXES
# ==================================================

print(f"\nConfiguration: {MODE.upper()}, Run {RUN_NUMBER}")

if MODE == "baseline":

    print("Removing secondary indexes...")

    for collection_name, indexes in index_definitions.items():

        collection = db[collection_name]
        existing = collection.index_information()

        for field, index_name in indexes:

            if index_name in existing:
                collection.drop_index(index_name)

    print("Baseline configuration ready.")

else:

    print("Creating static indexes...")

    for collection_name, indexes in index_definitions.items():

        collection = db[collection_name]

        for field, index_name in indexes:

            collection.create_index(
                [(field, 1)],
                name=index_name
            )

    print("Static indexing configuration ready.")

# ==================================================
# 3. LOAD WORKLOAD PLAN
# ==================================================

workload_operations = defaultdict(list)

with open("workload_plan.csv", "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        row["Filter"] = json.loads(row["Filter"])

        workload_operations[row["Workload"]].append(row)

expected_workloads = [
    "W1_Product_Focused",
    "W2_Sales_Focused",
    "W3_Inventory_Focused"
]

for workload_name in expected_workloads:

    if len(workload_operations[workload_name]) != 300:

        raise ValueError(
            f"{workload_name} must contain exactly 300 operations."
        )

print("\nWorkload plan loaded successfully.")

# ==================================================
# 4. QUERY EXECUTION
# ==================================================

def execute_query(query_name, query_filter):

    collection = query_collections[query_name]

    start_time = time.perf_counter()

    documents = list(collection.find(query_filter))

    end_time = time.perf_counter()

    latency_ms = (end_time - start_time) * 1000

    return latency_ms, len(documents)


# ==================================================
# 5. EXPLAIN STATISTICS
# ==================================================

def get_explain_statistics(query_name, query_filter):

    collection = query_collections[query_name]

    explain_result = db.command(
        "explain",
        {
            "find": collection.name,
            "filter": query_filter
        },
        verbosity="executionStats"
    )

    execution_stats = explain_result.get(
        "executionStats", {}
    )

    query_planner = explain_result.get(
        "queryPlanner", {}
    )

    winning_plan = query_planner.get(
        "winningPlan", {}
    )

    stages = []

    def collect_stages(plan):

        if isinstance(plan, dict):

            stage = plan.get("stage")

            if stage and stage not in stages:
                stages.append(stage)

            for value in plan.values():

                if isinstance(value, (dict, list)):
                    collect_stages(value)

        elif isinstance(plan, list):

            for item in plan:
                collect_stages(item)

    collect_stages(winning_plan)

    return {
        "Documents Examined": execution_stats.get(
            "totalDocsExamined", 0
        ),
        "Keys Examined": execution_stats.get(
            "totalKeysExamined", 0
        ),
        "Execution Stages": " -> ".join(stages)
    }


# ==================================================
# 6. EXECUTE WORKLOADS
# ==================================================

detailed_results = []
workload_summaries = []

for workload_name in expected_workloads:

    operations = workload_operations[workload_name]

    print(f"\nRunning {workload_name}...")

    # ------------------------------
    # Warm-up
    # ------------------------------

    print("Performing 30 warm-up operations...")

    for operation in operations[:WARMUP_OPERATIONS]:

        execute_query(
            operation["Query"],
            operation["Filter"]
        )

    # ------------------------------
    # Measured execution
    # ------------------------------

    print("Starting measured execution...")

    workload_start = time.perf_counter()

    workload_results = []

    for operation in operations:

        latency_ms, returned = execute_query(
            operation["Query"],
            operation["Filter"]
        )

        workload_results.append({
            "Mode": MODE,
            "Run": RUN_NUMBER,
            "Workload": workload_name,
            "Operation": operation["Operation"],
            "Query": operation["Query"],
            "Value Type": operation["Value Type"],
            "Filter": json.dumps(operation["Filter"]),
            "Latency (ms)": round(latency_ms, 4),
            "Documents Returned": returned
        })

    workload_end = time.perf_counter()

    # Throughput uses query execution time only
    total_seconds = workload_end - workload_start

    latencies = [
        result["Latency (ms)"]
        for result in workload_results
    ]

    throughput = len(operations) / total_seconds

    # ------------------------------
    # Collect explain statistics
    # Separately from timed execution
    # ------------------------------

    print("Collecting explain statistics...")

    for result, operation in zip(
        workload_results, operations
    ):

        explain = get_explain_statistics(
            operation["Query"],
            operation["Filter"]
        )

        result["Documents Examined"] = (
            explain["Documents Examined"]
        )

        result["Keys Examined"] = (
            explain["Keys Examined"]
        )

        result["Execution Stages"] = (
            explain["Execution Stages"]
        )

        detailed_results.append(result)

    # ------------------------------
    # Workload summary
    # ------------------------------

    workload_summaries.append({

        "Mode": MODE,
        "Run": RUN_NUMBER,
        "Workload": workload_name,
        "Operations": len(operations),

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
            throughput, 4
        ),

        "Total Execution Time (sec)": round(
            total_seconds, 4
        ),

        "Average Documents Examined": round(
            statistics.mean([
                r["Documents Examined"]
                for r in workload_results
            ]),
            2
        ),

        "Average Keys Examined": round(
            statistics.mean([
                r["Keys Examined"]
                for r in workload_results
            ]),
            2
        )
    })

    print(f"Completed: {len(operations)} operations")

    print(
        f"Average latency: "
        f"{statistics.mean(latencies):.4f} ms"
    )

    print(
        f"Throughput: {throughput:.4f} ops/sec"
    )


# ==================================================
# 7. QUERY-LEVEL SUMMARY
# ==================================================

query_groups = defaultdict(list)

for result in detailed_results:

    key = (
        result["Workload"],
        result["Query"]
    )

    query_groups[key].append(result)

query_summaries = []

for (workload_name, query_name), results in query_groups.items():

    latencies = [
        result["Latency (ms)"]
        for result in results
    ]

    query_summaries.append({

        "Mode": MODE,
        "Run": RUN_NUMBER,
        "Workload": workload_name,
        "Query": query_name,
        "Operations": len(results),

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

        "Average Documents Examined": round(
            statistics.mean([
                r["Documents Examined"]
                for r in results
            ]),
            2
        ),

        "Average Keys Examined": round(
            statistics.mean([
                r["Keys Examined"]
                for r in results
            ]),
            2
        )
    })


# ==================================================
# 8. EXPORT CSV FILES
# ==================================================

prefix = f"{MODE}_run{RUN_NUMBER}"


def export_csv(filename, rows):

    if not rows:
        raise ValueError(f"No data to export: {filename}")

    with open(filename, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(rows)


export_csv(
    f"{prefix}_workload_details.csv",
    detailed_results
)

export_csv(
    f"{prefix}_workload_summary.csv",
    workload_summaries
)

export_csv(
    f"{prefix}_query_summary.csv",
    query_summaries
)


# ==================================================
# 9. COMPLETION
# ==================================================

print("\n====================================")
print("EXPERIMENT COMPLETED")
print("====================================")

print(f"Configuration: {MODE}")
print(f"Run: {RUN_NUMBER}")
print("Measured operations: 900")
print("Warm-up operations: 90")

print("\nGenerated files:")

print(f"{prefix}_workload_details.csv")
print(f"{prefix}_workload_summary.csv")
print(f"{prefix}_query_summary.csv")

client.close()
