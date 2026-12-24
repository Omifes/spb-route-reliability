# -*- coding: utf-8 -*-
"""Сводит результаты стресс-прогонов: k6 summary + серверные метрики."""

import argparse
import csv
import io
import json
import os
import re
from datetime import datetime


def parse_ts(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_p99_from_log(path):
    result = {}
    if not os.path.exists(path):
        return result
    lines = io.open(path, encoding="utf-8", errors="replace").read().splitlines()
    in_thresholds = False
    current = None
    for line in lines:
        stripped = line.strip()
        if "THRESHOLDS" in line:
            in_thresholds = True
            continue
        if "TOTAL RESULTS" in line:
            break
        if not in_thresholds:
            continue
        if re.match(r"^(ep_[a-z_]+|http_req_duration)$", stripped):
            current = stripped
            continue
        match = re.search(r"p\(99\)=([0-9.]+)(ms|s)", stripped)
        if match and current:
            value = float(match.group(1))
            if match.group(2) == "s":
                value *= 1000
            result[current] = value
            current = None
    return result


def metric_value(metrics, name, field, default=0.0):
    return metrics.get(name, {}).get(field, default)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", default=r"C:\Users\russo\spb-route-reliability\load-tests\results")
    args = parser.parse_args()
    results = args.results_dir

    phases = {}
    with io.open(os.path.join(results, "stress-phases.csv"), encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) == 3:
                phases[int(parts[0])] = (parse_ts(parts[1]), parse_ts(parts[2]))

    print("VUS | RPS | req | err | p95 ms | p99 ms | CPU JVM% | CPU sys% | PG CPU% | k6 CPU% | pool pend | pool wait ms | Hikari timeouts | Tomcat busy | HTTP inflight")
    for vus in sorted(phases):
        start, end = phases[vus]
        summary_path = os.path.join(results, f"stress-{vus}.json")
        if not os.path.exists(summary_path):
            continue
        metrics = json.load(io.open(summary_path, encoding="utf-8"))["metrics"]
        p99s = parse_p99_from_log(os.path.join(results, f"stress-{vus}.log"))

        errors = sum(
            metric_value(metrics, f"ep_{ep}_errors", "count")
            for ep in ("status", "reliability", "list", "updates", "create", "delete")
        )

        rows = []
        sample_path = os.path.join(results, f"stress-sampler-{vus}.csv")
        if os.path.exists(sample_path):
            with io.open(sample_path, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    ts = parse_ts(row["ts"])
                    if start <= ts <= end:
                        rows.append(row)

        def to_float(row, key):
            try:
                return float(row.get(key))
            except (TypeError, ValueError):
                return None

        def col(key):
            return [v for v in (to_float(r, key) for r in rows) if v is not None]

        def avg(values):
            return sum(values) / len(values) if values else 0.0

        def maxv(values):
            return max(values) if values else 0.0

        def delta(key):
            values = col(key)
            if len(values) < 2:
                return 0.0
            return values[-1] - values[0]

        proc = [v * 100 for v in col("process_cpu")]
        system = [v * 100 for v in col("system_cpu")]
        pg = col("pg_cpu")
        k6 = col("k6_cpu")
        pending = col("hikari_pending")
        busy = col("tomcat_busy")
        inflight = col("http_active")
        # acquires within window: delta count and delta total time (ms)
        acquires = delta("hikari_acquire")
        acquire_time = delta("hikari_acquire_time")
        wait_ms = acquire_time / acquires if acquires > 0 else 0.0

        line = " | ".join([
            str(vus),
            f"{metric_value(metrics, 'http_reqs', 'rate'):.1f}",
            f"{int(metric_value(metrics, 'http_reqs', 'count'))}",
            f"{int(errors)}",
            f"{metric_value(metrics, 'http_req_duration', 'p(95)'):.1f}",
            f"{p99s.get('http_req_duration', 0):.1f}",
            f"{avg(proc):.0f}",
            f"{maxv(system):.0f}",
            f"{maxv(pg):.0f}",
            f"{maxv(k6):.0f}",
            f"{maxv(pending):.0f}",
            f"{wait_ms:.1f}",
            f"{int(delta('hikari_timeout'))}",
            f"{maxv(busy):.0f}",
            f"{maxv(inflight):.0f}",
        ])
        print(line)

        for ep in ("status", "reliability", "list", "updates", "create", "delete"):
            count = metric_value(metrics, f"ep_{ep}_requests", "count")
            if not count:
                continue
            print("    %-11s req=%-6d p95=%.1f p99=%.1f err=%d" % (
                ep,
                int(count),
                metric_value(metrics, f"ep_{ep}", "p(95)"),
                p99s.get(f"ep_{ep}", 0),
                int(metric_value(metrics, f"ep_{ep}_errors", "count")),
            ))


if __name__ == "__main__":
    main()
