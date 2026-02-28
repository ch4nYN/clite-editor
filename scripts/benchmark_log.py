#!/usr/bin/env python3
import csv
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BENCH_SH = REPO_ROOT / "scripts" / "benchmark.sh"
BENCH_DIR = REPO_ROOT / "benchmark"
CSV_PATH = BENCH_DIR / "benchmark.csv"
LAST_TXT = BENCH_DIR / "last.txt"
PLOT_PATH = BENCH_DIR / "startup_trend.png"

# Parses sizes like "129M", "1.3G", "512K" into MB (float)
def size_to_mb(s: str) -> float | None:
    s = s.strip()
    if s in ("NA", "", "-"):
        return None
    m = re.match(r"^([0-9]*\.?[0-9]+)\s*([KMGTP]?)B?$", s, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).upper()
    mult = {
        "": 1 / (1024 * 1024),
        "K": 1 / 1024,
        "M": 1.0,
        "G": 1024.0,
        "T": 1024.0 * 1024.0,
        "P": 1024.0 * 1024.0 * 1024.0,
    }.get(unit, None)
    return None if mult is None else val * mult

def run_bench() -> str:
    if not BENCH_SH.exists():
        raise FileNotFoundError(f"Missing {BENCH_SH}")
    proc = subprocess.run(
        ["bash", str(BENCH_SH)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        # Still save output so you can inspect failures in bench/last.txt
        return out
    return out

def parse_metrics(text: str) -> dict:
    def grab(key: str) -> str | None:
        m = re.search(rf"^{re.escape(key)}\s*:\s*(.+)\s*$", text, re.MULTILINE)
        return m.group(1).strip() if m else None

    out_size = grab("out_size")
    ext_size = grab("extensions_size")
    startup_ms = grab("startup_ms")

    # Fallbacks if you didn't add out_size/extensions_size keys yet
    if out_size is None:
        m = re.search(r"^out/:\s*(.+)$", text, re.MULTILINE)
        out_size = m.group(1).strip() if m else None
    if ext_size is None:
        m = re.search(r"^extensions/:\s*(.+)$", text, re.MULTILINE)
        ext_size = m.group(1).strip() if m else None

    return {
        "out_size_raw": out_size,
        "extensions_size_raw": ext_size,
        "startup_ms": int(startup_ms) if startup_ms and startup_ms.isdigit() else None,
        "out_mb": size_to_mb(out_size) if out_size else None,
        "extensions_mb": size_to_mb(ext_size) if ext_size else None,
    }

def append_csv(row: dict):
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    is_new = not CSV_PATH.exists()

    with CSV_PATH.open("a", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "timestamp",
                "git_sha",
                "startup_ms",
                "out_mb",
                "extensions_mb",
                "out_size_raw",
                "extensions_size_raw",
            ],
        )
        if is_new:
            writer.writeheader()
        writer.writerow(row)

def git_sha() -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip()
    except Exception:
        return "unknown"

def plot_trend():
    # Optional: only plot if matplotlib is available
    try:
        import matplotlib.pyplot as plt
    except Exception:
        return

    if not CSV_PATH.exists():
        return

    rows = []
    with CSV_PATH.open("r", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r.get("startup_ms"):
                try:
                    rows.append((r["timestamp"], int(r["startup_ms"])))
                except Exception:
                    pass

    if len(rows) < 2:
        return

    # Plot last N points to keep it readable
    N = 30
    rows = rows[-N:]
    xs = list(range(len(rows)))
    ys = [y for _, y in rows]

    plt.figure()
    plt.plot(xs, ys, marker="o")
    plt.xlabel("run (last 30)")
    plt.ylabel("startup_ms")
    plt.title("Startup trend")
    plt.tight_layout()
    plt.savefig(PLOT_PATH)

def main():
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sha = git_sha()

    text = run_bench()
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    LAST_TXT.write_text(text)

    metrics = parse_metrics(text)

    row = {
        "timestamp": ts,
        "git_sha": sha,
        "startup_ms": metrics["startup_ms"],
        "out_mb": metrics["out_mb"],
        "extensions_mb": metrics["extensions_mb"],
        "out_size_raw": metrics["out_size_raw"],
        "extensions_size_raw": metrics["extensions_size_raw"],
    }

    append_csv(row)
    plot_trend()

    # Friendly summary
    print(f"logged: {CSV_PATH}")
    print(f"last output: {LAST_TXT}")
    if PLOT_PATH.exists():
        print(f"trend plot: {PLOT_PATH}")
    print(f"startup_ms: {row['startup_ms']}, out: {row['out_size_raw']}, extensions: {row['extensions_size_raw']}, sha: {sha}")

if __name__ == "__main__":
    main()
