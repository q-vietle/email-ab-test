"""How a visit turns into an order, in real browsing data (OTTO, CC BY 4.0).

Input : data/raw/otto_train_zip_prefix_448MiB.bin  (see fetch_otto.py)
Output: outputs/otto_journey.json, outputs/otto_journey.csv

One OTTO "session" is one anonymous user's activity in a four-week period; it is
called "user" below.

  cohort   users whose first event falls in the first COHORT_HOURS hours of the
           data (local Monday 2022-08-01, Europe/Berlin)
  visit    a run of events with no gap longer than 30 minutes
  window   7 days from the user's first event

The numbers describe one German retailer in August 2022. They are not linked to
the Hillstrom customers.

Usage:  python src/otto_journey.py
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "otto_train_zip_prefix_448MiB.bin"
OUT_DIR = ROOT / "outputs"
TMP_DIR = ROOT / "_tmp"

T_START_MS = 1659304800000  # 2022-07-31T22:00:00Z = 2022-08-01 00:00 Europe/Berlin
COHORT_HOURS = 24
VISIT_GAP_MS = 30 * 60 * 1000
DAY_MS = 24 * 3600 * 1000


def inflate_prefix(src: Path, dst: Path) -> int:
    """Inflate the single deflate member of a truncated zip file to `dst`.

    Stops at the end of the available bytes and cuts the output after the
    last complete line. Returns the number of bytes written.
    """
    with src.open("rb") as f:
        head = f.read(30)
        sig, _ver, _flags, method, _t, _d, _crc, _cs, _us, nlen, xlen = struct.unpack(
            "<IHHHHHIIIHH", head
        )
        if sig != 0x04034B50 or method != 8:
            raise RuntimeError("unexpected archive header (need a zip local header, deflate)")
        f.seek(30 + nlen + xlen)
        inflater = zlib.decompressobj(-15)
        written = 0
        last_newline = -1
        with dst.open("wb") as out:
            for block in iter(lambda: f.read(4 << 20), b""):
                data = inflater.decompress(block)
                pos = data.rfind(b"\n")
                if pos >= 0:
                    last_newline = written + pos
                out.write(data)
                written += len(data)
    if last_newline < 0:
        raise RuntimeError("no complete line found in the inflated prefix")
    with dst.open("r+b") as out:
        out.truncate(last_newline + 1)
    return last_newline + 1


def main() -> int:
    if not RAW.exists():
        print(f"[otto_journey] {RAW.relative_to(ROOT)} not found. Run src/fetch_otto.py first.",
              file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    jsonl = TMP_DIR / "otto_prefix.jsonl"
    dbfile = TMP_DIR / "otto_journey.duckdb"
    for p in (jsonl, dbfile):
        p.unlink(missing_ok=True)

    n_bytes = inflate_prefix(RAW, jsonl)
    print(f"[otto_journey] inflated {n_bytes:,} bytes of JSON lines")

    con = duckdb.connect(str(dbfile))
    con.execute("SET threads = 4")
    con.execute("SET memory_limit = '1500MB'")
    con.execute(f"SET temp_directory = '{(TMP_DIR / 'duckdb_tmp').as_posix()}'")
    con.execute("SET preserve_insertion_order = false")

    con.execute(
        f"""
        CREATE TABLE raw AS
        SELECT session AS user_id, events
        FROM read_json('{jsonl.as_posix()}', format = 'newline_delimited',
             columns = {{session: 'BIGINT',
                         events: 'STRUCT(aid BIGINT, ts BIGINT, "type" VARCHAR)[]'}})
        """
    )
    n_users_prefix, max_first_ts = con.execute(
        "SELECT count(*), max(events[1].ts) FROM raw"
    ).fetchone()
    cohort_end = T_START_MS + COHORT_HOURS * 3600 * 1000
    if max_first_ts < cohort_end:
        raise RuntimeError("prefix does not cover the cohort window; download a longer prefix")

    con.execute(
        f"""
        CREATE TABLE ev AS
        WITH e AS (
            SELECT user_id, unnest(events) AS s
            FROM raw
            WHERE events[1].ts >= {T_START_MS} AND events[1].ts < {cohort_end}
        ),
        f AS (SELECT user_id, s.ts AS ts, s.type AS type, s.aid AS aid FROM e)
        SELECT user_id, ts, type, aid,
               min(ts) OVER (PARTITION BY user_id) AS t0,
               CASE WHEN lag(ts) OVER w IS NULL OR ts - lag(ts) OVER w > {VISIT_GAP_MS}
                    THEN 1 ELSE 0 END AS visit_start
        FROM f
        WINDOW w AS (PARTITION BY user_id ORDER BY ts)
        """
    )
    con.execute(
        f"""
        CREATE TABLE u AS
        SELECT user_id,
               count(*)                                                        AS n_events_all,
               sum(CASE WHEN ts < t0 + 7*{DAY_MS} THEN 1 ELSE 0 END)            AS n_events_7d,
               sum(CASE WHEN ts < t0 + 7*{DAY_MS} THEN visit_start ELSE 0 END)  AS n_visits_7d,
               max(CASE WHEN type = 'carts'  AND ts < t0 + 7*{DAY_MS} THEN 1 ELSE 0 END)  AS cart_7d,
               max(CASE WHEN type = 'orders' AND ts < t0 + 1*{DAY_MS} THEN 1 ELSE 0 END)  AS order_1d,
               max(CASE WHEN type = 'orders' AND ts < t0 + 3*{DAY_MS} THEN 1 ELSE 0 END)  AS order_3d,
               max(CASE WHEN type = 'orders' AND ts < t0 + 7*{DAY_MS} THEN 1 ELSE 0 END)  AS order_7d,
               max(CASE WHEN type = 'orders' AND ts < t0 + 14*{DAY_MS} THEN 1 ELSE 0 END) AS order_14d,
               max(CASE WHEN type = 'orders' AND ts < t0 + 21*{DAY_MS} THEN 1 ELSE 0 END) AS order_21d,
               count(DISTINCT CASE WHEN type = 'orders' AND ts < t0 + 7*{DAY_MS}
                                   THEN ts // 1000 END)                         AS n_orders_7d,
               sum(CASE WHEN type = 'orders' AND ts < t0 + 7*{DAY_MS} THEN 1 ELSE 0 END)  AS n_order_items_7d
        FROM ev GROUP BY user_id
        """
    )
    # Visit in which the first in-window order happened (1 = first visit).
    con.execute(
        f"""
        CREATE TABLE first_order AS
        WITH v AS (
            SELECT user_id, ts, type, t0,
                   sum(visit_start) OVER (PARTITION BY user_id ORDER BY ts
                                          ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS visit_no
            FROM ev
        )
        SELECT user_id, min(visit_no) AS first_order_visit, min(ts - t0) AS first_order_lag_ms
        FROM v WHERE type = 'orders' AND ts < t0 + 7*{DAY_MS}
        GROUP BY user_id
        """
    )

    one = lambda q: con.execute(q).fetchone()  # noqa: E731
    n_users, = one("SELECT count(*) FROM u")
    row = one(
        """
        SELECT avg(cart_7d), avg(order_1d), avg(order_3d), avg(order_7d), avg(order_14d),
               avg(order_21d), sum(order_7d)::DOUBLE / sum(cart_7d),
               sum(CASE WHEN order_7d = 1 AND cart_7d = 0 THEN 1 ELSE 0 END),
               avg(n_visits_7d), avg(CASE WHEN n_visits_7d >= 2 THEN 1.0 ELSE 0.0 END),
               sum(n_events_7d)::DOUBLE / sum(n_visits_7d), min(n_events_all),
               sum(order_7d)
        FROM u
        """
    )
    (p_cart, p_o1, p_o3, p_o7, p_o14, p_o21, p_order_given_cart, n_order_no_cart,
     mean_visits, share_repeat, events_per_visit, min_events, n_orderers_7d) = row
    visits_dist = con.execute(
        """
        SELECT CASE WHEN n_visits_7d >= 6 THEN '6+' ELSE n_visits_7d::VARCHAR END AS k,
               count(*)::DOUBLE / (SELECT count(*) FROM u) AS share
        FROM u GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    orders_row = one(
        """
        SELECT avg(n_orders_7d), avg(CASE WHEN n_orders_7d >= 2 THEN 1.0 ELSE 0.0 END),
               sum(n_order_items_7d)::DOUBLE / sum(n_orders_7d)
        FROM u WHERE order_7d = 1
        """
    )
    fo_row = one(
        f"""
        SELECT avg(CASE WHEN first_order_visit = 1 THEN 1.0 ELSE 0.0 END),
               avg(CASE WHEN first_order_lag_ms < {DAY_MS} THEN 1.0 ELSE 0.0 END),
               count(*)
        FROM first_order
        """
    )
    type_share = con.execute(
        "SELECT type, count(*)::DOUBLE / (SELECT count(*) FROM ev) FROM ev GROUP BY 1 ORDER BY 1"
    ).fetchall()
    n_events_cohort, = one("SELECT count(*) FROM ev")
    con.close()

    rates = {
        "source": "OTTO recsys dataset, train split, CC BY 4.0 (see data/SOURCES.md)",
        "data_kind": "real data",
        "cohort_definition": (
            f"users whose first event is in the first {COHORT_HOURS} hours of the extract "
            "(2022-08-01 local time, Europe/Berlin); visit = events with gaps <= 30 minutes; "
            "window = 7 days from the first event"
        ),
        "n_users_in_prefix": int(n_users_prefix),
        "n_users_cohort": int(n_users),
        "n_events_cohort": int(n_events_cohort),
        "min_events_per_user_all_time": int(min_events),
        "event_type_share_cohort": {t: round(s, 6) for t, s in type_share},
        "p_cart_7d": round(p_cart, 6),
        "p_order_1d": round(p_o1, 6),
        "p_order_3d": round(p_o3, 6),
        "p_order_7d": round(p_o7, 6),
        "p_order_14d": round(p_o14, 6),
        "p_order_21d": round(p_o21, 6),
        "p_order_7d_given_cart_7d": round(p_order_given_cart, 6),
        "n_users_order_7d": int(n_orderers_7d),
        "n_users_order_7d_without_cart_7d": int(n_order_no_cart),
        "share_of_21d_orderers_who_order_within_7d": round(p_o7 / p_o21, 6),
        "share_of_14d_orderers_who_order_within_7d": round(p_o7 / p_o14, 6),
        "mean_visits_7d": round(mean_visits, 6),
        "share_users_2plus_visits_7d": round(share_repeat, 6),
        "visits_7d_distribution": {k: round(s, 6) for k, s in visits_dist},
        "mean_events_per_visit_7d": round(events_per_visit, 6),
        "orderers_7d_mean_orders": round(orders_row[0], 6),
        "orderers_7d_share_2plus_orders": round(orders_row[1], 6),
        "mean_items_per_order_7d": round(orders_row[2], 6),
        "first_order_in_first_visit_share": round(fo_row[0], 6),
        "first_order_within_24h_share": round(fo_row[1], 6),
    }
    (OUT_DIR / "otto_journey.json").write_text(json.dumps(rates, indent=2) + "\n", encoding="utf-8")

    flat = [(k, v) for k, v in rates.items() if not isinstance(v, (dict, str))]
    with (OUT_DIR / "otto_journey.csv").open("w", encoding="utf-8", newline="") as f:
        f.write("measure,value\n")
        for k, v in flat:
            f.write(f"{k},{v}\n")
        for k, v in rates["visits_7d_distribution"].items():
            f.write(f"visits_7d_share[{k}],{v}\n")

    for p in (jsonl, dbfile):
        p.unlink(missing_ok=True)
    print(json.dumps(rates, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
