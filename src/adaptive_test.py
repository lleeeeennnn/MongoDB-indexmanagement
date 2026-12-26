import csv
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path

from pymongo import MongoClient

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent

PLAN_PATH = REPO_ROOT / "Performance_Evaluation" / "Workload" / "workload_plan.csv"
ADAPTIVE_PATH = BASE_DIR / "recommendations_adaptive.json"
OUT_DIR = REPO_ROOT / "Performance_Evaluation" / "Results" / "Adaptive_Results"

WARMUP = 30

QUERY_COLLECTIONS = {
    "Q1_Category": "Products",
    "Q2_Supplier": "Products",
    "Q3_Low_Stock": "Products",
    "Q4_Product_ID": "Products",
    "Q5_Customer_Sales": "Sales",
    "Q6_Stock_Transactions": "StockTransactions",
}

# all secondary indexes used by the static configuration (to remove before adaptive run)
ALL_SECONDARY_INDEXES = {
    "Products": ["category_1", "supplierID_1", "quantity_1", "productID_1"],
    "Sales": ["customerID_1"],
    "StockTransactions": ["productID_1"],
}


def get_db():
    client = MongoClient("mongodb://localhost:27017/")
    return client["InventoryManagement"]


def drop_all_secondary_indexes(db):
    for col, index_names in ALL_SECONDARY_INDEXES.items():
        existing = db[col].index_information()
        for name in index_names:
            if name in existing:
                db[col].drop_index(name)


def create_workload_indexes(db, recs):
    created = []
    for r in recs:
        col = r["collection"]
        field = r["fields"][0]
        name = db[col].create_index([(field, 1)])
        created.append(f"{col}.{field} ({name})")
    return created


def load_plan():
    workloads = defaultdict(list)
    with PLAN_PATH.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            wl = (row.get("Workload") or "").strip()
            q = (row.get("Query") or "").strip()
            if not wl or not q:
                continue
            row["Workload"] = wl
            row["Query"] = q
            row["Filter"] = json.loads(row["Filter"])
            workloads[wl].append(row)
    return workloads


def explain_stats(db, collection_name, flt):
    res = db.command(
        "explain",
        {"find": collection_name, "filter": flt},
        verbosity="executionStats",
    )
    es = res.get("executionStats", {})
    return {
        "docs_examined": es.get("totalDocsExamined", 0),
        "keys_examined": es.get("totalKeysExamined", 0),
    }


def main():
    db = get_db()
    workloads = load_plan()
    adaptive = json.loads(ADAPTIVE_PATH.read_text(encoding="utf-8"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    all_rows = []
    summary_rows = []

    for wl_name, recs in adaptive.items():
        print(f"\n=== {wl_name} ===")
        # 1. reset secondary indexes and create only this workload's top-2
        drop_all_secondary_indexes(db)
        created = create_workload_indexes(db, recs)
        print("Created:", created)

        ops = workloads.get(wl_name, [])
        if len(ops) != 300:
            print(f"Warning: {wl_name} has {len(ops)} operations (expected 300)")

        # 2. warm-up
        for op in ops[:WARMUP]:
            col_name = QUERY_COLLECTIONS[op["Query"]]
            list(db[col_name].find(op["Filter"]))

        # 3. measured run
        latencies = []
        docs_examined_list = []
        keys_examined_list = []

        for op in ops:
            col_name = QUERY_COLLECTIONS[op["Query"]]
            flt = op["Filter"]

            start = time.perf_counter()
            docs = list(db[col_name].find(flt))
            end = time.perf_counter()

            latency_ms = (end - start) * 1000
            latencies.append(latency_ms)

            ex = explain_stats(db, col_name, flt)
            docs_examined_list.append(ex["docs_examined"])
            keys_examined_list.append(ex["keys_examined"])

            all_rows.append({
                "Mode": "adaptive",
                "Workload": wl_name,
                "Operation": op.get("Operation", ""),
                "Query": op["Query"],
                "Filter": json.dumps(flt),
                "Latency (ms)": round(latency_ms, 4),
                "Documents Returned": len(docs),
                "Documents Examined": ex["docs_examined"],
                "Keys Examined": ex["keys_examined"],
            })

        sorted_lat = sorted(latencies)
        p95 = sorted_lat[math.ceil(0.95 * len(sorted_lat)) - 1] if sorted_lat else 0
        total_sec = sum(latencies) / 1000 if latencies else 0
        throughput = len(latencies) / total_sec if total_sec > 0 else 0

        summary_rows.append({
            "Mode": "adaptive",
            "Workload": wl_name,
            "Operations": len(latencies),
            "Indexes Used": ", ".join(f"{r['collection']}.{r['fields'][0]}" for r in recs),
            "Average Latency (ms)": round(statistics.mean(latencies), 4),
            "Median Latency (ms)": round(statistics.median(latencies), 4),
            "P95 Latency (ms)": round(p95, 4),
            "Throughput (ops/sec)": round(throughput, 4),
            "Average Documents Examined": round(statistics.mean(docs_examined_list), 2),
            "Average Keys Examined": round(statistics.mean(keys_examined_list), 2),
        })

        print(
            f"{wl_name}: avg={statistics.mean(latencies):.4f} ms, "
            f"throughput={throughput:.2f} ops/s, "
            f"avg docs examined={statistics.mean(docs_examined_list):.2f}"
        )

    # 4. export
    def write_csv(path, rows):
        if not rows:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    write_csv(OUT_DIR / "adaptive_workload_details.csv", all_rows)
    write_csv(OUT_DIR / "adaptive_workload_summary.csv", summary_rows)

    print("\nSaved:")
    print(OUT_DIR / "adaptive_workload_details.csv")
    print(OUT_DIR / "adaptive_workload_summary.csv")


if __name__ == "__main__":
    main()