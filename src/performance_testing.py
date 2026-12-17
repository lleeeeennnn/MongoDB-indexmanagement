
# MongoDB query performance testing

import time


def measure_query(collection, query, repetitions=5):
    execution_times = []

    for _ in range(repetitions):
        start = time.perf_counter()

        collection.find(query).to_list()

        end = time.perf_counter()
        execution_times.append((end - start) * 1000)

    average_time = sum(execution_times) / len(execution_times)

    return {
        "average_execution_time_ms": average_time,
        "all_runs_ms": execution_times
    }
