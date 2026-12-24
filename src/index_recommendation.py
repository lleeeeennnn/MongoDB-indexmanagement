import json
import sys
from pathlib import Path
from pymongo import MongoClient

BASE_DIR = Path(__file__).resolve().parent
ANALYSIS_PATH = BASE_DIR / "workload_analysis.json"
GLOBAL_OUT = BASE_DIR / "recommendations.json"
ADAPTIVE_OUT = BASE_DIR / "recommendations_adaptive.json"

TOP_K = 2


def get_db():
    return MongoClient("mongodb://localhost:27017/")["InventoryManagement"]


def make_recs(fields_dict):
    recs = []
    for key, counts in fields_dict.items():
        if "." not in key:
            continue
        col, field = key.split(".", 1)
        eq = counts.get("equality", 0)
        rng = counts.get("range", 0)
        recs.append({
            "collection": col,
            "fields": [field],
            "type": "single",
            "order": "equality" if eq >= rng else "range",
            "frequency": eq + rng,
        })
    # sort from most frequently queried to least
    recs.sort(key=lambda x: x["frequency"], reverse=True)
    return recs


def main():
    analysis = json.loads(ANALYSIS_PATH.read_text(encoding="utf-8"))

    # global list: keep fields with freq >= 50
    global_recs = [r for r in make_recs(analysis["field_access"]) if r["frequency"] >= 50]
    GLOBAL_OUT.write_text(json.dumps(global_recs, indent=2), encoding="utf-8")
    print("Global:", len(global_recs))

    # adaptive list: pick top 2 fields for each workload
    adaptive_recs = {}
    for wl, fields in analysis["field_access_by_workload"].items():
        adaptive_recs[wl] = make_recs(fields)[:TOP_K]
    ADAPTIVE_OUT.write_text(json.dumps(adaptive_recs, indent=2), encoding="utf-8")
    print("Adaptive:")
    for wl, recs in adaptive_recs.items():
        print(" ", wl, [f"{r['collection']}.{r['fields'][0]}" for r in recs])

    # optional: actually create global indexes in MongoDB
    if "--apply" in sys.argv:
        db = get_db()
        for r in global_recs:
            db[r["collection"]].create_index([(r["fields"][0], 1)])
        print("Applied global indexes.")


if __name__ == "__main__":
    main()