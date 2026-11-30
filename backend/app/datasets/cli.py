import argparse
import json
import time
from dataclasses import replace
from datetime import date

from app.datasets.config import PROFILES
from app.datasets.storage import peak_memory_bytes, publish


def main():
    parser = argparse.ArgumentParser(description="Generate a synthetic baseline snapshot")
    parser.add_argument("--profile", choices=PROFILES, default="test")
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--orders", type=int)
    parser.add_argument("--customers", type=int)
    parser.add_argument("--products", type=int)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2023, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 1, 1))
    args = parser.parse_args()
    config = replace(PROFILES[args.profile], seed=args.seed, start=args.start, end=args.end)
    overrides = {
        k: getattr(args, k)
        for k in ("orders", "customers", "products")
        if getattr(args, k) is not None
    }
    config = replace(config, **overrides)
    started = time.perf_counter()
    path, manifest = publish(config)
    print(
        json.dumps(
            {
                "snapshot": path.name,
                "status": manifest["validation"]["status"],
                "seconds": manifest["generation_seconds"],
                "total_seconds": round(time.perf_counter() - started, 3),
                "process_peak_working_set_bytes": peak_memory_bytes(),
                "tables": {key: value["rows"] for key, value in manifest["tables"].items()},
            }
        )
    )


if __name__ == "__main__":
    main()
