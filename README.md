# Planta demo · live plant-floor dashboards

Three live dashboards for a **simulated biscuit factory**: the plant moves with your clock, machines stop and
restart, lots start and finish, and the warehouse runs late or on time. All the data is invented by the
simulator in this repository.

**Live demo:** https://mhgm1141.github.io/portafolio-tableros/ · Every page has an **ES / EN** switch.
*[Versión en español más abajo](#español).*

| Dashboard | The question it answers | Demo |
|---|---|---|
| **Plant status** | Is every machine producing right now? If not, why, and for how long? | [plant-status](https://mhgm1141.github.io/portafolio-tableros/plant-status/) |
| **Production queue** | What runs next on each machine, and has the warehouse sent its material yet? | [production-queue](https://mhgm1141.github.io/portafolio-tableros/production-queue/) |
| **Warehouse service** | Does the warehouse deliver on time to the lines and to customers? Where is the stock? | [warehouse-service](https://mhgm1141.github.io/portafolio-tableros/warehouse-service/) |

![Plant status](docs/img/plant-status.png)
![Production queue](docs/img/production-queue.png)
![Warehouse service level](docs/img/warehouse-service.png)
![Warehouse map](docs/img/warehouse-map.png)

## How it works

```
simulator/plant_demo.py ──► data/events.json ──► shared/plant.js ──► dashboard pages
(one simulated week)        (~310 KB)             replays the week against your clock
```

There is no server and no database. The simulator writes one week of the plant, minute by
minute, and each page turns the current time into a minute of that week. Nothing is random in the browser,
so two visitors at the same moment see the same plant, and a reload carries on where it was.

The pages are plain HTML, CSS and JavaScript with no libraries, so GitHub Pages serves them as they are.

## The simulation

`simulator/plant_demo.py` is a discrete-event simulation with a fixed seed: it writes the same file every time.

- **Plant.** 3 production lines and 16 machines in 4 stages: mixing, forming, baking and packaging (two
  flow-wrappers per line). One oven is out of service all week.
- **Lots.** Each line runs a sequence of lots. Run times are lognormal (median 5 h). The scheduler prefers
  sequences that keep allergens together, because dropping an allergen forces a full cleandown.
- **Unplanned stops.** A Poisson process per area while the machine runs, with lognormal durations:

  | Area | Stops per running hour | Median stop | Typical reasons |
  |---|---|---|---|
  | Mixing | 0.06 | 18 min | motor overload, ingredient shortage |
  | Forming | 0.10 | 10 min | dough sticking, cutter jam |
  | Baking | 0.03 | 35 min | burner fault, temperature out of range |
  | Packaging | 0.80 | 4 min | film jam, seal temperature, print mark |

  One week gives 77 lots and about 680 unplanned stops. Packaging loses 5.4 % of its time to them, baking 2.5 %.
- **Changeovers.** Lognormal: about 30 min for a product change and 90 min for an allergen cleandown.
- **Weekly sanitation.** Sunday 22:00 to Monday 06:00. The week wraps with every machine stopped, so there is
  no seam when it repeats.
- **Warehouse.** Every lot needs pieces at every stage: pallets of ingredients for the mixers, sacks of
  topping for the formers, drums of spray oil for the ovens and film reels for the flow-wrappers. Each piece
  has four moments (reserved, dispatched, received, consumed). A dispatch is on time under these service rules: the first piece 30 min before
  the scheduled start, each next one within 20 min of the previous piece being mounted. Suppliers deliver at
  07:00 from Monday to Saturday and top every item up to a few days of cover (order-up-to). The racks are
  replayed movement by movement.
- **History.** 25 earlier weeks are simulated with other seeds and kept as daily totals. The on-time rate
  improves by about 0.6 points a week, so the trend charts tell a six-month improvement story. From the oldest
  week to the last full one, service level goes from 76 % to 91 % and dispatch OTIF from 67 % to 92 %
  (about 100 deliveries a week, so a single week can land a few points off the trend).

## Design decisions

- **One question per screen.** Colour is state, and a fourth, neutral colour keeps "not due yet" from reading
  like an alarm. In the production queue a lot is green when the warehouse has sent 90 % or more of its reserved
  material, amber from 50 % and red below that.
- **One header for all three.** Theme, language and clock come from `shared/`, and the visitor's choices carry
  over from page to page.
- **Accessibility.** All text is escaped before it reaches the page. The pages respect reduced-motion settings.
  Every page has light and night themes; the two machine dashboards add a colour-blind palette (blue, orange,
  magenta), and in the production queue it also puts a symbol on each coloured material count.
- **Plant-floor readability.** Large order codes, equal card heights and long names that slide on hover.
  Refreshes never move the screen: only clicks, and machines that change state, animate.

## Run it locally

```bash
python serve.py                    # http://127.0.0.1:8770/  (Python 3.10+, standard library only)
python simulator/plant_demo.py     # regenerate data/events.json
```

The pages read `data/events.json`, which browsers block from `file://`; that is why the local server exists.

## Layout

```
index.html               landing page
plant-status/            dashboard 1
production-queue/        dashboard 2
warehouse-service/       dashboard 3
shared/i18n.js           ES / EN switch
shared/header.css, .js   header layout, theme and clock shared by the dashboards
shared/plant.js          replays the simulated week against the clock
shared/materials.js      lots, pieces, queues and rack stock at a given minute
simulator/plant_demo.py  the simulation
data/events.json         its output
serve.py                 local server on 127.0.0.1
```

---

## Español

Tres tableros en vivo sobre una **fábrica de galletas simulada**: la planta avanza con tu reloj, las máquinas
paran y arrancan, los lotes empiezan y terminan, y el almacén cumple o se atrasa. Todos los datos los inventa
el simulador de este repositorio.

**Demo en vivo:** https://mhgm1141.github.io/portafolio-tableros/ · Cada página tiene un botón **ES / EN**.

| Tablero | La pregunta que responde |
|---|---|
| **Estado de planta** | ¿Está produciendo cada máquina ahora mismo? Y si no, ¿por qué y desde hace cuánto? |
| **Programación** | ¿Qué le toca después a cada máquina, y ya le envió el almacén su material? |
| **Control de almacén** | ¿Cumple el almacén a tiempo con las líneas y con los clientes? ¿Dónde está el stock? |

**Cómo funciona.** No hay servidor ni base de datos: un simulador en Python genera una semana de la planta
(`data/events.json`) y cada página la reproduce según la hora de tu equipo. Las páginas son HTML, CSS y
JavaScript sin librerías.

**El simulador** (`simulator/plant_demo.py`) es una simulación de eventos discretos con semilla fija:
- 3 líneas y 16 máquinas en 4 etapas: mezclado, moldeado, horneado y envasado.
- Paradas no planificadas como proceso de Poisson por área, con duraciones lognormales.
- Cambios de producto y limpiezas por alérgeno.
- Limpieza sanitaria semanal de domingo 22:00 a lunes 06:00.
- Despachos del almacén medidos con estas reglas de servicio: la primera pieza, 30 min antes del
  inicio programado; las siguientes, hasta 20 min después de montar la anterior.
- Reposición de lunes a sábado a las 07:00, hasta unos días de cobertura.
- 25 semanas de historial: de la semana más antigua a la última completa, el SLA sube de 76 % a 91 % y el
  OTIF de despacho de 67 % a 92 %.

**Para ejecutarlo en local:**
- `python serve.py` abre `http://127.0.0.1:8770/`.
- `python simulator/plant_demo.py` regenera los datos.
