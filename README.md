# Planta demo · live plant-floor dashboards

> English · [Versión en español](README.es.md)

![HTML CSS JS](https://img.shields.io/badge/HTML_·_CSS_·_JS-no_libraries-F7DF1E)
![Python](https://img.shields.io/badge/Simulation-Python-blue)
[![Live demo](https://img.shields.io/badge/Live_demo-GitHub_Pages-222)](https://mhgm1141.github.io/tableros-planta/)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

**Three live dashboards for a simulated biscuit factory** — the plant moves with your clock: machines stop
and restart, lots start and finish, and the warehouse delivers on time or late. All the data is invented by
the discrete-event simulator in this repository.

**Live demo → [mhgm1141.github.io/tableros-planta](https://mhgm1141.github.io/tableros-planta/)** · ES / EN switch on every page

---

## Business problem

A plant needs three answers at a glance, each on its own screen:

| Dashboard | The question it answers | Demo |
|---|---|---|
| **Plant status** | Is every machine producing right now? If not, why, and for how long? | [plant-status](https://mhgm1141.github.io/tableros-planta/plant-status/) |
| **Production queue** | What runs next on each machine, and has the warehouse sent its material yet? | [production-queue](https://mhgm1141.github.io/tableros-planta/production-queue/) |
| **Warehouse service** | Does the warehouse deliver on time to the lines and to customers? Where is the stock? | [warehouse-service](https://mhgm1141.github.io/tableros-planta/warehouse-service/) |

![Plant status](docs/img/plant-status.png)
![Production queue](docs/img/production-queue.png)
![Warehouse service level](docs/img/warehouse-service.png)
![Warehouse map](docs/img/warehouse-map.png)

---

## The simulated week in numbers

| Figure | Value |
|---|---|
| Plant | 3 lines, 16 machines in 4 stages |
| Lots | 77 a week |
| Unplanned stops | about 680 a week; packaging loses 5.4 % of its time to them, baking 2.5 % |
| Warehouse service level | 76 % → 91 % from the oldest week to the last full one |
| Dispatch OTIF | 67 % → 92 % (about 100 deliveries a week, so one week can land a few points off the trend) |

---

## How it works

```
simulator/plant_demo.py ──► data/events.json ──► shared/plant.js ──► dashboard pages
(one simulated week)        (~310 KB)             replays the week against your clock
```

There is no server and no database. The simulator writes one week of the plant, minute by minute, and each
page turns the current time into a minute of that week. Nothing is random in the browser, so two visitors at
the same moment see the same plant, and a reload carries on where it was.

---

## Methodology

`simulator/plant_demo.py` is a discrete-event simulation with a fixed seed: it writes the same file every time.

1. **Plant** — 3 production lines and 16 machines in 4 stages: mixing, forming, baking and packaging (two
   flow-wrappers per line). One oven is out of service all week.
2. **Lots** — each line runs a sequence of lots with lognormal run times (median 5 h). The scheduler keeps
   allergens together, because dropping an allergen forces a full cleandown.
3. **Unplanned stops** — a Poisson process per area while the machine runs, with lognormal durations:

   | Area | Stops per running hour | Median stop | Typical reasons |
   |---|:---:|:---:|---|
   | Mixing | 0.06 | 18 min | motor overload, ingredient shortage |
   | Forming | 0.10 | 10 min | dough sticking, cutter jam |
   | Baking | 0.03 | 35 min | burner fault, temperature out of range |
   | Packaging | 0.80 | 4 min | film jam, seal temperature, print mark |

4. **Changeovers** — lognormal: about 30 min for a product change and 90 min for an allergen cleandown.
5. **Weekly sanitation** — Sunday 22:00 to Monday 06:00. The week wraps with every machine stopped, so there
   is no seam when it repeats.
6. **Warehouse** — every lot needs pieces at every stage: pallets of ingredients for the mixers, sacks of
   topping for the formers, drums of spray oil for the ovens and film reels for the flow-wrappers. Each piece
   has four moments (reserved, dispatched, received, consumed). A dispatch is on time when the first piece
   arrives 30 min before the scheduled start and each next one within 20 min of the previous piece being
   mounted. Suppliers deliver at 07:00 from Monday to Saturday and top every item up to a few days of cover.
7. **History** — 25 earlier weeks, simulated with other seeds and kept as daily totals. The on-time rate
   improves by about 0.6 points a week, so the trend charts show six months of improvement.

---

## Design decisions

- **One question per screen.** Colour is state, and a fourth, neutral colour keeps "not due yet" from reading
  like an alarm. In the production queue a lot is green when the warehouse has sent 90 % or more of its
  reserved material, amber from 50 % and red below that.
- **One header for all three.** Theme, language and clock come from `shared/`, and the visitor's choices carry
  over from page to page.
- **Accessibility.** All text is escaped before it reaches the page, and the pages respect reduced-motion
  settings. Every page has light and night themes; the two machine dashboards add a colour-blind palette
  (blue, orange, magenta) with a symbol on each coloured material count.
- **Plant-floor readability.** Large order codes, equal card heights and long names that slide on hover.
  Refreshes never move the screen: only clicks, and machines that change state, animate.

---

## Project structure

```
tableros-planta/
├── index.html               # Landing page
├── plant-status/            # Dashboard 1
├── production-queue/        # Dashboard 2
├── warehouse-service/       # Dashboard 3
├── shared/
│   ├── plant.js             # Replays the simulated week against the clock
│   ├── materials.js         # Lots, pieces, queues and rack stock at a given minute
│   ├── header.css, .js      # Header, theme and clock shared by the dashboards
│   └── i18n.js              # ES / EN switch
├── simulator/plant_demo.py  # The simulation
├── data/events.json         # Its output
├── docs/img/                # Screenshots
└── serve.py                 # Local server on 127.0.0.1
```

---

## Setup / Reproduce

```bash
python serve.py                    # http://127.0.0.1:8770/  (Python 3.10+, standard library only)
python simulator/plant_demo.py     # regenerate data/events.json
```

The pages read `data/events.json`, which browsers block from `file://`; that is why the local server exists.

---

## Tech stack

**HTML, CSS and JavaScript** with no libraries · **Python** (discrete-event simulation, standard library) ·
GitHub Pages.

---

## Next steps

- OEE by machine (availability × performance × quality) on the plant-status screen.
- Daily totals exported as CSV for a Power BI report.
- A shift view: the same three screens filtered to the current shift.

---

## 👤 Author

**Manuel Humberto Gutierrez Moreno** — Industrial Engineer · Business Control & Data Analytics
[LinkedIn](https://linkedin.com/in/gutierrezmh/) · [GitHub](https://github.com/mhgm1141)
