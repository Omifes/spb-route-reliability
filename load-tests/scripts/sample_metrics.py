#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сэмплер серверных метрик во время нагрузочного прогона.

Собирает /actuator/metrics (CPU, heap, HikariCP, Tomcat, HTTP in-flight),
а также docker stats и pg_stat_activity по PostgreSQL.
"""

import argparse
import base64
import csv
import json
import subprocess
import time
import urllib.request
from datetime import datetime, timezone

try:
    import psutil
except ImportError:
    psutil = None

METRICS = [
    ("process_cpu", "process.cpu.usage", "", "VALUE"),
    ("system_cpu", "system.cpu.usage", "", "VALUE"),
    ("heap_mb", "jvm.memory.used", "?tag=area:heap", "VALUE"),
    ("jvm_threads", "jvm.threads.live", "", "VALUE"),
    ("hikari_active", "hikaricp.connections.active", "", "VALUE"),
    ("hikari_pending", "hikaricp.connections.pending", "", "VALUE"),
    ("hikari_idle", "hikaricp.connections.idle", "", "VALUE"),
    ("hikari_timeout", "hikaricp.connections.timeout", "", "COUNT"),
    ("hikari_acquire", "hikaricp.connections.acquire", "", "COUNT"),
    ("hikari_acquire_time", "hikaricp.connections.acquire", "", "TOTAL_TIME"),
    ("tomcat_busy", "tomcat.threads.busy", "", "VALUE"),
    ("tomcat_current", "tomcat.threads.current", "", "VALUE"),
    ("http_active", "http.server.requests.active", "", "ACTIVE_TASKS"),
]


def fetch_metric(base_url, auth, name, query, statistic):
    request = urllib.request.Request(
        f"{base_url}/actuator/metrics/{name}{query}",
        headers={"Authorization": auth},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        data = json.load(response)
    for measurement in data.get("measurements", []):
        if measurement.get("statistic") == statistic:
            return measurement.get("value")
    return None


def parse_bytes(value):
    value = value.strip()
    units = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3}
    for unit, factor in units.items():
        if value.endswith(unit):
            number = value[: -len(unit)].strip()
            try:
                return round(float(number) * factor / (1024 ** 2), 1)
            except ValueError:
                return None
    return None


def docker_env(container, db, db_user):
    cpu = None
    mem = None
    k6_cpu = None
    try:
        stats = subprocess.run(
            ["docker", "stats", "--no-stream", "--format",
             "{{.Name}};{{.CPUPerc}};{{.MemUsage}}"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        for line in stats.splitlines():
            if line.count(";") < 2:
                continue
            name, cpu_part, mem_part = line.split(";", 2)
            if name == container:
                cpu = round(float(cpu_part.replace("%", "").strip()), 1)
                mem = parse_bytes(mem_part.split("/")[0].strip())
            elif name == "k6-stress":
                k6_cpu = round(float(cpu_part.replace("%", "").strip()), 1)
    except Exception:
        cpu, mem, k6_cpu = None, None, None

    conns, active = None, None
    try:
        result = subprocess.run(
            ["docker", "exec", container, "psql", "-U", db_user, "-d", db,
             "-tAc", "SELECT count(*), count(*) FILTER (WHERE state = 'active') "
                     "FROM pg_stat_activity WHERE datname = current_database()"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        if "|" in result:
            parts = result.split("|")
            conns = int(parts[0])
            active = int(parts[1])
    except Exception:
        conns, active = None, None

    return cpu, mem, conns, active, k6_cpu


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--user", default="load1@spb.local")
    parser.add_argument("--password", default="secret")
    parser.add_argument("--out", required=True)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--docker-every", type=int, default=3)
    parser.add_argument("--container", default="spb-transit-postgres")
    parser.add_argument("--db", default="spb_transit_load")
    parser.add_argument("--db-user", default="spb_app")
    parser.add_argument("--k6-process", default="")
    args = parser.parse_args()

    token = base64.b64encode(f"{args.user}:{args.password}".encode()).decode()
    auth = f"Basic {token}"

    columns = [
        "ts", "elapsed", "process_cpu", "system_cpu", "heap_mb", "jvm_threads",
        "hikari_active", "hikari_pending", "hikari_idle", "hikari_timeout",
        "hikari_acquire", "hikari_acquire_time", "tomcat_busy", "tomcat_current",
        "http_active", "pg_cpu", "pg_mem_mb", "pg_conns", "pg_conns_active",
        "k6_cpu",
    ]

    start = time.time()
    iteration = 0
    prev_k6_cpu = None
    prev_k6_time = None

    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        handle.flush()

        while True:
            if args.duration and (time.time() - start) >= args.duration:
                break

            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            row = {"ts": now, "elapsed": round(time.time() - start, 2)}

            for key, name, query, statistic in METRICS:
                try:
                    row[key] = fetch_metric(args.url, auth, name, query, statistic)
                except Exception:
                    row[key] = None

            if row.get("heap_mb") is not None:
                row["heap_mb"] = round(float(row["heap_mb"]) / (1024 ** 2), 1)
            if row.get("hikari_acquire_time") is not None:
                row["hikari_acquire_time"] = round(float(row["hikari_acquire_time"]) * 1000, 3)

            if iteration % args.docker_every == 0:
                cpu, mem, conns, active, k6_cpu = docker_env(
                    args.container, args.db, args.db_user)
                row["pg_cpu"] = cpu
                row["pg_mem_mb"] = mem
                row["pg_conns"] = conns
                row["pg_conns_active"] = active
                row["k6_cpu"] = k6_cpu

                if args.k6_process:
                    cpu_total = None
                    if psutil is not None:
                        total = 0.0
                        found = False
                        target = args.k6_process.lower()
                        for proc in psutil.process_iter(["name"]):
                            name = (proc.info.get("name") or "").lower()
                            if name in (target, target + ".exe"):
                                try:
                                    times = proc.cpu_times()
                                    total += times.user + times.system
                                    found = True
                                except (psutil.NoSuchProcess, psutil.AccessDenied):
                                    pass
                        if found:
                            cpu_total = total

                    now_time = time.time()
                    if cpu_total is not None and prev_k6_cpu is not None:
                        elapsed = now_time - prev_k6_time
                        if elapsed > 0:
                            row["k6_cpu"] = round(
                                (cpu_total - prev_k6_cpu) / elapsed * 100, 1)
                    prev_k6_cpu = cpu_total
                    prev_k6_time = now_time

            writer.writerow(row)
            handle.flush()
            iteration += 1

            spent = time.time() - start
            next_at = iteration * args.interval
            if next_at > spent:
                time.sleep(next_at - spent)


if __name__ == "__main__":
    main()
