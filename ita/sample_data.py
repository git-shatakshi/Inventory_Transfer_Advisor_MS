"""Generate the demo dataset: 23 depots, 12 parts, with eight planted scenarios.

Run:  python -m ita.sample_data      (writes CSVs to ./data)
All names, quantities and prices are illustrative.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

PLAN_DATE = date(2026, 12, 1)

DEPOTS = [("Delhi", "N"), ("Chandigarh", "N"), ("Jaipur", "N"), ("Lucknow", "N"), ("Dehradun", "N"),
          ("Mumbai", "W"), ("Pune", "W"), ("Ahmedabad", "W"), ("Indore", "W"), ("Nagpur", "W"), ("Goa", "W"),
          ("Chennai", "S"), ("Bengaluru", "S"), ("Hyderabad", "S"), ("Kochi", "S"), ("Coimbatore", "S"),
          ("Vijayawada", "S"), ("Kolkata", "E"), ("Bhubaneswar", "E"), ("Guwahati", "E"), ("Patna", "E"),
          ("Ranchi", "E"), ("Raipur", "E")]

# name, short, price, lead, express days, express freight/unit, normal freight/unit
PARTS = [("LED driver 40W", "Driver 40W", 800, 14, 5, 150, 10),
         ("Panel 2x2 36W", "Panel 2x2", 1200, 10, 5, 120, 12),
         ("Downlight 12W", "Downlight", 450, 10, 3, 60, 6),
         ("Batten 20W", "Batten", 300, 12, 4, 40, 4),
         ("Driver 12W", "Driver 12W", 60, 4, 2, 15, 5),
         ("Floodlight 100W", "Flood 100W", 2200, 12, 5, 250, 25),
         ("Street light 60W (old model)", "Street 60W", 1800, 20, 7, 200, 20),
         ("Track light 30W", "Track 30W", 950, 14, 5, 110, 10),
         ("High-bay 150W", "High-bay", 3200, 18, 6, 300, 30),
         ("Smart bulb 9W", "Smart bulb", 220, 9, 3, 25, 3),
         ("Emergency kit", "Emerg. kit", 1400, 16, 6, 160, 15),
         ("Strip light 5m", "Strip 5m", 650, 11, 4, 70, 7)]

BASE_TRANSIT = {"NN": 2, "WW": 2, "SS": 2, "EE": 2, "NW": 3, "WS": 3, "NE": 4, "WE": 4, "SE": 4, "NS": 5}


def transit(a: tuple[str, str], b: tuple[str, str]) -> int:
    key = a[1] + b[1]
    t = BASE_TRANSIT.get(key) or BASE_TRANSIT[key[::-1]]
    return t + (2 if "Guwahati" in (a[0], b[0]) else 0)


def cost_per_unit(t: int) -> int:
    return 10 if t <= 2 else 18 if t == 3 else 22 if t == 4 else 25


# Planted scenarios: (part index, depot) -> (daily demand, on hand, reserved, open PO (qty, day) or None)
PLANTED = {
    (0, "Chennai"): (2.05, 14, 2, None),      # S1 transfer from Pune
    (0, "Pune"): (1.7, 280, 8, None),
    (0, "Delhi"): (1.5, 185, 5, None),
    (0, "Lucknow"): (1.5, 13, 1, None),
    (1, "Hyderabad"): (6, 50, 2, None),       # S2 donor can spare only part
    (1, "Ahmedabad"): (2, 305, 5, None),
    (2, "Guwahati"): (3, 13, 1, None),        # S3 spare only far away -> expedite
    (2, "Kochi"): (1, 205, 5, None),
    (3, "Lucknow"): (4, 22, 2, (200, 3)),     # S4 wait for open PO
    (3, "Goa"): (1.9, 7, 1, None),            # S8 Goa and Bengaluru compete for Mumbai
    (3, "Bengaluru"): (1.9, 8, 0, None),
    (3, "Mumbai"): (1, 170, 0, None),
    (3, "Delhi"): (1, 175, 5, None),
    (4, "Indore"): (0.4, 2, 0, None),         # S5 small quantity -> buy
    (4, "Kolkata"): (0.5, 120, 0, None),
    (5, "Jaipur"): (4, 22, 2, None),          # S6 split transfer
    (5, "Delhi"): (2, 272, 2, None),
    (5, "Chandigarh"): (1, 172, 2, None),
}


def generate(seed: int = 20261201):
    rng = random.Random(seed)
    depots = [{"depot": n, "region": r} for n, r in DEPOTS]
    parts = [{"part": p[0], "short_name": p[1], "unit_price": p[2], "lead_time_days": p[3], "express_days": p[4],
              "express_freight_per_unit": p[5], "normal_freight_per_unit": p[6]} for p in PARTS]
    stock, pos = [], []
    for k, p in enumerate(PARTS):
        min_days = p[3] + 7
        for name, _ in DEPOTS:
            po = None
            if (k, name) in PLANTED:
                d, oh, rs, po = PLANTED[(k, name)]
            elif k == 6:  # S7 old model: stock everywhere, no demand
                d, oh, rs = 0, rng.randint(40, 300), 0
            elif k < 6:  # planted parts: everything else healthy
                d = rng.randint(10, 50) / 10
                rs = rng.randint(0, 4)
                oh = round(d * rng.randint(min_days + 5, 75)) + rs
            else:  # background parts: mostly healthy, some short, some excess
                d = rng.randint(10, 80) / 10
                rs = rng.randint(0, 6)
                r = rng.random()
                doh = (rng.randint(3, max(4, min_days - 4)) if r < .15 else
                       rng.randint(100, 200) if r < .35 else rng.randint(min_days + 5, 80))
                oh = round(d * doh) + rs
                if r < .15 and rng.random() < .3:
                    po = (round(d * 40), rng.randint(3, 20))
            stock.append({"depot": name, "part": p[0], "on_hand": oh, "reserved": rs, "avg_daily_demand": d})
            if po:
                pos.append({"depot": name, "part": p[0], "qty": po[0],
                            "arrival_date": (PLAN_DATE + timedelta(days=po[1])).isoformat()})
    lanes = [{"from_depot": a[0], "to_depot": b[0], "transit_days": transit(a, b),
              "cost_per_unit": cost_per_unit(transit(a, b))} for a in DEPOTS for b in DEPOTS if a != b]
    return depots, parts, stock, pos, lanes


def write(folder: str | Path = "data") -> Path:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    names = ["depots", "parts", "stock", "open_pos", "lanes"]
    for name, rows in zip(names, generate()):
        cols = list(rows[0].keys()) if rows else ["depot", "part", "qty", "arrival_date"]
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    return out


def network():
    """In-memory demo network (no files needed)."""
    from .data import build
    return build(PLAN_DATE, *generate())


if __name__ == "__main__":
    print(f"Wrote sample data to {write().resolve()}")
