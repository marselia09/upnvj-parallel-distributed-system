"""End-to-end benchmark for sequential and distributed engines."""

import argparse
import csv
import time
from pathlib import Path

from distributed.client import Client


def wait_for_job(client, job_id, timeout):
    start_wait = time.monotonic()

    while time.monotonic() - start_wait < timeout:
        result = client.request("GET_JOB", {"job_id": job_id})

        if result["status"] == "SUCCEEDED":
            return result

        if result["status"] == "FAILED":
            raise RuntimeError(
                f"Job {job_id} failed: {result.get('error')}"
            )

        time.sleep(0.1)

    raise TimeoutError(f"Job {job_id} timed out")


def run_one(client, mode, version, repeat_no, timeout):
    start = time.perf_counter()

    submitted = client.request(
        "SUBMIT_JOB",
        {"version": version, "mode": mode}
    )

    job_id = submitted["job_id"]

    result = wait_for_job(client, job_id, timeout)
    elapsed = time.perf_counter() - start

    if mode == "distributed":
        tasks = result.get("tasks", [])

        if not tasks or any(t["status"] != "SUCCEEDED" for t in tasks):
            raise RuntimeError("Distributed task tidak semuanya berhasil")

        worker_ids = {t["node_id"] for t in tasks}

        if len(worker_ids) != 3:
            raise RuntimeError(
                f"Diharapkan 3 worker, tetapi hanya {len(worker_ids)} "
                f"worker yang memproses: {worker_ids}"
            )

    print(
        f"{mode:12} | Pengujian {repeat_no} | "
        f"{elapsed:.6f} detik | SUCCEEDED"
    )

    return {
        "mode": mode,
        "workers": 1 if mode == "sequential" else 3,
        "repeat_no": repeat_no,
        "record_count": 2500,
        "elapsed_s": elapsed,
        "read_s": 0.0,
        "write_s": 0.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument(
        "--output",
        default="benchmark_results/raw_distributed_benchmark.csv"
    )
    args = parser.parse_args()

    if args.repeats < 1:
        raise ValueError("Repeats harus minimal 1")

    client = Client(timeout=60)

    status = client.request("GET_STATUS")
    online = [
        node for node in status["nodes"]
        if node["status"] == "ONLINE"
        and args.version in node["versions"]
    ]

    if len(online) < 3:
        raise RuntimeError(
            f"Dibutuhkan 3 worker ONLINE dengan dataset versi "
            f"{args.version}. Ditemukan: {len(online)}"
        )

    versions = status["versions"]
    version_info = next(
        (v for v in versions if v["version"] == args.version),
        None
    )

    if version_info is None:
        raise RuntimeError("Versi dataset tidak ditemukan")

    record_count = version_info["record_count"]

    print("=" * 60)
    print("BENCHMARK SEQUENTIAL VS DISTRIBUTED")
    print("=" * 60)
    print(f"Dataset versi : {args.version}")
    print(f"Jumlah record : {record_count}")
    print(f"Jumlah worker : 3")
    print(f"Pengulangan   : {args.repeats}")
    print()

    rows = []

    for repeat in range(1, args.repeats + 1):
        order = (
            ["sequential", "distributed"]
            if repeat % 2 == 1
            else ["distributed", "sequential"]
        )

        for mode in order:
            row = run_one(
                client, mode, args.version,
                repeat, args.timeout
            )
            row["record_count"] = record_count
            rows.append(row)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    fields = [
        "mode", "workers", "repeat_no",
        "record_count", "elapsed_s", "read_s", "write_s"
    ]

    write_header = not output.exists() or output.stat().st_size == 0

    with output.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)

        if write_header:
            writer.writeheader()

        writer.writerows(rows)

    print()
    print("=" * 60)
    print(f"Benchmark selesai: {len(rows)} pengujian")
    print(f"Hasil disimpan ke: {output}")
    print("=" * 60)


if __name__ == "__main__":
    main()
