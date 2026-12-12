"""Publish verified batches into the current Snowflake schema."""
import sqlite3
import sys
from pathlib import Path
from model import HEADER, demo, fit, read


def publish(cur, snapshots, weekly, source):
    if not snapshots:
        raise ValueError("No audience history")
    columns = ", ".join(HEADER)
    definitions = ", ".join(f"{name} FLOAT" for name in HEADER[1:])
    cur.execute("""CREATE TABLE IF NOT EXISTS STREAM_AUDIENCE (
        observed_at TIMESTAMP_TZ, station VARCHAR, listeners NUMBER)""")
    cur.execute(f"""CREATE TABLE IF NOT EXISTS STREAM_MIX (
        scenario VARCHAR, week DATE, {definitions})""")
    cur.execute("CREATE TEMPORARY TABLE SM_STAGE LIKE STREAM_AUDIENCE")
    cur.executemany("INSERT INTO SM_STAGE VALUES (TO_TIMESTAMP_TZ(%s),%s,%s)", snapshots)
    cur.execute("BEGIN")
    try:
        cur.execute("""MERGE INTO STREAM_AUDIENCE a USING SM_STAGE s
            ON a.observed_at=s.observed_at AND a.station=s.station
            WHEN NOT MATCHED THEN INSERT (observed_at,station,listeners)
            VALUES (s.observed_at,s.station,s.listeners)""")
        cur.execute("DELETE FROM STREAM_MIX WHERE scenario=%s", (source,))
        placeholders = ",".join(["%s"] * (len(HEADER)+1))
        cur.executemany(f"INSERT INTO STREAM_MIX (scenario,{columns}) VALUES ({placeholders})",
                        [(source, *r) for r in weekly])
        cur.execute("SELECT COUNT(*) FROM STREAM_MIX WHERE scenario=%s", (source,))
        if cur.fetchone()[0] != len(weekly):
            raise ValueError("Incomplete weekly load")
        cur.execute("COMMIT")
    except Exception:
        cur.execute("ROLLBACK")
        raise


if __name__ == "__main__":
    import snowflake.connector
    if len(sys.argv) > 2:
        raise SystemExit("Usage: python publish.py [weekly.csv]")
    path = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    _, batch = fit(read(path) if path else list(demo()))
    with sqlite3.connect("file:stream.sqlite?mode=ro", uri=True) as db:
        snapshots = [(d[:-1]+":00+00:00", k, v) for d,k,v in db.execute(
            "SELECT observed,station,listeners FROM audience")]
    with snowflake.connector.connect(connection_name="streammix") as conn:
        publish(conn.cursor(), snapshots,
                [(r[0], *map(float, r[1:])) for r in batch], "export" if path else "demo")
