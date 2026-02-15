"""Tests for SkewGuard core engine."""
import os
import duckdb
import pytest
import skewguard as sg


@pytest.fixture
def con():
    c = duckdb.connect()
    c.execute("""
        CREATE TABLE orders AS
        SELECT * FROM (VALUES
            ('user_1',100),('user_1',101),('user_1',102),('user_1',103),('user_1',104),
            ('user_1',105),('user_1',106),('user_1',107),('user_1',108),('user_1',109),
            ('user_2',200),('user_3',300)
        ) AS t(user_id, amount)
    """)
    c.execute("""
        CREATE TABLE events AS
        SELECT 'type_' || (i % 5)::VARCHAR AS event_type, i AS value
        FROM generate_series(1, 100) t(i)
    """)
    return c


def test_extract_join_keys():
    sql = "SELECT * FROM orders o JOIN users u ON o.user_id = u.id"
    keys = sg.extract_keys(sql)
    cols = [k["column"] for k in keys]
    assert "user_id" in cols
    assert "id" in cols
    assert all(k["type"] == "join" for k in keys)


def test_extract_group_keys():
    sql = "SELECT user_id, COUNT(*) FROM orders GROUP BY user_id"
    keys = sg.extract_keys(sql)
    assert any(k["column"] == "user_id" and k["type"] == "group" for k in keys)


def test_skewed_column_detected(con):
    result = sg.analyze_column(con, "orders", "user_id", threshold=2.0)
    assert result.top_value == "user_1"
    assert result.top_count == 10
    assert result.skew_ratio == 2.5
    assert result.severity in ("MEDIUM", "HIGH", "CRITICAL")


def test_uniform_column_is_low(con):
    result = sg.analyze_column(con, "events", "event_type", threshold=10.0)
    assert result.severity == "LOW"
    assert result.skew_ratio <= 1.1


def test_scan_table_returns_results(con):
    results = sg.scan_table(con, "orders", ["user_id", "amount"], threshold=2.0)
    assert len(results) == 2
    skewed = [r for r in results if r.column == "user_id"]
    assert skewed[0].severity != "LOW"


def test_empty_table():
    c = duckdb.connect()
    c.execute("CREATE TABLE empty_t (id INTEGER, name VARCHAR)")
    result = sg.analyze_column(c, "empty_t", "id")
    assert result.severity == "NONE"
    assert result.total_rows == 0


def test_sarif_pro_output(con):
    os.environ["SKEWGUARD_LICENSE"] = "test-key"
    try:
        results = sg.scan_table(con, "orders", ["user_id"], threshold=2.0)
        sarif = sg.to_sarif(results)
        assert sarif["version"] == "2.1.0"
        assert len(sarif["runs"][0]["results"]) >= 1
        assert sarif["runs"][0]["results"][0]["level"] in ("error", "warning", "note")
    finally:
        os.environ.pop("SKEWGUARD_LICENSE", None)


def test_sarif_free_blocked(con):
    os.environ.pop("SKEWGUARD_LICENSE", None)
    results = sg.scan_table(con, "orders", ["user_id"], threshold=2.0)
    sarif = sg.to_sarif(results)
    assert "error" in sarif


def test_critical_severity(con):
    c = duckdb.connect()
    rows = ",".join(["('hot', 1)"] * 200 + [f"('cold_{i}', 1)" for i in range(4)])
    c.execute(f"CREATE TABLE big_skew AS SELECT * FROM (VALUES {rows}) AS t(key, val)")
    result = sg.analyze_column(c, "big_skew", "key", threshold=2.0)
    assert result.severity == "CRITICAL"
    assert result.top_value == "hot"
