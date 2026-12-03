/* Replays the simulated week in data/events.json against the clock.
 *
 * The simulator (simulator/plant_demo.py) writes one week of timelines, one per
 * machine, in minutes from Monday 00:00. Here the visitor's current time is
 * turned into a minute of that week and each machine is read at that minute.
 * Nothing is random on this side: two visitors at the same moment see the same
 * plant, and a reload carries on where it was.
 */
const Plant = (() => {
  let data = null;
  const lotStart = {};     // machine code -> {lot number: minute the lot started there}
  const lastRunEnd = {};   // machine code -> minute its last run of the week ended

  /* What each segment kind means on screen, and the colour family it gets. */
  const STATUS = {
    R: "RUNNING", S: "DOWN", C: "CHANGEOVER", W: "CLEANING", X: "OUT_OF_SERVICE",
  };
  const TONE = {
    RUNNING: "run", CHANGEOVER: "plan", CLEANING: "plan", WAITING: "plan",
    DOWN: "down", NO_ORDER: "down", OUT_OF_SERVICE: "off",
  };
  /* Past these minutes a stop stops being routine and turns red. */
  const LONG = { DOWN: 60, CHANGEOVER: 150 };

  async function load(url = "../data/events.json") {
    const response = await fetch(url, { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    data = await response.json();
    data.productById = Object.fromEntries(data.products.map(p => [p.id, p]));
    data.lotByNumber = Object.fromEntries(data.lots.map(l => [l.n, l]));
    for (const [code, timeline] of Object.entries(data.timelines)) {
      const starts = {};
      let end = null;
      timeline.forEach((seg, i) => {
        if (seg[1] !== "R") return;
        if (!(seg[3] in starts)) starts[seg[3]] = seg[0];
        end = i + 1 < timeline.length ? timeline[i + 1][0] : data.week_minutes;
      });
      lotStart[code] = starts;
      lastRunEnd[code] = end;
    }
    return data;
  }

  /* Monday 00:00 is minute 0; Sunday 23:59 is minute 10079. */
  function minuteOfWeek(date) {
    const day = (date.getDay() + 6) % 7;
    return day * 1440 + date.getHours() * 60 + date.getMinutes()
      + date.getSeconds() / 60 + date.getMilliseconds() / 60000;
  }

  /* Index of the segment in force at minute m (binary search on start). */
  function segmentAt(timeline, m) {
    let lo = 0, hi = timeline.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (timeline[mid][0] <= m) lo = mid; else hi = mid - 1;
    }
    return lo;
  }

  /* Minutes since the machine last logged output. Running machines log every
   * `period` minutes from the start of their lot; stopped ones keep the time of
   * their last record. */
  function lastOutput(code, timeline, i, m, period) {
    const seg = timeline[i];
    if (seg[1] === "R") return (m - lotStart[code][seg[3]]) % period;
    for (let j = i - 1; j >= 0; j--) {
      if (timeline[j][1] !== "R") continue;
      const end = timeline[j + 1][0];
      return (m - end) + ((end - lotStart[code][timeline[j][3]]) % period);
    }
    const end = lastRunEnd[code];
    return end == null ? null : m + (data.week_minutes - end);
  }

  function machineAt(machine, m) {
    const timeline = data.timelines[machine.code];
    const i = segmentAt(timeline, m);
    const [start, kind, reason, lot] = timeline[i];

    let status = STATUS[kind];
    if (kind === "I") status = reason === "NO_ORDER" ? "NO_ORDER" : "WAITING";
    const since = m - start;
    const long = since >= (LONG[status] ?? Infinity);

    const state = {
      code: machine.code,
      area: machine.area,
      line: machine.line,
      alias: machine.alias,
      status,
      tone: long ? "down" : TONE[status],
      long,
      reason: reason || null,
      reasonText: data.reasons[reason] || null,
      since,
      lastOutput: kind === "X" ? null
        : lastOutput(machine.code, timeline, i, m, data.pulse_minutes[machine.area]),
      lot: null,
    };
    if (lot) {
      const info = data.lotByNumber[lot];
      state.lot = {
        n: lot,
        product: data.productById[info.product],
        runningFor: m - lotStart[machine.code][lot],
      };
    }
    return state;
  }

  /* The whole plant at one moment, grouped by area in flow order. */
  function snapshot(date = new Date()) {
    const m = minuteOfWeek(date);
    const areas = data.areas.map(area => {
      const machines = data.machines
        .filter(x => x.area === area.key)
        .map(x => machineAt(x, m));
      return {
        key: area.key,
        title: area.title,
        machines,
        running: machines.filter(x => x.status === "RUNNING").length,
        total: machines.length,
      };
    });
    return { date, minute: m, areas };
  }

  return {
    load, snapshot, minuteOfWeek, segmentAt,
    get data() { return data; },
    lotStartOf: (code, lot) => lotStart[code]?.[lot],
  };
})();
