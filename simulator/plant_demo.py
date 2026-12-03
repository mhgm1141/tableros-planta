"""
Planta demo: a discrete-event simulation of a fictional biscuit and cracker plant.

It writes ``data/events.json``: one week of machine timelines, in minutes from
Monday 00:00. The dashboards replay that week against the visitor's clock, so
the plant looks live with no server and no database behind it.

Modelling choices
-----------------
* Three production lines. Each runs a sequence of lots: mixing -> forming ->
  baking -> packaging (two flow-wrappers).
* Unplanned stops arrive as a Poisson process while a machine is running
  (exponential gaps, one rate per area): flow-wrappers jam often and briefly,
  ovens rarely and for longer.
* Stop, lot and changeover durations are lognormal: right-skewed, never
  negative, with the long tail of slow events that real lines show.
* Dropping an allergen between two lots forces a full cleandown, so the
  scheduler prefers sequences that keep allergens together.
* Sunday 22:00 to Monday 06:00 is the weekly sanitation. The week therefore
  wraps with every machine stopped, and there is no seam when it repeats.

The seed is fixed: every run writes the same file.
"""
from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from pathlib import Path

SEED = 1127
DAY = 24 * 60
WEEK = 7 * DAY
LINE_START = 6 * 60                  # Monday 06:00
SANITATION = 6 * DAY + 22 * 60       # Sunday 22:00
FIRST_LOT = 31001
RUN_ALLOWANCE = 1.08                 # plan 8 % above pure run time for stops

OUT = Path(__file__).resolve().parent.parent / "data" / "events.json"

AREAS = [
    {"key": "MIXING",    "title": {"es": "Mezclado",  "en": "Mixing"}},
    {"key": "FORMING",   "title": {"es": "Moldeado",  "en": "Forming"}},
    {"key": "BAKING",    "title": {"es": "Horneado",  "en": "Baking"}},
    {"key": "PACKAGING", "title": {"es": "Envasado",  "en": "Packaging"}},
]

# Per area: minutes behind the line's lot start, unplanned stops per running
# hour, lognormal stop duration (median minutes, sigma), minutes between two
# output records, and the stop reasons that can occur.
STAGES = {
    "MIXING":    dict(offset=0,  rate=0.06, median=18, sigma=0.6, pulse=25,
                      reasons=["MOTOR_OVERLOAD", "INGREDIENT_SHORT", "SCALE_FAULT"]),
    "FORMING":   dict(offset=15, rate=0.10, median=10, sigma=0.6, pulse=10,
                      reasons=["DOUGH_STICKING", "CUTTER_JAM", "SENSOR_FAULT"]),
    "BAKING":    dict(offset=25, rate=0.03, median=35, sigma=0.5, pulse=15,
                      reasons=["BURNER_FAULT", "BELT_TRACKING", "TEMP_OUT_OF_RANGE"]),
    "PACKAGING": dict(offset=45, rate=0.80, median=4,  sigma=0.7, pulse=3,
                      reasons=["FILM_JAM", "SEAL_TEMP", "FILM_SHORT", "PRINT_MARK"]),
}

REASONS = {
    # Planned stops.
    "STARTUP":            {"by": "plan",     "es": "Arranque de línea",                 "en": "Line start-up"},
    "PRODUCT_CHANGE":     {"by": "plan",     "es": "Cambio de producto",                "en": "Product changeover"},
    "ALLERGEN_CLEAN":     {"by": "plan",     "es": "Limpieza por cambio de alérgeno",   "en": "Allergen cleandown"},
    "SANITATION":         {"by": "plan",     "es": "Limpieza sanitaria semanal",        "en": "Weekly sanitation"},
    "WAITING_UPSTREAM":   {"by": "plan",     "es": "Esperando producto del proceso anterior",
                                             "en": "Waiting for upstream product"},
    "WAITING_SCHEDULE":   {"by": "plan",     "es": "Esperando la hora programada del lote",
                                             "en": "Holding for the scheduled lot start"},
    "NO_ORDER":           {"by": "plan",     "es": "Sin orden liberada",                "en": "No order released"},
    "OVERHAUL":           {"by": "plan",     "es": "En mantenimiento mayor",            "en": "Major overhaul in progress"},
    # Unplanned stops: who stopped the machine.
    "MOTOR_OVERLOAD":     {"by": "system",   "es": "Sobrecarga del motor",              "en": "Motor overload"},
    "INGREDIENT_SHORT":   {"by": "operator", "es": "Falta de ingrediente",              "en": "Ingredient shortage"},
    "SCALE_FAULT":        {"by": "operator", "es": "Falla de la balanza",               "en": "Scale fault"},
    "DOUGH_STICKING":     {"by": "operator", "es": "Masa pegada al molde",              "en": "Dough sticking to the die"},
    "CUTTER_JAM":         {"by": "operator", "es": "Atasco del cortador",               "en": "Cutter jam"},
    "SENSOR_FAULT":       {"by": "system",   "es": "Falla de sensor",                   "en": "Sensor fault"},
    "BURNER_FAULT":       {"by": "system",   "es": "Falla de quemador",                 "en": "Burner fault"},
    "BELT_TRACKING":      {"by": "operator", "es": "Banda desalineada",                 "en": "Belt tracking issue"},
    "TEMP_OUT_OF_RANGE":  {"by": "system",   "es": "Temperatura fuera de rango",        "en": "Temperature out of range"},
    "FILM_JAM":           {"by": "operator", "es": "Atasco de film",                    "en": "Film jam"},
    "SEAL_TEMP":          {"by": "system",   "es": "Temperatura de sellado",            "en": "Seal temperature fault"},
    "FILM_SHORT":         {"by": "operator", "es": "Falta de film",                     "en": "Out of film"},
    "PRINT_MARK":         {"by": "system",   "es": "La fotocélula no lee la marca",     "en": "Print mark not detected"},
}

