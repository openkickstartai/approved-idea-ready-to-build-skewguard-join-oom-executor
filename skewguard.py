"""SkewGuard core — data skew detection engine."""
import os
from dataclasses import dataclass, asdict
from typing import List, Optional

import duckdb
import sqlglot
from sqlglot import exp

FREE_TABLE_LIMIT = 3


@dataclass
class SkewResult:
    table: str
    column: str
    total_rows: int
    distinct_count: int
    top_value: str
    top_count: int
    skew_ratio: float
    severity: str
    suggestion: str


def is_pro() -> bool:
    return bool(os.environ.get("SKEWGUARD_LICENSE"))


def extract_keys(sql: str) -> list:
    """Parse SQL and extract join/group-by key columns."""
    keys = []
    for stmt in sqlglot.parse(sql):
        for join in stmt.find_all(exp.Join):
            eq = join.find(exp.EQ)
            if eq:
                for col in eq.find_all(exp.Column):
                    keys.append({"table": col.table or "", "column": col.name, "type": "join"})
        group = stmt.find(exp.Group)
        if group:
            for col in group.find_all(exp.Column):
                keys.append({"table": col.table or "", "column": col.name, "type": "group"})
    return keys


def analyze_column(con, table: str, column: str, threshold: float = 10.0) -> SkewResult:
    """Compute skew metrics for a single column."""
    total = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    if total == 0:
        return SkewResult(table, column, 0, 0, "", 0, 0.0, "NONE", "Empty table")
    row = con.execute(
        f'SELECT "{column}", COUNT(*) c FROM "{table}" GROUP BY "{column}" ORDER BY c DESC LIMIT 1'
    ).fetchone()
    top_value, top_count = str(row[0]), row[1]
    distinct = con.execute(f'SELECT COUNT(DISTINCT "{column}") FROM "{table}"').fetchone()[0]
    avg_count = total / max(distinct, 1)
    skew_ratio = round(top_count / max(avg_count, 1), 2)
    if skew_ratio >= threshold * 5:
        sev, sug = "CRITICAL", f"Salt '{column}' or use broadcast join"
    elif skew_ratio >= threshold * 2:
        sev, sug = "HIGH", f"Consider salting '{column}'"
    elif skew_ratio >= threshold:
        sev, sug = "MEDIUM", f"Monitor '{column}' distribution"
    else:
        sev, sug = "LOW", "No action needed"
    if not is_pro() and sev != "LOW":
        sug = "Upgrade to Pro for mitigation advice"
    return SkewResult(table, column, total, distinct, top_value, top_count, skew_ratio, sev, sug)


def scan_table(con, table: str, columns: Optional[List[str]] = None,
               threshold: float = 10.0) -> List[SkewResult]:
    """Scan specified (or all) columns of a table for skew."""
    if columns is None:
        rows = con.execute(
            f"SELECT column_name FROM information_schema.columns WHERE table_name='{table}'"
        ).fetchall()
        columns = [r[0] for r in rows]
    return [analyze_column(con, table, c, threshold) for c in columns]


def to_sarif(results: List[SkewResult]) -> dict:
    """Convert results to SARIF 2.1.0 for GitHub Code Scanning."""
    if not is_pro():
        return {"error": "SARIF output requires Pro license. Set SKEWGUARD_LICENSE."}
    sev_map = {"CRITICAL": "error", "HIGH": "warning", "MEDIUM": "note"}
    items = []
    for r in results:
        if r.severity in sev_map:
            items.append({
                "ruleId": f"skew/{r.table}.{r.column}",
                "level": sev_map[r.severity],
                "message": {"text": f"Skew {r.skew_ratio}x on {r.table}.{r.column} "
                            f"(top='{r.top_value}', {r.top_count}/{r.total_rows}). {r.suggestion}"}
            })
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "SkewGuard", "version": "0.1.0"}}, "results": items}]
    }
