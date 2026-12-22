
from pymongo import MongoClient
import time
import csv
import math
import statistics

# ==========================================
# EXPERIMENT SETTINGS
# ==========================================

# Change this to "baseline" or "static"
MODE = "static"

WARMUP_RUNS = 2
TEST_RUNS = 30

client = MongoClient("mongodb://localhost:27017/")
db = client["InventoryManagement"]
products = db["Products"]

# ==========================================
# QUERY OPERATIONS
# ==========================================

queries = [
    {
        "name": "Search by Category",
        "filter": {"category": "Mouse"}
    },
    {
        "name": "Search by Supplier",
        "filter": {"supplierID": "S042"}
    },
    {
        "name": "Find Low Stock Products",
        "filter": {"quantity": {"$lte": 10}}
    }
]

# ==========================================
# INDEX CONFIGURATION
# ==========================================

static_indexes = [
    ("category", "category_1"),
    ("supplierID", "supplierID_1"),
    ("quantity", "quantity_1")
]

def configure_indexes():

    if MODE == "baseline":

        # Remove only the secondary indexes
        # created for this experiment
        for _, index_name in static_indexes:
            try:
                products.drop_index(index_name)
                print(f"Removed index: {index_name}")
            except Exception:
                pass

        print("\nBaseline configuration selected.")

    elif MODE == "static":

        for field, index_name in static_indexes:
            products.create_index(
                [(field, 1)],
                name=index_name
            )

        print("\nStatic indexing configuration selected.")

    else:
        raise ValueError("MODE must be baseline or static")


# ==========================================
# EXECUTION PLAN HELPER
# ==========================================

def find_stages(plan):

    stages = []

    if isinstance(plan, dict):

        if "stage" in plan:
            stages.append(plan["stage"])

        for value in plan.values():
            if isinstance(value, (dict, list)):
                stages.extend(find_stages(value))

    elif isinstance(plan, list):

        for item in plan:
            stages.extend(find_stages(item))

    return stages


# ==========================================
# PERFORMANCE TESTING
# ==========================================

def run_benchmark():

    configure_indexes()

    results = []

    for query in queries:

        query_times = []

        print("\nTesting:", query["name"])

        # Warm-up executions
        for _ in range(WARMUP_RUNS):
            list(products.find(query["filter"]))

        # Measured executions
        for run in range(TEST_RUNS):

            start = time.perf_counter()

            documents = list(
                products.find(query["filter"])
            )

            end = time.perf_counter()

            elapsed = (end - start) * 1000

            query_times.append(elapsed)

        # MongoDB execution statistics
        stats = db.command(
            "explain",
            {
                "find": "Products",
                "filter": query["filter"]
            },
            verbosity="executionStats"
        )

        execution_stats = stats["executionStats"]

        winning_plan = stats["queryPlanner"]["winningPlan"]

        stages = find_stages(winning_plan)

        # Calculate performance measurements
        sorted_times = sorted(query_times)

        p95_index = math.ceil(0.95 * len(sorted_times)) - 1
        p95_latency = sorted_times[p95_index]

        result = {
            "Configuration": MODE,
            "Query": query["name"],
            "Average Latency (ms)": round(
                statistics.mean(query_times), 3
            ),
            "Median Latency (ms)": round(
                statistics.median(query_times), 3
            ),
            "P95 Latency (ms)": round(
                p95_latency, 3
            ),
            "Documents Examined": execution_stats[
                "totalDocsExamined"
            ],
            "Documents Returned": execution_stats[
                "nReturned"
            ],
            "Execution Stages": " -> ".join(stages)
        }

        results.append(result)

        print(result)

    # Save results to CSV
    filename = f"{MODE}_benchmark_results.csv"

    with open(filename, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )

        writer.writeheader()
        writer.writerows(results)

    print("\nBenchmark completed!")
    print("Results saved to:", filename)


try:
    run_benchmark()

finally:
    client.close()