PRODUCTS = [
    # Line 1: sweet biscuits.
    {"id": "VAN12", "line": 1, "allergens": ["milk"],
     "es": "Galleta de vainilla x12",         "en": "Vanilla biscuits 12-pack"},
    {"id": "CHOC8", "line": 1, "allergens": ["milk"],
     "es": "Galleta con chispas de chocolate", "en": "Chocolate chip cookies"},
    {"id": "OATR6", "line": 1, "allergens": [],
     "es": "Galleta de avena y pasas",          "en": "Oat and raisin cookies"},
    {"id": "ALMD6", "line": 1, "allergens": ["nuts"],
     "es": "Galleta de avena con almendras",    "en": "Oat and almond cookies"},
    {"id": "BUTM1", "line": 1, "allergens": ["milk"],
     "es": "Mini galletas de mantequilla",      "en": "Mini butter cookies"},
    # Line 2: crackers.
    {"id": "SODA8", "line": 2, "allergens": [],
     "es": "Galleta soda familiar",             "en": "Family-size saltines"},
    {"id": "WHSE6", "line": 2, "allergens": ["sesame"],
     "es": "Galleta integral con ajonjolí",     "en": "Whole-wheat sesame crackers"},
    {"id": "CHEZ6", "line": 2, "allergens": ["milk"],
     "es": "Crackers de queso",                 "en": "Cheese crackers"},
    {"id": "RICE4", "line": 2, "allergens": [],
     "es": "Galleta de arroz con sal de mar",   "en": "Sea-salt rice crackers"},
    # Line 3: wafers and sandwich biscuits.
    {"id": "WSTR6", "line": 3, "allergens": ["milk"],
     "es": "Wafer de fresa",                    "en": "Strawberry wafers"},
    {"id": "WCHO6", "line": 3, "allergens": ["milk"],
     "es": "Wafer de chocolate",                "en": "Chocolate wafers"},
    {"id": "LEMN6", "line": 3, "allergens": [],
     "es": "Galleta rellena de limón",          "en": "Lemon sandwich biscuits"},
    {"id": "PNUT6", "line": 3, "allergens": ["peanut"],
     "es": "Galleta rellena de maní",           "en": "Peanut butter sandwich biscuits"},
]
PRODUCT = {p["id"]: p for p in PRODUCTS}


def machines() -> list[dict]:
    """Sixteen machines: one of each stage per line, two flow-wrappers per
    line, and a fourth oven that is out of service all week."""
    kinds = {
        "MIXING":    ("MIX", {"es": "MEZCLA", "en": "MIXER"}),
        "FORMING":   ("FRM", {"es": "MOLDE",  "en": "FORMER"}),
        "BAKING":    ("OVN", {"es": "HORNO",  "en": "OVEN"}),
        "PACKAGING": ("FLW", {"es": "FLOW",   "en": "FLOW"}),
    }
    out = []
    for area, (prefix, name) in kinds.items():
        per_line = 2 if area == "PACKAGING" else 1
        number = 0
        for line in (1, 2, 3):
            for _ in range(per_line):
                number += 1
                out.append({
                    "code": f"{prefix}-{number:02d}",
                    "area": area,
                    "line": line,
                    "alias": {lang: f"{name[lang]} {number}" for lang in ("es", "en")},
                })
        if area == "BAKING":
            out.append({"code": "OVN-04", "area": "BAKING", "line": None,
                        "alias": {"es": "HORNO 4", "en": "OVEN 4"},
                        "out_of_service": True})
    return out


def lognormal(rng: random.Random, median: float, sigma: float) -> float:
    return rng.lognormvariate(math.log(median), sigma)


def needs_cleandown(before: dict | None, after: dict) -> bool:
    """A cleandown is needed when the next product drops an allergen."""
    return bool(before) and bool(set(before["allergens"]) - set(after["allergens"]))


