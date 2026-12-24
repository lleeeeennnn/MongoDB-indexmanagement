import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent

PLAN_PATHS = [
    REPO_ROOT / "Performance_Evaluation" / "Workload" / "workload_plan.csv",
    REPO_ROOT / "workload_plan.csv",
    BASE_DIR / "workload_plan.csv",
]
OUT_PATH = BASE_DIR / "workload_analysis.json"

# map each query type to its collection, field and filter type
QUERY_MAP = {
    "Q1_Category": ("Products", "category", "equality"),
    "Q2_Supplier": ("Products", "supplierID", "equality"),
    "Q3_Low_Stock": ("Products", "quantity", "range"),
    "Q4_Product_ID": ("Products", "productID", "equality"),
    "Q5_Customer_Sales": ("Sales", "customerID", "equality"),
    "Q6_Stock_Transactions": ("StockTransactions", "productID", "equality"),
}


def find_plan():
    for p in PLAN_PATHS:
        if p.exists():
            return p
    raise FileNotFoundError("workload_plan.csv not found")


def main():
    plan_path = find_plan()

    workload_counts = defaultdict(Counter)
    query_counts = Counter()
    field_access = defaultdict(lambda: {"equality": 0, "range": 0})
    field_by_workload = defaultdict(lambda: defaultdict(lambda: {"equality": 0, "range": 0}))

    with plan_path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            wl = (row.get("Workload") or "").strip()
            q = (row.get("Query") or "").strip()
            if not wl or not q:
                continue

            workload_counts[wl][q] += 1
            query_counts[q] += 1

            # count how often each field is used in filters
            if q in QUERY_MAP:
                col, field, typ = QUERY_MAP[q]
                key = f"{col}.{field}"
                field_access[key][typ] += 1
                field_by_workload[wl][key][typ] += 1

    analysis = {
        "total_operations": sum(query_counts.values()),
        "workload_query_counts": {wl: dict(c) for wl, c in workload_counts.items()},
        "query_counts": dict(query_counts),
        "field_access": {k: dict(v) for k, v in field_access.items()},
        "field_access_by_workload": {
            wl: {k: dict(v) for k, v in fields.items()}
            for wl, fields in field_by_workload.items()
        },
    }

    OUT_PATH.write_text(json.dumps(analysis, indent=2), encoding="utf-8")
    print("Saved", OUT_PATH)
    print("Operations:", analysis["total_operations"])


if __name__ == "__main__":
    main()