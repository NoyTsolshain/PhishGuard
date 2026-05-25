#!/usr/bin/env python3
"""
Metrics history tracker - logs experiments to SQLite database for time-series analysis.
Automatically imports metrics from JSON metadata files.
"""

import sqlite3, json, argparse, sys
from pathlib import Path
from datetime import datetime
from tabulate import tabulate

DB_PATH = Path(__file__).parent.parent / "metrics_history.db"

def init_db():
    """Initialize SQLite database for metrics tracking"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS experiments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            experiment_name TEXT,
            dataset TEXT,
            model_dir TEXT,
            phish_thr REAL,
            login_min_p REAL,
            precision REAL,
            recall REAL,
            f1 REAL,
            accuracy REAL,
            tp INTEGER,
            fp INTEGER,
            tn INTEGER,
            fn INTEGER,
            total_cost REAL,
            fp_cost REAL,
            fn_cost REAL,
            ece REAL,
            throughput REAL,
            p95_latency REAL,
            predictions_file TEXT,
            notes TEXT
        )
    """)

    conn.commit()
    conn.close()

def import_from_json(json_path: Path, notes: str = None):
    """Import experiment from JSON metadata file"""
    with json_path.open(encoding="utf8") as f:
        data = json.load(f)

    exp = data.get("experiment", {})
    config = data.get("configuration", {})
    metrics = data.get("metrics", {})
    cm = metrics.get("confusion_matrix", {})
    cost = data.get("cost_metrics", {})
    cal = data.get("calibration", {})
    perf = data.get("performance", {})

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        INSERT INTO experiments (
            timestamp, experiment_name, dataset, model_dir, phish_thr, login_min_p,
            precision, recall, f1, accuracy, tp, fp, tn, fn,
            total_cost, fp_cost, fn_cost, ece, throughput, p95_latency,
            predictions_file, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        exp.get("timestamp", datetime.now().isoformat()),
        exp.get("name", "unnamed"),
        exp.get("dataset", "N/A"),
        config.get("model_dir", "N/A"),
        config.get("PHISH_THR", 0.0),
        config.get("LOGIN_MIN_P", 0.0),
        metrics.get("precision", 0.0),
        metrics.get("recall", 0.0),
        metrics.get("f1", 0.0),
        metrics.get("accuracy", 0.0),
        cm.get("TP", 0),
        cm.get("FP", 0),
        cm.get("TN", 0),
        cm.get("FN", 0),
        cost.get("total_cost", 0.0),
        cost.get("FP_cost", 0.0),
        cost.get("FN_cost", 0.0),
        cal.get("ECE", 0.0),
        perf.get("throughput_emails_per_sec", 0.0),
        perf.get("latency_ms", {}).get("p95", 0.0),
        exp.get("predictions_file", str(json_path)),
        notes
    ))

    conn.commit()
    conn.close()
    print(f"✓ Imported: {exp.get('name', 'unnamed')} from {json_path.name}")

def list_experiments(limit: int = 20, sort_by: str = "timestamp"):
    """List experiments from database"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    valid_sorts = {"timestamp", "f1", "precision", "recall", "total_cost", "ece"}
    if sort_by not in valid_sorts:
        sort_by = "timestamp"

    order = "DESC" if sort_by in {"f1", "precision", "recall"} else "DESC"
    if sort_by == "total_cost" or sort_by == "ece":
        order = "ASC"  # Lower is better

    c.execute(f"""
        SELECT id, timestamp, experiment_name, f1, precision, recall,
               total_cost, ece, phish_thr, fp, fn
        FROM experiments
        ORDER BY {sort_by} {order}
        LIMIT ?
    """, (limit,))

    rows = c.fetchall()
    conn.close()

    if not rows:
        print("No experiments in database. Use --import to add experiments.")
        return

    headers = ["ID", "Timestamp", "Name", "F1", "Prec", "Rec", "Cost", "ECE", "Thr", "FP", "FN"]
    table_data = [
        [
            row[0],
            row[1][:16],  # Truncate timestamp
            row[2][:20],  # Truncate name
            f"{row[3]:.4f}",
            f"{row[4]:.4f}",
            f"{row[5]:.4f}",
            f"{row[6]:.1f}",
            f"{row[7]:.4f}",
            f"{row[8]:.2f}",
            row[9],
            row[10]
        ]
        for row in rows
    ]

    print(f"\n{len(rows)} experiments (showing {limit} most recent)\n")
    print(tabulate(table_data, headers=headers, tablefmt="grid"))

def show_trend(metric: str = "f1", limit: int = 10):
    """Show trend for a specific metric over time"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    valid_metrics = {"f1", "precision", "recall", "total_cost", "ece"}
    if metric not in valid_metrics:
        print(f"Invalid metric. Choose from: {valid_metrics}")
        return

    c.execute(f"""
        SELECT timestamp, experiment_name, {metric}
        FROM experiments
        ORDER BY timestamp DESC
        LIMIT ?
    """, (limit,))

    rows = c.fetchall()
    conn.close()

    if not rows:
        print("No experiments in database.")
        return

    # Reverse for chronological order
    rows = list(reversed(rows))

    print(f"\n{metric.upper()} Trend (last {len(rows)} experiments)\n")
    headers = ["Timestamp", "Experiment", metric.upper()]
    table_data = [[row[0][:16], row[1][:30], f"{row[2]:.4f}"] for row in rows]
    print(tabulate(table_data, headers=headers, tablefmt="simple"))

    # Simple ASCII trend visualization
    values = [row[2] for row in rows]
    if len(values) >= 2:
        change = values[-1] - values[0]
        pct_change = (change / values[0] * 100) if values[0] != 0 else 0
        print(f"\nTrend: {values[0]:.4f} → {values[-1]:.4f} ({change:+.4f}, {pct_change:+.1f}%)")

def delete_experiment(exp_id: int):
    """Delete experiment by ID"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM experiments WHERE id = ?", (exp_id,))
    conn.commit()
    if c.rowcount > 0:
        print(f"✓ Deleted experiment ID {exp_id}")
    else:
        print(f"✗ Experiment ID {exp_id} not found")
    conn.close()

# ═══════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════

p = argparse.ArgumentParser(description="Track and analyze experiment metrics over time")
p.add_argument("--import", dest="import_json", type=Path, nargs="+",
               help="Import experiments from JSON metadata files")
p.add_argument("--list", dest="list_exps", action="store_true",
               help="List experiments")
p.add_argument("--trend", type=str, choices=["f1", "precision", "recall", "cost", "ece"],
               help="Show trend for specific metric")
p.add_argument("--limit", type=int, default=20, help="Limit number of results")
p.add_argument("--sort", default="timestamp",
               choices=["timestamp", "f1", "precision", "recall", "total_cost", "ece"],
               help="Sort experiments by metric")
p.add_argument("--delete", type=int, help="Delete experiment by ID")
p.add_argument("--notes", type=str, help="Add notes when importing")
args = p.parse_args()

# Initialize database
init_db()

# Process commands
if args.import_json:
    for json_path in args.import_json:
        if json_path.exists():
            import_from_json(json_path, args.notes)
        else:
            print(f"✗ File not found: {json_path}", file=sys.stderr)

elif args.list_exps:
    list_experiments(limit=args.limit, sort_by=args.sort)

elif args.trend:
    show_trend(metric=args.trend, limit=args.limit)

elif args.delete:
    delete_experiment(args.delete)

else:
    p.print_help()
    print(f"\nDatabase location: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM experiments")
    count = c.fetchone()[0]
    conn.close()
    print(f"Total experiments tracked: {count}")