def plan_line(rng: random.Random, line: int) -> list[dict]:
    """The line's plan for the week: start-up, then lots separated by
    changeovers, cleandowns and the odd wait for an order to be released."""
    products = [p for p in PRODUCTS if p["line"] == line]
    plan = [{"kind": "C", "reason": "STARTUP", "start": LINE_START,
             "minutes": lognormal(rng, 35, 0.25)}]
    t = plan[0]["start"] + plan[0]["minutes"]
    previous = None
    while t < SANITATION:
        if previous is not None:
            if rng.random() < 0.08:
                wait = lognormal(rng, 30, 0.5)
                plan.append({"kind": "I", "reason": "NO_ORDER", "start": t, "minutes": wait})
                t += wait
        candidates = [p for p in products if p is not previous]
        weights = [0.25 if needs_cleandown(previous, p) else 1.0 for p in candidates]
        product = rng.choices(candidates, weights)[0]
        if previous is not None:
            clean = needs_cleandown(previous, product)
            minutes = lognormal(rng, 90, 0.25) if clean else lognormal(rng, 30, 0.3)
            plan.append({"kind": "C", "start": t, "minutes": minutes,
                         "reason": "ALLERGEN_CLEAN" if clean else "PRODUCT_CHANGE"})
            t += minutes
        run = min(540.0, max(150.0, lognormal(rng, 300, 0.35)))
        run = round(run / 5) * 5
        plan.append({"kind": "R", "start": t, "minutes": run * RUN_ALLOWANCE,
                     "run": run, "product": product["id"]})
        t += run * RUN_ALLOWANCE
        previous = product
    return plan


def machine_timeline(rng: random.Random, machine: dict, plan: list[dict],
                     lot_number: dict[int, int]) -> list[list]:
    """Follow the line plan on one machine, adding its own Poisson stops.

    Segments are ``[start_minute, kind, reason, lot]`` and each one lasts until
    the next. Kinds: R running, S unplanned stop, C changeover or cleandown,
    I idle or waiting, W weekly sanitation, X out of service."""
    if machine.get("out_of_service"):
        return [[-4 * DAY, "X", "OVERHAUL", 0]]

    stage = STAGES[machine["area"]]
    segments = [[SANITATION - WEEK, "W", "SANITATION", 0]]
    t = float(LINE_START)

    for index, step in enumerate(plan):
        if t >= SANITATION:
            break
        if step["kind"] == "C":
            # Same kind of changeover as the line, own duration on this machine.
            median = {"STARTUP": 35, "PRODUCT_CHANGE": 30, "ALLERGEN_CLEAN": 90}[step["reason"]]
            minutes = lognormal(rng, median, 0.25)
            segments.append([t, "C", step["reason"], 0])
            t += minutes
        elif step["kind"] == "I":
            segments.append([t, "I", "NO_ORDER", 0])
            t += step["minutes"]
        else:
            # A machine that is ahead of the plan waits: the mixer for the lot's
            # scheduled start, the others for product from the stage before.
            ready = step["start"] + stage["offset"]
            if ready - t >= 1:
                waiting = "WAITING_SCHEDULE" if stage["offset"] == 0 else "WAITING_UPSTREAM"
                segments.append([t, "I", waiting, 0])
                t = ready
            lot = lot_number[id(step)]
            remaining = step["run"]
            segments.append([t, "R", "", lot])
            while True:
                gap = rng.expovariate(stage["rate"] / 60)
                if gap >= remaining:
                    t += remaining
                    break
                t += gap
                remaining -= gap
                stop = max(1.0, lognormal(rng, stage["median"], stage["sigma"]))
                segments.append([t, "S", rng.choice(stage["reasons"]), lot])
                t += stop
                segments.append([t, "R", "", lot])

    # Whatever is running at Sunday 22:00 stops for the weekly sanitation.
    segments = [s for s in segments if s[0] < SANITATION]
    segments.append([SANITATION, "W", "SANITATION", 0])

    # Whole minutes, no zero-length segments, consecutive duplicates merged.
    tidy: list[list] = []
    for start, kind, reason, lot in segments:
        start = round(start)
        if tidy and start <= tidy[-1][0]:
            tidy[-1] = [tidy[-1][0], kind, reason, lot]
            continue
        if tidy and tidy[-1][1:] == [kind, reason, lot]:
            continue
        tidy.append([start, kind, reason, lot])
    return tidy


def time_shares(timeline: list[list]) -> dict[str, float]:
    """Share of the production week (outside sanitation) in each kind of segment."""
    minutes: dict[str, float] = defaultdict(float)
    for (start, kind, _, _), nxt in zip(timeline, timeline[1:] + [[WEEK]]):
        a, b = max(start, LINE_START), min(nxt[0], SANITATION)
        if b > a:
            minutes[kind] += b - a
    total = sum(minutes.values()) or 1
    return {kind: value / total for kind, value in minutes.items()}


