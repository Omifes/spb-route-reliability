# -*- coding: utf-8 -*-
"""Диаграммы (через mermaid.ink) и графики для отчётов."""

import base64
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(r"C:\Users\russo\spb-route-reliability\docs\report-assets")
OUT.mkdir(parents=True, exist_ok=True)

DIAGRAMS = {
    "c4-context": """
flowchart LR
    user["<b>Пользователь</b><br/>[Person]<br/>Пассажир"]
    system["<b>SPB Transit</b><br/>[Software System]<br/>Оценка надёжности поездок"]
    openov["<b>OpenOV</b><br/>[External System]<br/>GTFS / GTFS Realtime"]
    user -- "HTTPS / REST, JSON" --> system
    system -- "расписания, задержки, отмены" --> openov
""",
    "c4-container": """
flowchart TB
    browser["<b>Веб-клиент</b><br/>[Container: HTML, CSS, JavaScript]<br/>SPA без сборки"]
    subgraph backend["Backend — Spring Boot"]
        api["<b>REST API</b><br/>[Component]<br/>TripController, TransportUpdateController"]
        agg["<b>Агрегатор</b><br/>[Component]<br/>ApiScheduler, OpenOvApiClient, GtfsDataService"]
    end
    db[("<b>PostgreSQL 16</b><br/>[Container: Database]<br/>Flyway, JPA")]
    openov["<b>OpenOV</b><br/>[External System]<br/>GTFS / GTFS-RT"]
    mock["<b>mock-transport</b><br/>[External System]"]
    browser -- "HTTP, Basic Auth, JSON" --> api
    api -- "JDBC / Hibernate" --> db
    agg -- "JDBC" --> db
    agg -- "опрос раз в 120 с" --> openov
    agg -- "опрос раз в 10 с" --> mock
""",
    "er-diagram-users-trips": """
erDiagram
    users ||--o{ saved_trips : "сохраняет"
    routes ||--o{ saved_trips : "маршрут"
    stops ||--o{ saved_trips : "остановки"
    routes ||--o{ route_stops : ""
    stops ||--o{ route_stops : "входит"
    users {
        bigint id PK
        varchar email
        varchar display_name
    }
    routes {
        bigint id PK
        varchar external_id
        varchar name
        varchar type
    }
    stops {
        bigint id PK
        varchar external_id
        varchar name
    }
    route_stops {
        bigint route_id PK
        smallint direction_id PK
        integer sequence_number PK
        bigint stop_id
    }
    saved_trips {
        bigint id PK
        bigint user_id
        bigint route_id
        bigint from_stop_id
        bigint to_stop_id
        time arrival_time
    }
""",
    "er-diagram-stats-updates": """
erDiagram
    routes ||--o{ historical_statistics : "имеет"
    stops ||--o{ historical_statistics : "имеет"
    routes {
        bigint id PK
        varchar external_id
        varchar name
    }
    stops {
        bigint id PK
        varchar external_id
        varchar name
    }
    historical_statistics {
        bigint id PK
        bigint route_id
        bigint stop_id
        date stat_date
        integer trips_count
        integer delayed_trips
        integer cancelled_trips
    }
    transport_updates {
        bigint id PK
        varchar source
        varchar route_external_id
        varchar stop_external_id
        timestamptz observed_at
        varchar status
    }
""",
    "scaling": """
flowchart LR
    users(["Пользователи"])
    cdn["CDN / статика"]
    lb["Балансировщик нагрузки"]
    api1["Backend 1"]
    api2["Backend 2"]
    apiN["Backend N"]
    pg[("PostgreSQL primary")]
    rep[("PostgreSQL replica")]
    users --> cdn
    users --> lb
    lb --> api1
    lb --> api2
    lb --> apiN
    api1 --> pg
    api2 --> pg
    apiN --> pg
    pg -. "репликация" .-> rep
    api1 -. "чтение" .-> rep
""",
}


def render_mermaid(name, source):
    encoded = base64.urlsafe_b64encode(source.strip().encode("utf-8")).decode("ascii")
    url = "https://mermaid.ink/img/" + encoded + "?type=png&bgColor=FFFFFF"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(request, timeout=60).read()
    path = OUT / f"{name}.png"
    path.write_bytes(data)
    print("diagram", path.name, len(data))


