"""SkewGuard CLI — find data skew before it finds you."""
import sys
import json

import click
import duckdb

import skewguard as sg


@click.group()
def cli():
    """SkewGuard: detect data skew before OOM kills your pipeline."""


@cli.command()
@click.argument("sql")
def parse(sql):
    """Extract join/group-by keys from a SQL query string."""
    keys = sg.extract_keys(sql)
    click.echo(json.dumps(keys, indent=2))


@cli.command()
@click.argument("source")
@click.option("--table", "-t", default=None, help="Override table name")
@click.option("--columns", "-c", default=None, help="Comma-separated columns to check")
@click.option("--threshold", default=10.0, help="Skew ratio threshold (default 10x)")
@click.option("--format", "fmt", type=click.Choice(["table", "json", "sarif"]), default="table")
def scan(source, table, columns, threshold, fmt):
    """Scan a CSV or Parquet file for data skew."""
    con = duckdb.connect()
    tbl = table or source.rsplit("/", 1)[-1].split(".")[0]
    if source.endswith(".csv"):
        con.execute(f"CREATE TABLE \"{tbl}\" AS SELECT * FROM read_csv_auto('{source}')")
    elif source.endswith(".parquet"):
        con.execute(f"CREATE TABLE \"{tbl}\" AS SELECT * FROM read_parquet('{source}')")
    else:
        click.echo(f"Unsupported file type: {source}", err=True)
        sys.exit(1)
    cols = columns.split(",") if columns else None
    results = sg.scan_table(con, tbl, cols, threshold)
    if fmt == "json":
        click.echo(json.dumps([r.__dict__ for r in results], indent=2))
    elif fmt == "sarif":
        click.echo(json.dumps(sg.to_sarif(results), indent=2))
    else:
        icons = {"CRITICAL": "\U0001f534", "HIGH": "\U0001f7e0", "MEDIUM": "\U0001f7e1", "LOW": "\U0001f7e2"}
        for r in results:
            ic = icons.get(r.severity, "\u26aa")
            click.echo(f"{ic} {r.table}.{r.column}: skew={r.skew_ratio}x "
                       f"top='{r.top_value}'({r.top_count}/{r.total_rows}) [{r.severity}]")
    has_bad = any(r.severity in ("CRITICAL", "HIGH") for r in results)
    sys.exit(1 if has_bad else 0)


if __name__ == "__main__":
    cli()
