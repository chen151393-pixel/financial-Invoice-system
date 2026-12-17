"""从服务端请求日志汇总接口耗时。用法 python -m scripts.api_performance < api.log。"""

import argparse
import math
import re
import sys
from collections import defaultdict
from statistics import median

REQUEST = re.compile(
    r"request_(?:completed|failed) method=(?P<method>[A-Z]+) "
    r"route=(?P<route>/api/[A-Za-z0-9_/{}/.:-]+) status=(?P<status>[0-9]{3}) "
    r"(?:type=[A-Za-z0-9_]+ )?duration_ms=(?P<elapsed>[0-9.]+)"
    r"(?: db_count=(?P<queries>[0-9]+) db_ms=(?P<db>[0-9.]+) db_max_ms=(?P<db_max>[0-9.]+))?"
)


def summarize(lines):
    samples = defaultdict(list)
    for line in lines:
        if match := REQUEST.search(line):
            samples[match["method"], match["route"]].append(match.groupdict())
    rows = []
    for (method, route), records in samples.items():
        elapsed = sorted(float(row["elapsed"]) for row in records)
        db = [row for row in records if row["queries"] is not None]
        rows.append(
            (
                method,
                route,
                len(records),
                sum(int(row["status"]) >= 500 for row in records),
                median(elapsed),
                elapsed[math.ceil(len(elapsed) * 0.95) - 1],
                median([int(row["queries"]) for row in db]) if db else None,
                median([float(row["db"]) for row in db]) if db else None,
                max(float(row["db_max"]) for row in db) if db else None,
            )
        )
    return sorted(rows, key=lambda row: (-row[5], row[0], row[1]))


def print_summary(rows):
    print(
        "方法\t路由模板\t次数\t5xx\tP50(ms)\tP95(ms)\tSQL次数中位\tSQL耗时中位(ms)\t最长SQL(ms)"
    )
    for method, route, count, errors, p50, p95, queries, db, db_max in rows:
        details = "\t".join(
            f"{value:.1f}" if value is not None else "—"
            for value in (queries, db, db_max)
        )
        print(f"{method}\t{route}\t{count}\t{errors}\t{p50:.1f}\t{p95:.1f}\t{details}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=20, help="显示 P95 最高的接口数")
    parser.add_argument("--min-samples", type=int, default=1, help="进入排名所需请求数")
    args = parser.parse_args()
    if args.top < 1 or args.min_samples < 1:
        parser.error("--top 和 --min-samples 必须为正整数")
    print_summary(
        [row for row in summarize(sys.stdin) if row[2] >= args.min_samples][: args.top]
    )


if __name__ == "__main__":
    main()