BEFORE = {
    400: (220.5, 26.5, 34.0, 2.70),
    600: (319.5, 29.5, 40.0, 4.64),
    700: (385.4, 30.0, 44.0, 5.08),
    800: (425.5, 35.5, 61.5, 6.22),
    1000: (539.8, 81.0, 129.0, 10.06),
    1200: (591.3, 301.5, 391.0, 9.96),
    1600: (626.8, 706.0, 786.0, 9.78),
}
AFTER = {
    800: (428.2, 7.0, 13.5, 0.74),
    1200: (649.1, 8.0, 13.5, 1.07),
    1600: (864.5, 42.5, 81.0, 1.81),
    2000: (1005.6, 200.0, 263.5, 2.41),
    2400: (1126.6, 417.8, 476.5, 2.40),
}


def line_chart(filename, x_before, y_before, x_after, y_after, ylabel, title, annotate=False):
    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=160)
    ax.plot(x_before, y_before, marker="o", linewidth=2, color="#4c72b0", label="без индекса")
    ax.plot(x_after, y_after, marker="s", linewidth=2, color="#dd8452", label="с индексом")
    if annotate:
        for x, y in zip(x_before, y_before):
            ax.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(0, 7),
                        ha="center", fontsize=7, color="#4c72b0")
        for x, y in zip(x_after, y_after):
            ax.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(0, -13),
                        ha="center", fontsize=7, color="#dd8452")
    ax.set_xlabel("Виртуальные пользователи (VU)")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=11)
    ax.set_ylim(bottom=0, top=max(max(y_before), max(y_after)) * 1.18)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    path = OUT / filename
    fig.savefig(path)
    plt.close(fig)
    print("chart", path.name)


def coverage_chart():
    values = [
        ("ReliabilityCalculator", 100.0),
        ("TransportUpdateController", 100.0),
        ("ReliabilityService", 96.6),
        ("TripService", 94.0),
        ("GtfsDataService", 93.3),
        ("RequestLoggingFilter", 88.9),
        ("TripStatusService", 83.1),
        ("ApiExceptionHandler", 79.3),
        ("ApiScheduler", 23.9),
        ("OpenOvApiClient", 5.7),
        ("TransportUpdateMapper", 2.0),
        ("DemoUserInitializer", 0.0),
    ]
    values.sort(key=lambda item: item[1])
    names = [item[0] for item in values]
    scores = [item[1] for item in values]
    colors = ["#c44e52" if score < 50 else "#4c72b0" for score in scores]
    fig, ax = plt.subplots(figsize=(8.6, 5.2), dpi=160)
    bars = ax.barh(names, scores, color=colors)
    for bar, score in zip(bars, scores):
        ax.text(score + 1, bar.get_y() + bar.get_height() / 2, f"{score:.1f}%",
                va="center", fontsize=8)
    ax.set_xlim(0, 112)
    ax.set_xlabel("Покрытие строк, %")
    ax.set_title("Покрытие строк по классам (JaCoCo)", fontsize=11)
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    path = OUT / "coverage-by-class.png"
    fig.savefig(path)
    plt.close(fig)
    print("chart", path.name)


if __name__ == "__main__":
    for name, source in DIAGRAMS.items():
        render_mermaid(name, source)

    before_x = sorted(BEFORE)
    after_x = sorted(AFTER)

    line_chart("load-p95.png",
               before_x, [BEFORE[x][1] for x in before_x],
               after_x, [AFTER[x][1] for x in after_x],
               "p95, мс", "p95 времени отклика под нагрузкой", annotate=True)

    line_chart("load-pg-cpu.png",
               before_x, [BEFORE[x][3] for x in before_x],
               after_x, [AFTER[x][3] for x in after_x],
               "ядер CPU PostgreSQL", "Загрузка PostgreSQL под нагрузкой", annotate=True)

    line_chart("load-rps.png",
               before_x, [BEFORE[x][0] for x in before_x],
               after_x, [AFTER[x][0] for x in after_x],
               "средний RPS", "Пропускная способность под нагрузкой", annotate=False)

    coverage_chart()
