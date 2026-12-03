/* Materials and warehouse, read at a minute of the simulated week.
 *
 * Needs Plant (shared/plant.js) to be loaded first. Every piece the warehouse
 * sends has four moments: reserved, dispatched, received at the machine and
 * consumed. Counting how many of them are already in the past gives the state
 * of any lot at any minute.
 */
const Materials = (() => {
  let byLot = null;        // "MACHINE|lot" -> units
  let lotsByLine = null;   // line -> lots in planned order
  let moves = null;        // warehouse movements, by minute
  let cellCount = null;    // pieces per rack position at `cellMinute`
  let cellMinute = null;
  let receiving = 0;
  let cursor = 0;          // next move to apply

  const U = { machine: 0, lot: 1, sku: 2, reserved: 3, dispatched: 4, received: 5, consumed: 6, ok: 7, kg: 8 };

  function index() {
    if (byLot) return;
    const data = Plant.data;
    byLot = {};
    for (const u of data.materials.units) {
      (byLot[u[U.machine] + "|" + u[U.lot]] ||= []).push(u);
    }
    lotsByLine = {};
    for (const lot of [...data.lots].sort((a, b) => a.plan_start - b.plan_start)) {
      (lotsByLine[lot.line] ||= []).push(lot);
    }
    moves = data.warehouse.moves;
  }

  /* Minutes before the dispatch limit during which a lot with nothing sent is
   * still fine: earlier than that it is "not due yet", not red. */
  const DUE_WINDOW = 240;

  /* Pieces of one lot on one machine, counted at minute m.
   * `shift` is -week for lots of next week, so they are read a week earlier;
   * `planned` is the lot's programmed start on this machine (current week). */
  function lotState(code, lot, m, shift = 0, planned = null) {
    index();
    const units = byLot[code + "|" + lot] || [];
    const at = m + shift;
    const count = field => units.filter(u => u[field] <= at).length;
    const state = {
      required: units.length,
      reserved: count(U.reserved),
      sent: count(U.dispatched),
      received: count(U.received),
      consumed: count(U.consumed),
      kg: units.reduce((s, u) => s + u[U.kg], 0),
    };
    state.inTransit = state.sent - state.received;
    state.missing = state.reserved < state.required;            // the "+": still to reserve
    state.pct = state.reserved ? Math.round(100 * state.sent / state.reserved) : null;
    const limit = planned == null ? null : planned - Plant.data.materials.rules.before_start;
    // Still outside its dispatch window: neutral, whatever has been sent early.
    state.notDue = limit != null && limit - DUE_WINDOW > m && state.pct !== 100;
    state.colour = state.reserved === 0 || state.notDue ? "to-reserve"
      : state.pct >= 90 ? "green" : state.pct >= 50 ? "amber" : "red";
    return state;
  }

  /* The lot running now and the next ones on this machine's line. */
  function queue(machineState, m, depth = 4) {
    index();
    const data = Plant.data;
    const week = data.week_minutes;
    const offset = data.materials.offsets[machineState.area] ?? 0;
    const lots = lotsByLine[machineState.line] || [];
    const code = machineState.code;

    let current = null;
    if (machineState.lot) current = lots.find(l => l.n === machineState.lot.n) || null;

    // Lots not started yet on this machine, in planned order; then next week's.
    const started = l => {
      const s = Plant.lotStartOf(code, l.n);
      return s != null && s <= m;
    };
    let pending = lots.filter(l => !started(l) && (!current || l.plan_start > current.plan_start));
    const next = pending.map(l => ({ lot: l, shift: 0 }))
      .concat(lots.map(l => ({ lot: l, shift: -week })));
    const horizon = m + 2 * 1440;
    const inHorizon = next.filter(x => x.lot.plan_start + offset - x.shift <= horizon).length;

    const plannedStart = x => x.lot.plan_start + offset - x.shift;
    return {
      current: current ? { lot: current, shift: 0, planned: current.plan_start + offset } : null,
      next: next.slice(0, depth).map(x => ({ ...x, planned: plannedStart(x) })),
      total: inHorizon,
    };
  }

  /* Pieces per rack position at minute m. Moves are replayed forward, and
   * from the start of the week again when time goes back. */
  function stockAt(m) {
    index();
    const w = Plant.data.warehouse;
    if (cellCount === null || m < cellMinute) {
      cellCount = w.start.slice();
      cellMinute = -Infinity;
      receiving = 0;
      cursor = 0;
    }
    while (cursor < moves.length && moves[cursor][0] <= m) {
      const [, cell, delta] = moves[cursor++];
      if (cell >= 0) cellCount[cell] += delta; else receiving += delta;
    }
    cellMinute = m;
    return { counts: cellCount, receiving };
  }

  /* Ingredient stock, per place, against what the queue still needs (kg). */
  function kardex(snapshot) {
    index();
    const data = Plant.data;
    const m = snapshot.minute;
    const kg = data.materials.piece_kg.ingredient;
    const { counts } = stockAt(m);
    const mixers = snapshot.areas.find(a => a.key === "MIXING").machines;
    const rows = {};
    const row = sku => (rows[sku] ||= { sku, racks: 0, machines: {}, need: 0 });

    data.warehouse.cells.forEach((cell, i) => {
      const sku = cell[3];
      if (sku && data.materials.ingredients.includes(sku) && counts[i] > 0) row(sku).racks += counts[i] * kg;
    });

    for (const mixer of mixers) {
      const q = queue(mixer, m, 50);
      const lots = (q.current ? [q.current] : []).concat(q.next.filter(x => x.planned <= m + 2 * 1440));
      for (const x of lots) {
        for (const u of byLot[mixer.code + "|" + x.lot.n] || []) {
          const at = m + x.shift;
          const r = row(u[U.sku]);
          if (u[U.received] <= at && u[U.consumed] > at) {
            r.machines[mixer.code] = (r.machines[mixer.code] || 0) + u[U.kg];
          }
          if (u[U.dispatched] > at) r.need += u[U.kg];
        }
      }
    }
    return Object.values(rows).map(r => {
      const atMachines = Object.values(r.machines).reduce((s, v) => s + v, 0);
      return { ...r, total: r.racks + atMachines, alert: r.need > r.racks };
    });
  }

  return { lotState, queue, stockAt, kardex, U };
})();
