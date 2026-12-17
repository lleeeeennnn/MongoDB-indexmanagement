
# Workload-aware index recommendation for MongoDB

def recommend_indexes(query_counts):
    """
    Recommend indexes based on frequently queried fields.
    """
    recommendations = []

    for field, count in query_counts.items():
        if count >= 10:
            recommendations.append({
                "field": field,
                "reason": f"Frequently queried ({count} times)"
            })

    return recommendations


if __name__ == "__main__":
    workload = {
        "category": 50,
        "quantity": 35,
        "price": 8,
        "supplierID": 20
    }

    print("Recommended indexes:")
    for item in recommend_indexes(workload):
        print(item)