# ---------------------------------------------------------------------------
# Materials: what the warehouse sends to each machine for each lot.
#
# Wheat flour comes from silos, so the warehouse only handles the other
# ingredients for the mixers (pallets), the toppings the formers sprinkle on the
# dough (sacks), the oil the ovens spray on the biscuits as they come out
# (drums) and the printed film for the flow-wrappers (reels).
# ---------------------------------------------------------------------------

DOUGH_PER_HOUR = 1100            # kg of dough a line mixes per running hour
PIECE_KG = {"ingredient": 1000, "topping": 25, "oil": 18, "film": 60}
TOPPING_EVERY = 60               # running minutes per sack of topping
OIL_EVERY = 120                  # running minutes per drum of spray oil
REEL_EVERY = 50                  # running minutes per film reel
MATERIAL_OF_AREA = {"MIXING": "ingredient", "FORMING": "topping", "BAKING": "oil", "PACKAGING": "film"}
SKU_KIND = {"TOP": "topping", "OIL": "oil", "FILM": "film"}   # prefix before ":"; none = ingredient

# Warehouse service rules: the first piece must
# leave 30 min before the programmed start; each next one, before that limit or
# within 20 min of the previous piece being mounted.
BEFORE_START = 30
AFTER_PREVIOUS = 20
ON_TIME = {"MIXING": 0.93, "FORMING": 0.92, "BAKING": 0.94, "PACKAGING": 0.91}   # this week
TREND_PER_WEEK = 0.006           # each week back in history is this much worse

INGREDIENTS = [
    {"id": "SUGAR",  "es": "Azúcar refinada",    "en": "Refined sugar"},
    {"id": "FAT",    "es": "Grasa vegetal",      "en": "Vegetable shortening"},
    {"id": "WHOLE",  "es": "Harina integral",    "en": "Whole-wheat flour"},
    {"id": "OATS",   "es": "Avena en hojuelas",  "en": "Rolled oats"},
    {"id": "RICE",   "es": "Harina de arroz",    "en": "Rice flour"},
    {"id": "MILK",   "es": "Leche en polvo",     "en": "Milk powder"},
    {"id": "COCOA",  "es": "Cacao en polvo",     "en": "Cocoa powder"},
    {"id": "CHEESE", "es": "Queso en polvo",     "en": "Cheese powder"},
    {"id": "PEANUT", "es": "Pasta de maní",      "en": "Peanut paste"},
    {"id": "SESAME", "es": "Ajonjolí",           "en": "Sesame seeds"},
    {"id": "ALMOND", "es": "Almendra fileteada", "en": "Sliced almonds"},
]

# Share of the dough that each warehouse ingredient makes up.
RECIPES = {
    "VAN12": {"SUGAR": .25, "FAT": .15, "MILK": .05},
    "CHOC8": {"SUGAR": .25, "FAT": .15, "COCOA": .05, "MILK": .05},
    "OATR6": {"WHOLE": .30, "OATS": .30, "SUGAR": .20, "FAT": .15},
    "ALMD6": {"WHOLE": .30, "OATS": .25, "ALMOND": .10, "SUGAR": .15, "FAT": .15},
    "BUTM1": {"FAT": .25, "SUGAR": .20, "MILK": .05},
    "SODA8": {"FAT": .12},
    "WHSE6": {"WHOLE": .70, "SESAME": .10, "FAT": .15},
    "CHEZ6": {"CHEESE": .12, "FAT": .15},
    "RICE4": {"RICE": .80, "FAT": .12},
    "WSTR6": {"SUGAR": .30, "FAT": .15, "MILK": .05},
    "WCHO6": {"SUGAR": .30, "FAT": .15, "COCOA": .10},
    "LEMN6": {"SUGAR": .30, "FAT": .15},
    "PNUT6": {"PEANUT": .20, "SUGAR": .20, "FAT": .15},
}

# Minor materials that machines request ad hoc, with a 4-hour service target.
REQUEST_TYPES = {
    "MIXING":    [{"es": "Aromas y colorantes", "en": "Flavours and colours"},
                  {"es": "Leudantes", "en": "Leavening agents"}],
    "FORMING":   [{"es": "Aceite desmoldante", "en": "Release agent"}],
    "BAKING":    [{"es": "Rasquetas de banda", "en": "Band scrapers"}],
    "PACKAGING": [{"es": "Cinta de codificado", "en": "Coding ribbon"}],
}
REQUEST_LIMIT = 4 * 60
REQUEST_FULL = 0.98

