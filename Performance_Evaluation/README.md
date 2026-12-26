# Performance Evaluation

## 1. Overview

This folder contains the scripts, workload configurations and experimental results for evaluating MongoDB query and write performance in the Inventory Management System.

The evaluation compares two configurations:

- **Baseline:** MongoDB collections using only the default `_id` indexes, without additional secondary indexes.
- **Static Indexing:** MongoDB collections using predefined secondary indexes to improve query performance.
- **Adaptive Indexing:** MongoDB collections using workload-based Top-2 recommended indexes for each workload.

The experiments establish a performance baseline for evaluating the adaptive index management approach.

## 2. Database Environment

**Database:** InventoryManagement

**Collections used:**
- Products
- Sales
- StockTransactions

The experiments use the existing inventory database prepared for the group project.

## 3. Index Configuration

The static indexing configuration uses the following secondary indexes:

| Collection | Index |
|---|---|
| Products | category_1 |
| Products | supplierID_1 |
| Products | quantity_1 |
| Products | productID_1 |
| Sales | customerID_1 |
| StockTransactions | productID_1 |

The baseline configuration does not include these additional secondary indexes.

## 4. Workload Design

Three read workload scenarios were designed, with 300 operations per workload and 900 operations in total.

| Workload | Description | Operations |
|---|---|---:|
| W1 | Product-Focused | 300 |
| W2 | Sales-Focused | 300 |
| W3 | Inventory-Focused | 300 |
| **Total** | | **900** |

Each query type uses a 50:50 distribution of fixed and varied query values.

The workload configuration is stored in `Workload/workload_plan.csv`.

## 5. Experimental Methodology

The experiments were conducted under two configurations:

1. Run the workload using the baseline configuration.
2. Run the same workload using static indexing.
3. Repeat each configuration three times.
4. Record query and workload performance metrics.
5. Compare the results between configurations.

Write performance was also evaluated using insert and update operations on temporary test collections. Each run measured 600 operations, consisting of 300 inserts and 300 updates, after a warm-up phase.

Three runs were conducted for both baseline and static indexing configurations.

## 6. Performance Metrics

The evaluation considers the following metrics:

- **Average Latency:** Average time required to execute an operation.
- **Median Latency:** Middle latency value in the measured observations.
- **P95 Latency:** Latency below which 95% of measured observations fall.
- **Throughput:** Number of operations completed per second.
- **Documents Examined:** Number of documents examined during query execution.
- **Documents Returned:** Number of documents returned by a query.
- **Execution Plan:** Query execution stages used by MongoDB.
- **Index Storage:** Storage occupied by indexes.

## 7. Experimental Results

### 7.1 Read Performance

The repeated read benchmark results show lower average query latency under static indexing across all three workloads.

| Workload | Baseline Average (ms) | Static Average (ms) | Improvement |
|---|---:|---:|---:|
| W1 Product-Focused | 10.246 | 4.160 | 59.40% |
| W2 Sales-Focused | 8.514 | 2.321 | 72.74% |
| W3 Inventory-Focused | 8.677 | 2.894 | 66.65% |

### 7.2 Write Performance

Insert and update operations were tested under both configurations. The detailed results, summaries and storage measurements are provided in `Results/Write_Benchmark_Results/`.

Static indexes may introduce additional write overhead because index entries must also be maintained when documents are inserted or updated.

### 7.3 Execution Plan Comparison

The baseline queries used collection scans (COLLSCAN).

With static indexing, the queries used index scans followed by document fetching (FETCH → IXSCAN).

The execution plan evidence is available in `Results/Explain_Plan_Evidence/Explain_Plan_Evidence.xlsx`.

### 7.4 Storage Evaluation

The static secondary indexes occupied a total of 335,872 bytes (approximately 328 KB).

The storage measurements are documented alongside the write benchmark results.

### 7.5 Adaptive Indexing Results

Adaptive indexing used only two recommended indexes per workload instead of six.

| Workload | Indexes Used | Average Latency (ms) | Throughput (ops/s) | Avg Documents Examined |
|---|---|---:|---:|---:|
| W1 Product-Focused | Products.category, Products.supplierID | 3.7629 | 265.75 | 2231.43 |
| W2 Sales-Focused | Sales.customerID, Products.category | 2.5269 | 395.75 | 1395.05 |
| W3 Inventory-Focused | Products.quantity, StockTransactions.productID | 2.9582 | 338.04 | 1440.70 |

The adaptive results are stored in `Results/Adaptive_Results/`.

## 8. Folder Structure

```text
Performance_Evaluation/
│
├── README.md
│
├── Scripts/
│   ├── workload_runner.py
│   ├── benchmark_queries.py
│   ├── write_storage_test.py
│   └── check_storage.py
│
├── Workload/
│   └── workload_plan.csv
│
└── Results/
    ├── Read_Benchmark_Results/
    ├── Write_Benchmark_Results/
    ├── Storage_Results/
    ├── Adaptive_Results/
    └── Explain_Plan_Evidence/
        └── Explain_Plan_Evidence.xlsx
```

## 9. File Description

| Folder | Description |
|---|---|
| Scripts | Python scripts used for benchmarking and storage checks |
| Workload | Workload operation plan |
| Read_Benchmark_Results | Three baseline and three static indexing read benchmark runs |
| Write_Benchmark_Results | Insert and update benchmark results from six runs |
| Storage_Results | Separate storage evidence, where available |
| Explain_Plan_Evidence | Excel evidence comparing query execution plans |
| Adaptive_Results | Adaptive Top-2 index benchmark results and details |

## 10. Notes

- Three repeated runs were conducted for each baseline and static indexing configuration.
- The original workload plan was reused across the read benchmark configurations.
- The write experiments used temporary test collections to avoid modifying the original collections.
- The storage comparison focuses on secondary-index storage. The default `_id` indexes are excluded from the reported 335,872-byte secondary-index total.
- Adaptive index recommendation experiments use two workload-specific recommended indexes per workload. Results are stored in 'Results/Adaptive_Results/' and summarized in Section 7.5.
