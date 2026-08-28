"""
Test the 3 user queries from live chat.
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault("APP_MODE", "local")

from ai.agent import process_query

queries = [
    "list the recent announcements",
    "which faculty handles machine learning",
    "show me grades for machine learning"
]

print("=" * 80)
print("TESTING USER QUERIES")
print("=" * 80)

for q in queries:
    print(f"\nQUERY: {q!r}")
    t0 = time.perf_counter()
    resp = process_query(q)
    elapsed = int((time.perf_counter() - t0) * 1000)
    print(f"Time: {elapsed}ms | Tool: {resp.get('tool_used')} | Source: {resp.get('source_info')}")
    print(f"Answer:\n{resp.get('answer')}\n")
    print("-" * 60)