# Fictional customers: generic descriptions, so no real company is named.
CUSTOMERS = [
    {"es": "Cadena de supermercados 1", "en": "Supermarket chain 1",          "w": 9},
    {"es": "Cadena de supermercados 2", "en": "Supermarket chain 2",          "w": 7},
    {"es": "Cadena de supermercados 3", "en": "Supermarket chain 3",          "w": 4},
    {"es": "Distribuidor zona norte",   "en": "North-region distributor",     "w": 6},
    {"es": "Distribuidor zona sur",     "en": "South-region distributor",     "w": 6},
    {"es": "Distribuidor zona centro",  "en": "Central-region distributor",   "w": 5},
    {"es": "Mayorista mercado central", "en": "Central-market wholesaler",    "w": 5},
    {"es": "Tiendas de conveniencia",   "en": "Convenience-store chain",      "w": 4},
    {"es": "Cliente de exportación 1",  "en": "Export customer 1",            "w": 2},
    {"es": "Cliente de exportación 2",  "en": "Export customer 2",            "w": 1},
    {"es": "Canal institucional",       "en": "Institutional catering",       "w": 2},
    {"es": "Tienda en línea",           "en": "Online store",                 "w": 2},
]
IN_FULL = 0.90                    # a delivery is in full at 90 % of the planned kg

# The raw-materials warehouse: racks, levels, columns and pieces per position.
RACKS = [
    {"rack": "A", "material": "ingredient", "levels": 4, "columns": 16, "capacity": 1},
    {"rack": "B", "material": "ingredient", "levels": 4, "columns": 16, "capacity": 1},
    {"rack": "C", "material": "ingredient", "levels": 4, "columns": 16, "capacity": 1},
    {"rack": "D", "material": "ingredient", "levels": 4, "columns": 16, "capacity": 1},
    {"rack": "E", "material": "film",       "levels": 5, "columns": 16, "capacity": 8},
    {"rack": "F", "material": "film",       "levels": 5, "columns": 16, "capacity": 8},
    {"rack": "G", "material": "topping",    "levels": 5, "columns": 16, "capacity": 8},
    {"rack": "H", "material": "oil",        "levels": 4, "columns": 16, "capacity": 6},
]
COVER_DAYS = {"ingredient": 6.0, "topping": 6.0, "oil": 7.0, "film": 6.0}
SCARCE = {"ALMOND": 0.8}          # one ingredient runs short on purpose
RECEIPT_AT = 7 * 60               # supplier deliveries arrive at 07:00, Mon-Sat
PUT_AWAY = 90                     # and wait in receiving this long


def sku_material(sku: str) -> str:
    """Which kind of material a stock item is: TOP:, OIL: and FILM: items, or an ingredient."""
    return SKU_KIND.get(sku.split(":")[0], "ingredient") if ":" in sku else "ingredient"


def sku_name(sku: str) -> dict:
    """Names of a stock item in both languages."""
    for ingredient in INGREDIENTS:
        if ingredient["id"] == sku:
            return {"es": ingredient["es"], "en": ingredient["en"]}
    kind, product = sku.split(":")
    if kind == "OIL":
        return {"es": "Aceite vegetal de rociado", "en": "Vegetable spray oil"}
    p = PRODUCT[product]
    if kind == "TOP":
        return {"es": f"Cobertura · {p['es']}", "en": f"Topping · {p['en']}"}
    return {"es": f"Film impreso · {p['es']}", "en": f"Printed film · {p['en']}"}


def lot_spans(timeline: list[list]) -> dict[int, list[float]]:
    """First start and last end of every lot on one machine."""
    spans: dict[int, list[float]] = {}
    for (start, kind, _, lot), nxt in zip(timeline, timeline[1:] + [[WEEK]]):
        if kind in "RS" and lot:
            span = spans.setdefault(lot, [start, nxt[0]])
            span[1] = nxt[0]
    return spans


def pieces_for(area: str, lot: dict) -> list[str]:
    """The stock items one machine needs for one lot, one entry per piece."""
    run = lot["run_minutes"]
    if area == "MIXING":
        dough = run / 60 * DOUGH_PER_HOUR
        pieces = []
        for sku, share in RECIPES[lot["product"]].items():
            pieces += [sku] * max(1, round(dough * share / PIECE_KG["ingredient"]))
        # Interleave the ingredients the way they are tipped into the mixer.
        by_sku = defaultdict(list)
        for sku in pieces:
            by_sku[sku].append(sku)
        order = []
        while any(by_sku.values()):
            for sku in list(by_sku):
                if by_sku[sku]:
                    order.append(by_sku[sku].pop())
        return order
    if area == "FORMING":
        return [f"TOP:{lot['product']}"] * math.ceil(run / TOPPING_EVERY)
    if area == "BAKING":
        return ["OIL:SPRAY"] * math.ceil(run / OIL_EVERY)
    return [f"FILM:{lot['product']}"] * math.ceil(run / REEL_EVERY)


