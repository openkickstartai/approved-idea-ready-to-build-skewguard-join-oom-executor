# SkewGuard

> Detect data skew bombs in your JOIN/GROUP BY keys **before** OOM kills your Spark/BigQuery executor.

SkewGuard statically analyzes SQL to find join & aggregation keys, then profiles your actual data to quantify skew — all in milliseconds via DuckDB.

## 🚀 Quick Start

```bash
pip install -r requirements.txt

# 1. Extract join/group keys from SQL
python cli.py parse "SELECT * FROM orders o JOIN users u ON o.user_id = u.id"

# 2. Scan a CSV for skew
python cli.py scan data/orders.csv --columns user_id --threshold 5

# 3. CI mode — exit code 1 on HIGH/CRITICAL skew
python cli.py scan data/orders.csv --format sarif > skew.sarif
```

## 📊 How It Works

1. **Parse** — SQLGlot extracts every JOIN ON and GROUP BY column from your query
2. **Profile** — DuckDB computes `top_count / avg_count` = **skew ratio** per key
3. **Score** — LOW (<10x) → MEDIUM (10x) → HIGH (20x) → CRITICAL (50x)
4. **Act** — SARIF report integrates with GitHub Code Scanning

## 💰 Pricing

| Feature | Free | Pro $29/mo | Enterprise $149/mo |
|---|---|---|---|
| SQL key extraction | ✅ | ✅ | ✅ |
| CSV / Parquet scan | 3 tables | Unlimited | Unlimited |
| Skew detection & severity | ✅ | ✅ | ✅ |
| Mitigation suggestions | ❌ | ✅ | ✅ |
| SARIF output (CI gate) | ❌ | ✅ | ✅ |
| GitHub Action | ❌ | ✅ | ✅ |
| Custom threshold config | ❌ | ✅ | ✅ |
| Slack / PagerDuty alerts | ❌ | ❌ | ✅ |
| SSO & audit log | ❌ | ❌ | ✅ |
| Priority support | ❌ | ❌ | ✅ |

Activate Pro: `export SKEWGUARD_LICENSE=sk_xxxxx`

## 🤔 Why Pay?

- A single Spark OOM restart costs **$5-50 in cloud compute** + 30 min engineer time
- One CRITICAL skew on a daily pipeline = **$150-1500/month wasted**
- SkewGuard Pro at $29/mo pays for itself after catching **one** skew issue
- CI integration prevents skew regressions from ever reaching production

## 🔧 CI Integration

```yaml
# .github/workflows/skew.yml
- run: pip install duckdb sqlglot click
- run: python cli.py scan data/fact_table.parquet --format sarif > skew.sarif
- uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: skew.sarif
```

## License

BSL 1.1 — Free for teams ≤5. Commercial license required for larger teams.
