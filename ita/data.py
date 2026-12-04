"""Load the network from CSV files (demo) or Snowflake (production).

Both sources produce the same Network object, so the engine and the AI layer
don't care where the data came from.
"""
from __future__ import annotations

import csv
import os
from datetime import date
from pathlib import Path

from .engine import Depot, Network, OpenPO, Part, Stock


def _rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(plan_date: date, depots, parts, stock, pos, lanes) -> Network:
    return Network(
        plan_date=plan_date,
        depots=[Depot(r["depot"], r["region"]) for r in depots],
        parts=[Part(r["part"], r["short_name"], float(r["unit_price"]), int(r["lead_time_days"]),
                    int(r["express_days"]), float(r["express_freight_per_unit"]),
                    float(r["normal_freight_per_unit"])) for r in parts],
        stock={(r["depot"], r["part"]): Stock(float(r["on_hand"]), float(r["reserved"]),
                                              float(r["avg_daily_demand"])) for r in stock},
        open_pos={(r["depot"], r["part"]): OpenPO(int(r["qty"]), (date.fromisoformat(str(r["arrival_date"])[:10]) - plan_date).days)
                  for r in pos},
        lanes={(r["from_depot"], r["to_depot"]): (int(r["transit_days"]), float(r["cost_per_unit"])) for r in lanes},
    )


def load_csv(folder: str | Path, plan_date: date) -> Network:
    d = Path(folder)
    return build(plan_date, _rows(d / "depots.csv"), _rows(d / "parts.csv"), _rows(d / "stock.csv"),
                 _rows(d / "open_pos.csv"), _rows(d / "lanes.csv"))


def load_snowflake(cfg: dict, plan_date: date) -> Network:
    """Read the same six datasets from Snowflake with a read-only role.

    cfg["tables"] maps each dataset to a table or view whose columns match the CSV
    headers (create thin views over your real tables if the names differ).
    Credentials come from environment variables, never from the config file.
    """
    import snowflake.connector  # optional dependency: pip install snowflake-connector-python

    conn = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
        password=os.environ.get("SNOWFLAKE_PASSWORD"), authenticator=os.environ.get("SNOWFLAKE_AUTHENTICATOR", "snowflake"),
        role=os.environ.get("SNOWFLAKE_ROLE"), warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE"),
        database=cfg.get("database"), schema=cfg.get("schema"))
    try:
        cur = conn.cursor(snowflake.connector.DictCursor)

        def q(name: str) -> list[dict]:
            cur.execute(f"select * from {cfg['tables'][name]}")  # table names come from your own config
            return [{k.lower(): v for k, v in row.items()} for row in cur.fetchall()]

        return build(plan_date, q("depots"), q("parts"), q("stock"), q("open_pos"), q("lanes"))
    finally:
        conn.close()