def make_units(rng: random.Random, plant: list[dict], timelines: dict, lots: list[dict],
               weeks_ago: int) -> list[list]:
    """Every piece the warehouse sends during the week.

    Each unit is [machine, lot, sku, reserved, dispatched, received, consumed,
    on_time, kg]: minutes of the week, so Monday lots can be reserved and sent
    on the previous Sunday (negative minutes)."""
    by_number = {lot["n"]: lot for lot in lots}
    units = []
    for machine in plant:
        area = machine["area"]
        if area not in MATERIAL_OF_AREA or machine.get("out_of_service"):
            continue
        p_on = ON_TIME[area] - TREND_PER_WEEK * weeks_ago
        offset = STAGES[area]["offset"]
        for lot_n, (start, end) in sorted(lot_spans(timelines[machine["code"]]).items()):
            lot = by_number[lot_n]
            skus = pieces_for(area, lot)
            planned = lot["plan_start"] + offset
            limit = planned - BEFORE_START
            # The warehouse stages the first half of the lot hours ahead and
            # sends the rest while the lot runs.
            first_batch = math.ceil(len(skus) / 2)
            previous_consumed = None
            for k, sku in enumerate(skus):
                consume = start + (end - start) * k / len(skus)
                reserve = planned - rng.uniform(6 * 60, 30 * 60)
                rule = limit if previous_consumed is None else max(limit, previous_consumed + AFTER_PREVIOUS)
                if k < first_batch:
                    aim, lead = limit, lognormal(rng, 150, 0.6)
                else:
                    aim, lead = rule, lognormal(rng, 45, 0.7)
                if rng.random() < p_on:
                    dispatch = aim - lead
                else:
                    dispatch = rule + lognormal(rng, 12, 0.8)
                dispatch = max(dispatch, reserve + 5)
                receive = dispatch + lognormal(rng, 6, 0.4)
                consume = max(consume, receive + 2)       # nothing is used before it arrives
                units.append([machine["code"], lot_n, sku, round(reserve), round(dispatch),
                              round(receive), round(consume), int(dispatch <= rule),
                              PIECE_KG[MATERIAL_OF_AREA[area]]])
                previous_consumed = consume
    return units


def make_requests(rng: random.Random, weeks_ago: int) -> list[list]:
    """Minor-material requests: [requested, area, type, sent, on_time_and_full]."""
    median = 95 + 4 * weeks_ago
    out = []
    for day in range(6):
        for area, types in REQUEST_TYPES.items():
            for _ in range(rng.randint(2, 5)):
                created = day * DAY + rng.uniform(6.5 * 60, 20 * 60)
                sent = created + lognormal(rng, median, 0.7)
                full = rng.random() < 0.96
                ok = sent - created <= REQUEST_LIMIT and full
                out.append([round(created), area, rng.randrange(len(types)), round(sent), int(ok)])
    return sorted(out)


def make_deliveries(rng: random.Random, weeks_ago: int) -> list[list]:
    """Customer delivery lines: [dispatched, customer, on_time, in_full, kg_plan, kg_sent]."""
    p_time = 0.93 - TREND_PER_WEEK * weeks_ago
    p_full = 0.96 - 0.003 * weeks_ago
    weights = [c["w"] for c in CUSTOMERS]
    out = []
    for day in range(6):
        for _ in range(rng.randint(13, 22)):
            customer = rng.choices(range(len(CUSTOMERS)), weights)[0]
            minute = day * DAY + rng.uniform(8 * 60, 19 * 60)
            plan = round(lognormal(rng, 1800, 0.6))
            full = rng.random() < p_full
            sent = plan if full else round(plan * rng.uniform(0.6, IN_FULL - 0.01))
            out.append([round(minute), customer, int(rng.random() < p_time), int(full), plan, sent])
    return sorted(out)


def simulate_week(seed: int, weeks_ago: int = 0) -> dict:
    """One full week of the plant: line plans, machine timelines and materials."""
    rng = random.Random(seed)
    plans = {line: plan_line(rng, line) for line in (1, 2, 3)}

    # Lot numbers follow the planned start across the three lines.
    runs = sorted(((step["start"], line, step) for line, plan in plans.items()
                   for step in plan if step["kind"] == "R"), key=lambda r: (r[0], r[1]))
    lot_number = {}
    lots = []
    for n, (start, line, step) in enumerate(runs, start=FIRST_LOT):
        lot_number[id(step)] = n
        lots.append({"n": n, "line": line, "product": step["product"],
                     "plan_start": round(step["start"]),
                     "plan_end": round(step["start"] + step["minutes"]),
                     "run_minutes": step["run"]})

    plant = machines()
    timelines = {m["code"]: machine_timeline(rng, m, plans.get(m["line"], []), lot_number)
                 for m in plant}
    return {
        "plant": plant,
        "lots": lots,
        "timelines": timelines,
        "units": make_units(rng, plant, timelines, lots, weeks_ago),
        "requests": make_requests(rng, weeks_ago),
        "deliveries": make_deliveries(rng, weeks_ago),
    }


# ---------------------------------------------------------------------------
# The warehouse: which rack position holds what, minute by minute.
# ---------------------------------------------------------------------------

