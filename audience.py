"""Poll public channel counts. One immutable snapshot per source minute."""
import datetime as dt
import json
import logging
import re
import sqlite3
import time
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.request import urlopen

URL = "https://somafm.com/channels.json"


def parse(payload):
    channels = payload["channels"]
    if not isinstance(channels, list) or not channels:
        raise ValueError("Missing channel list")
    counts = {}
    for row in channels:
        key, value = row["id"], str(row["listeners"])
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or key in counts:
            raise ValueError("Invalid or duplicate station")
        if not re.fullmatch(r"[0-9]{1,9}", value):
            raise ValueError("Invalid listener count")
        counts[key] = int(value)
    return counts


def fetch():
    for attempt in range(4):
        try:
            with urlopen(URL, timeout=12) as response:
                stamp = parsedate_to_datetime(response.headers["Date"])
                age = (dt.datetime.now(dt.UTC) - stamp).total_seconds()
                if not -60 <= age <= 600:
                    raise ValueError("Stale or future HTTP Date")
                return stamp.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"), parse(
                    json.loads(response.read(2_000_000)))
        except OSError as error:
            if isinstance(error, HTTPError) and error.code not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise
            logging.warning("Network failure %s, retrying", type(error).__name__)
            time.sleep(2 ** attempt)


def save(db, stamp, counts):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS audience (
            observed TEXT, station TEXT, listeners INTEGER CHECK(listeners >= 0),
            PRIMARY KEY(observed, station))""")
        existing = dict(db.execute("SELECT station,listeners FROM audience WHERE observed=?", (stamp,)))
        if existing:
            if existing != counts:
                logging.warning("Already sampled this minute, retaining first snapshot")
            return
        db.executemany("INSERT INTO audience VALUES (?,?,?)",
                       [(stamp, key, value) for key, value in counts.items()])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    db = sqlite3.connect("stream.sqlite", timeout=10)
    while True:
        try:
            stamp, counts = fetch()
            save(db, stamp, counts)
            print(stamp, len(counts), sum(counts.values()), flush=True)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            logging.exception("Snapshot failed")
            if not args.watch:
                raise
        if not args.watch:
            break
        time.sleep(300)
