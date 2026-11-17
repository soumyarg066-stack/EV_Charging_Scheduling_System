"""Runnable demonstration for synchronized concurrent request handling."""

import json

from engines.engine3_os import OSEngine


def run_demo():
    """Run concurrent sample tasks through the existing station mutex."""
    station_id = 1
    request_count = 4

    def handle_request(request_id):
        with OSEngine.synchronized_station(station_id):
            return {"request_id": request_id, "station_id": station_id}

    tasks = [
        lambda request_id=request_id: handle_request(request_id)
        for request_id in range(1, request_count + 1)
    ]
    task_results = OSEngine.run_concurrent_tasks(tasks, max_workers=request_count)
    failures = [result for success, result in task_results if not success]
    if failures:
        raise RuntimeError(f"Concurrent demo task failed: {failures[0]}")

    completed = sorted(
        (result for _, result in task_results),
        key=lambda result: result["request_id"],
    )
    return {
        "input": {
            "station_id": station_id,
            "concurrent_requests": request_count,
        },
        "output": {
            "completed_requests": len(completed),
            "results": completed,
        },
    }


def main():
    print(json.dumps(run_demo(), indent=2))


if __name__ == "__main__":
    main()