def warehouse(units: list[list]) -> dict:
    """Rack positions, their stock on Monday 00:00 and every movement of the week.

    Each item has a block of positions. Supplier deliveries arrive at 07:00 from
    Monday to Saturday and top every item up to a few days of cover
    (order-up-to); pieces leave one by one as they are dispatched to machines.
    The stock on Monday 00:00 is the stock left on Sunday night, so the week
    repeats without a jump."""
    cells = []
    for rack in RACKS:
        for level in range(rack["levels"], 0, -1):
            for column in range(1, rack["columns"] + 1):
                cells.append({"rack": rack["rack"], "level": level, "column": column,
                              "material": rack["material"], "capacity": rack["capacity"],
                              "sku": None})

    material_of = {}
    for u in units:
        sku = u[2]
        material_of[sku] = sku_material(sku)
    weekly = defaultdict(int)
    for u in units:
        if 0 <= u[4] < WEEK:
            weekly[u[2]] += 1

    # Target stock per item, then a block of positions with 30 % headroom.
    target = {sku: max(1, math.ceil(n / 6 * SCARCE.get(sku, COVER_DAYS[material_of[sku]])))
              for sku, n in weekly.items()}
    for material in dict.fromkeys(r["material"] for r in RACKS):   # rack order, each once
        free = [c for c in cells if c["material"] == material]
        skus = sorted((s for s in target if material_of[s] == material),
                      key=lambda s: (-weekly[s], s))
        capacity = free[0]["capacity"]
        need = {s: math.ceil(target[s] * 1.3 / capacity) for s in skus}
        scale = min(1.0, len(free) / max(1, sum(need.values())))
        position = 0
        for s in skus:
            blocks = max(1, int(need[s] * scale))
            target[s] = min(target[s], blocks * capacity)
            for c in free[position:position + blocks]:
                c["sku"] = s
            position += blocks

    block = defaultdict(list)
    for i, c in enumerate(cells):
        if c["sku"]:
            block[c["sku"]].append(i)

    def canonical(sku: str, total: int) -> dict[int, int]:
        """Fill the item's positions from the first one, each to capacity."""
        out = {}
        for i in block[sku]:
            put = min(cells[i]["capacity"], total)
            out[i] = put
            total -= put
        return out

    dispatches = sorted((u[4], u[2]) for u in units if 0 <= u[4] < WEEK and u[2] in block)
    receipts = [day * DAY + RECEIPT_AT for day in range(6)]

    def run(start_counts: list[int]) -> tuple[list[int], list[list]]:
        counts = list(start_counts)
        moves = []
        ordered: dict[str, int] = {}
        events = ([(t, 0, None) for t in receipts] + [(t + PUT_AWAY, 1, None) for t in receipts]
                  + [(t, 2, s) for t, s in dispatches])
        for t, kind, sku in sorted(events, key=lambda e: (e[0], e[1])):
            if kind == 0:
                # Order-up-to: what each item lacks to reach its target arrives
                # at receiving now...
                ordered = {s: max(0, target[s] - sum(counts[i] for i in positions))
                           for s, positions in block.items()}
                moves.append([t, -1, sum(ordered.values())])
            elif kind == 1:
                # ...and goes into the racks after put-away, re-packed.
                for s, positions in block.items():
                    have = sum(counts[i] for i in positions)
                    for i, n in canonical(s, have + ordered.get(s, 0)).items():
                        if n != counts[i]:
                            moves.append([t, i, n - counts[i]])
                            counts[i] = n
                moves.append([t, -1, -sum(ordered.values())])
            else:
                # The piece leaves from the last position that still has stock.
                for i in reversed(block[sku]):
                    if counts[i] > 0:
                        counts[i] -= 1
                        moves.append([t, i, -1])
                        break
        moves.sort(key=lambda m: m[0])
        return counts, moves

    first = [0] * len(cells)
    for s in block:
        for i, n in canonical(s, target[s]).items():
            first[i] = n
    sunday_night, _ = run(first)
    monday, moves = run(sunday_night)

    rng = random.Random(SEED + 99)
    return {
        "racks": RACKS,
        "cells": [[c["rack"], c["level"], c["column"], c["sku"] or ""] for c in cells],
        "start": monday,
        "moves": moves,
        "targets": target,
        "zones": {
            "RECEIVING": {"es": "Recepción", "en": "Receiving"},
            "QUARANTINE": {"es": "Cuarentena de calidad", "en": "Quality hold"},
            "FLOOR": {"es": "Piso", "en": "Floor stacking"},
        },
        # Pieces on hold and on the floor change once a day.
        "zones_by_day": {"QUARANTINE": [rng.randint(2, 9) for _ in range(7)],
                         "FLOOR": [rng.randint(0, 6) for _ in range(7)]},
    }


# ---------------------------------------------------------------------------
# History: 25 earlier weeks, kept only as daily totals.
# ---------------------------------------------------------------------------

HISTORY_WEEKS = 25


