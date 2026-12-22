#!/usr/bin/env python3
"""Measure real CLI/HTTP collector workflows with original synthetic data only."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib import request
import uuid

ROOT = Path(__file__).resolve().parents[1]


def benchmark(count=2000):
    if not 1 <= count <= 2000: raise ValueError("count must be 1–2000")
    identity = lambda: str(uuid.uuid4())
    at, origin = "2026-01-01T00:00:00Z", identity()
    def envelope(data, resource=False):
        identifier = identity()
        return {"id": identifier, "revision": 1, "created_at": at, "updated_at": at,
                "origin": {"kind": "manual", "collection_id": origin, "record_id" if resource else "vehicle_id": identifier}, "data": data}
    garages = [envelope({"name": f"Synthetic garage {index}", "capacity": 100, "location": "Original fixture", "notes": "", "archived": False}, True) for index in range((count + 99)//100)]
    catalog = [envelope({"name": f"Synthetic model {index}", "manufacturer": "Original synthetic maker", "notes": "", "archived": False,
                         "tags": [], "variants": [{"id": identity(), "name": "Touring", "description": "Original fixture", "archived": False}]}, True) for index in range(10)]
    vehicles = []
    for index in range(count):
        model = catalog[index % 10]
        vehicles.append(envelope({"name": f"Collector benchmark {index:04d}", "model": model["data"]["name"], "state": "owned", "plate": f"EXAMPLE{index}",
            "favorite": index % 10 == 0, "archived": False, "tags": ["synthetic", "benchmark"], "notes": "Original standalone fixture; no game IDs or data.",
            "customization": {"paint": "green"}, "loadouts": [], "active_loadout_id": None, "external_refs": [], "catalog_id": model["id"],
            "variant_id": model["data"]["variants"][0]["id"], "garage_id": garages[index//100]["id"], "garage_slot": index%100+1}))
    document = {"format": "leonida-garage", "version": 2, "collection_id": origin, "exported_at": at, "vehicles": vehicles, "garages": garages, "catalog": catalog}
    metrics = {"vehicles": count, "synthetic_only": True, "native_validation": False, "python": sys.version.split()[0]}
    with tempfile.TemporaryDirectory(prefix="garage-benchmark-") as directory:
        directory = Path(directory); data = directory / "data"; source = directory / "source.json"; plan = directory / "review.json"
        source.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")))
        def cli(*arguments):
            started = time.perf_counter()
            result = subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(data), *map(str, arguments)], cwd=ROOT, text=True, capture_output=True, timeout=60)
            if result.returncode: raise RuntimeError(result.stderr)
            return time.perf_counter() - started, json.loads(result.stdout)
        metrics["preview_seconds"], _ = cli("import-preview", "--input", source, "--output", plan)
        metrics["apply_seconds"], imported = cli("import-apply", "--input", source, "--plan", plan)
        assert imported["added"] == count
        metrics["integrity_seconds"], status = cli("status"); assert status["integrity"] == ["ok"]
        process = subprocess.Popen([sys.executable, "-m", "leonida_garage", "--data-dir", str(data), "serve", "--port", "0"], cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            lines = "".join(process.stdout.readline() for _ in range(4))
            match = re.search(r"Open: (http://127\.0\.0\.1:\d+)/#token=(\S+)", lines)
            if not match: raise RuntimeError("Server failed to start")
            base, token = match.groups()
            for label, path in (("query", "/api/query?q=collector&page_size=40"), ("dashboard", "/api/dashboard")):
                started = time.perf_counter()
                with request.urlopen(request.Request(base + path, headers={"Authorization": "Bearer " + token}), timeout=30) as response: raw = response.read()
                metrics[label + "_seconds"] = time.perf_counter() - started
                metrics[label + "_bytes"] = len(raw)
                result = json.loads(raw)
                if label == "query": assert result["total"] == count and len(result["vehicles"]) == min(40,count)
                else: assert result["total"] == count and sum(g["reserved"] for g in result["garages"]) == count
        finally:
            process.terminate(); process.communicate(timeout=10)
        metrics["source_bytes"], metrics["review_bytes"] = source.stat().st_size, plan.stat().st_size
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=2000)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.count), indent=2))