def median(values: list[float]) -> float | None:
    if not values:
        return None
    values = sorted(values)
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def daily_totals(week: dict, machine_codes: list[str]) -> dict:
    """Service level per day and machine, requests per day and area, and
    delivery OTIF per day and customer, for one finished week."""
    days = range(7)
    sla = {d: {m: [] for m in machine_codes} for d in days}
    lots = {d: {m: defaultdict(list) for m in machine_codes} for d in days}
    for machine, lot, _, _, dispatched, _, consumed, ok, _ in week["units"]:
        if not 0 <= dispatched < WEEK:
            continue
        d = int(dispatched // DAY)
        sla[d][machine].append((ok, consumed - dispatched))
        lots[d][machine][lot].append(ok)

    out_sla = []
    for d in days:
        row = []
        for m in machine_codes:
            items = sla[d][m]
            lot_flags = [all(v) for v in lots[d][m].values()]
            margin = median([x[1] for x in items])
            row.append([len(items), sum(x[0] for x in items), len(lot_flags), sum(lot_flags),
                        None if margin is None else round(margin)])
        out_sla.append(row)

    out_requests = []
    for d in days:
        row = []
        for area in REQUEST_TYPES:
            items = [r for r in week["requests"] if r[1] == area and int(r[0] // DAY) == d]
            hours = median([(r[3] - r[0]) / 60 for r in items])
            row.append([len(items), sum(r[4] for r in items),
                        None if hours is None else round(hours, 2)])
        out_requests.append(row)

    out_otif = []
    for d in days:
        per_customer = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
        for minute, customer, on_time, full, plan, sent in week["deliveries"]:
            if int(minute // DAY) != d:
                continue
            row = per_customer[customer]
            row[0] += 1
            row[1] += on_time
            row[2] += full
            row[3] += on_time and full
            row[4] += plan
            row[5] += sent
        out_otif.append([[c] + v for c, v in sorted(per_customer.items())])
    return {"sla": out_sla, "requests": out_requests, "otif": out_otif}


# ---------------------------------------------------------------------------

def main() -> None:
    live = simulate_week(SEED)
    plant = live["plant"]
    material_machines = [m["code"] for m in plant
                         if m["area"] in MATERIAL_OF_AREA and not m.get("out_of_service")]
    store = warehouse(live["units"])

    history = []
    for weeks_ago in range(1, HISTORY_WEEKS + 1):
        week = simulate_week(SEED + weeks_ago, weeks_ago)
        history.append(daily_totals(week, material_machines))

    skus = sorted({u[2] for u in live["units"]})
    data = {
        "about": "Planta demo, a fictional biscuit plant. Generated by simulator/plant_demo.py.",
        "seed": SEED,
        "week_minutes": WEEK,
        "line_start": LINE_START,
        "sanitation_start": SANITATION,
        "areas": AREAS,
        "pulse_minutes": {area: s["pulse"] for area, s in STAGES.items()},
        "reasons": REASONS,
        "products": PRODUCTS,
        "machines": plant,
        "lots": live["lots"],
        "timelines": live["timelines"],
        "materials": {
            "rules": {"before_start": BEFORE_START, "after_previous": AFTER_PREVIOUS,
                      "request_limit": REQUEST_LIMIT, "request_full": REQUEST_FULL,
                      "target": 0.95, "in_full": IN_FULL},
            "area_material": MATERIAL_OF_AREA,
            "piece_kg": PIECE_KG,
            "offsets": {area: s["offset"] for area, s in STAGES.items()},
            "skus": {s: sku_name(s) for s in skus},
            "sku_material": {s: sku_material(s) for s in skus},
            "ingredients": [i["id"] for i in INGREDIENTS],
            "units": live["units"],
            "requests": live["requests"],
            "request_types": REQUEST_TYPES,
        },
        "customers": [{"es": c["es"], "en": c["en"]} for c in CUSTOMERS],
        "deliveries": live["deliveries"],
        "warehouse": store,
        "history": {"machines": material_machines,
                    "request_areas": list(REQUEST_TYPES),
                    "weeks": history},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")

    timelines = live["timelines"]
    stops = sum(1 for tl in timelines.values() for s in tl if s[1] == "S")
    units = live["units"]
    on_time = sum(u[7] for u in units) / len(units)
    print(f"{OUT.name}: {OUT.stat().st_size / 1024:.0f} KB, {len(live['lots'])} lots, "
          f"{stops} unplanned stops, {len(units)} pieces sent ({on_time:.1%} on time)")
    print(f"  {'area':<13} {'running':>8} {'unplanned':>10} {'changeover':>11} {'waiting':>8}")
    for area in AREAS:
        shares = [time_shares(timelines[m["code"]]) for m in plant
                  if m["area"] == area["key"] and not m.get("out_of_service")]
        mean = {k: sum(s.get(k, 0) for s in shares) / len(shares) for k in "RSCI"}
        print(f"  {area['title']['en']:<13} {mean['R']:>8.1%} {mean['S']:>10.1%} "
              f"{mean['C']:>11.1%} {mean['I']:>8.1%}")
    used = sum(1 for n in store["start"] if n > 0)
    print(f"  warehouse: {used} of {len(store['cells'])} positions in use on Monday 00:00, "
          f"{len(store['moves'])} movements in the week")


if __name__ == "__main__":
    main()
