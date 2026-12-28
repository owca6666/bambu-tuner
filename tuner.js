// Tuning engine: pure functions, no page access. Used by index.html, tested by test.html.
window.Tuner = (() => {
  const D = window.PROFILES;
  const unpack = (row, keys) => {
    const o = { n: row[0] };
    keys.forEach((k, i) => { const v = D.V[row[i + 1]]; if (v !== null) o[k] = v; });
    return o;
  };
  const proc = i => unpack(D.P[i], D.pk), fil = i => unpack(D.F[i], D.fk);
  const byName = (rows, n) => rows.findIndex(r => r[0] === n);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const num = v => { const n = parseFloat(v); return Number.isFinite(n) ? n : null; };
  const list = v => Array.isArray(v) ? v : [v];
  // value for one nozzle slot; short lists fall back to their first entry
  const at = (v, i) => { const l = list(v); return l[i] === undefined ? l[0] : l[i]; };

  // Lay a user preset's own values over its stock parent ("nil" = not overridden)
  function overlay(stock, delta) {
    if (!delta) return stock;
    const o = { ...stock };
    for (const k in delta) {
      if (k === 'n' || !(k in stock)) continue;
      o[k] = Array.isArray(delta[k]) ? delta[k].map((v, i) => v === 'nil' ? at(stock[k], i) : v) : delta[k];
    }
    return o;
  }

  // Hotend slots a process profile covers, e.g. X2D: direct drive x3, bowden x3
  function slots(p) {
    const v = list(p.print_extruder_variant || 'Direct Drive Standard'), id = list(p.print_extruder_id || '1');
    const two = new Set(id).size > 1;
    return v.map((name, i) => ({ i, variant: name, label: name.replace('Direct Drive', 'Direct drive') + (two ? ' (extruder ' + id[i] + ')' : '') }));
  }
  const filSlot = (f, variant) => Math.max(0, list(f.filament_extruder_variant || '').indexOf(variant));

  // Cross-section of an extruded line: a rectangle with round ends
  const area = (w, h) => h * (w - h * (1 - Math.PI / 4));

  const FEATURES = [
    { k: 'outer_wall_speed', name: 'Outer wall', w: 'outer_wall_line_width', a: 'outer_wall_acceleration', f: [.45, .8, 1.25] },
    { k: 'inner_wall_speed', name: 'Inner wall', w: 'inner_wall_line_width', a: 'inner_wall_acceleration', f: [.6, 1, Infinity] },
    { k: 'top_surface_speed', name: 'Top surface', w: 'top_surface_line_width', a: 'top_surface_acceleration', f: [.5, .75, 1.1] },
    { k: 'internal_solid_infill_speed', name: 'Solid infill', w: 'internal_solid_infill_line_width', a: null, f: [.7, 1, Infinity] },
    { k: 'sparse_infill_speed', name: 'Sparse infill', w: 'sparse_infill_line_width', a: null, f: [.8, 1.05, Infinity] },
  ];
  const OTHER = [
    ['gap_infill_speed', [.5, .8, 1], 5], ['initial_layer_speed', [.7, 1, 1.1], 5], ['initial_layer_infill_speed', [.7, 1, 1.1], 5],
    ['default_acceleration', [.6, 1, 1], 100], ['outer_wall_acceleration', [.4, .7, 1.4], 100], ['top_surface_acceleration', [.5, .8, 1.2], 100],
  ];
  // goal 0 = quality, .5 = balanced, 1 = speed. An infinite end means "as fast as the filament melts".
  function curve(f, t, stock, cap) {
    const p = f.map(x => Math.min(x * stock, cap));
    return t < .5 ? p[0] + (p[1] - p[0]) * t * 2 : p[1] + (p[2] - p[1]) * (t - .5) * 2;
  }

  const SYMPTOMS = [
    ['ringing', 'Ghosting or ripples after corners'], ['vfa', 'Fine vertical lines on flat walls'], ['banding', 'Shiny and dull patches'],
    ['top', 'Rough or gappy top surface'], ['gaps', 'Gaps between walls and infill'], ['weak', 'Layers split apart'],
    ['under', 'Thin, rough or missing extrusion'], ['string', 'Stringing or hairs'], ['seam', 'Bulging seam'],
    ['overhang', 'Drooping overhangs'], ['warp', 'Corners lifting'], ['foot', 'First layer squashed outward'],
  ];

  // Read the calibration answers. Anything blank stays null and stock is used.
  function readTests(c, filament, s) {
    const g = k => num(c[k]), r = {};
    r.temp = g('temp');
    const m1 = g('flow1'), m2 = g('flow2'), ratio = num(at(filament.filament_flow_ratio, s));
    r.ratio = m1 === null && m2 === null ? null : +(ratio * (1 + (m1 || 0) / 100) * (1 + (m2 || 0) / 100)).toFixed(4);
    const h = g('mvsH'), st = g('mvsStart'), sp = g('mvsStep');
    r.rawFlow = h === null || st === null || sp === null ? null : st + h * sp;
    r.flow = r.rawFlow === null ? null : +(r.rawFlow * (1 - (g('margin') ?? 10) / 100)).toFixed(1);
    r.vfa = g('vfa'); r.retract = g('retract');
    const kh = g('kH'); r.k = kh === null ? null : +(Math.floor(kh) * (g('kStep') ?? .002)).toFixed(4);
    const x = g('cubeX'), y = g('cubeY'), n = g('cubeN') ?? 20, hole = g('hole'), hn = g('holeN') ?? 10;
    r.contour = x === null || y === null ? null : +((n - (x + y) / 2) / 2).toFixed(3);
    r.skew = x === null || y === null ? 0 : Math.abs(x - y);
    r.hole = hole === null ? null : +((hn - hole) / 2).toFixed(3);
    return r;
  }

  function tune({ stock, base, filament, machine, slot, goal, tests = {}, symptoms = [], infill = null }) {
    const variant = slots(stock)[slot]?.variant, fs = filSlot(filament, variant), has = k => symptoms.includes(k);
    const T = readTests(tests, filament, fs), notes = [], P = {}, F = {}, why = {};
    const set = (o, k, v, reason) => { o[k] = v; why[k] = reason; };
    const S = k => num(at(stock[k], slot)), B = k => num(at(base[k], slot));
    const goalWord = goal < .34 ? 'Quality goal' : goal > .66 ? 'Speed goal' : 'Balanced goal';

    // Filament
    const stockFlow = num(at(filament.filament_max_volumetric_speed, fs));
    let flow = T.flow ?? stockFlow, flowWhy = 'Your flow test, less margin';
    if (has('weak') || has('under')) { flow = +(flow * .85).toFixed(1); flowWhy = '15% lower for better melting'; }
    if (flow !== stockFlow) set(F, 'filament_max_volumetric_speed', flow, flowWhy);
    const st = num(at(filament.nozzle_temperature, fs));
    const lo = num(at(filament.nozzle_temperature_range_low, 0)) ?? 170, hi = num(at(filament.nozzle_temperature_range_high, 0)) ?? 320;
    const push = (has('weak') || has('under') ? 5 : 0) - (has('string') ? 5 : 0);
    const temp = clamp((T.temp ?? st) + push, lo, hi);
    if (T.temp !== null && (T.temp < lo || T.temp > hi)) notes.push(`${T.temp} °C is outside this filament's ${lo} to ${hi} °C range, so it was held at ${temp} °C.`);
    if (temp !== st) {
      set(F, 'nozzle_temperature', temp, push > 0 ? 'Hotter, for layer bonding' : push < 0 ? 'Cooler, to cut stringing' : 'Your temperature tower');
      const first = num(at(filament.nozzle_temperature_initial_layer, fs));
      set(F, 'nozzle_temperature_initial_layer', clamp(temp + (first - st), lo, hi), 'Moves with the nozzle temperature');
    }
    if (has('string')) notes.push('Dry the filament before changing anything else for stringing. Damp filament is the usual cause. Then print the retraction tower.');
    if (T.retract !== null) set(F, 'filament_retraction_length', T.retract, 'Your retraction tower');
    if (T.ratio !== null) set(F, 'filament_flow_ratio', T.ratio, 'Your flow rate blocks');

    // Speeds, anchored to the stock preset so tuning twice never compounds
    const h = num(at(base.layer_height, 0)), lines = [];
    const K = {};
    for (const f of FEATURES) {
      const w = num(at(base[f.w], 0)) || num(base.line_width) || .42, cap = flow / area(w, h), ref = S(f.k);
      let v = curve(f.f, goal, ref, cap), reason = goalWord;
      if (f.k === 'outer_wall_speed') {
        if (T.vfa !== null && v > T.vfa) { v = T.vfa; reason = 'Fastest clean speed in your VFA test'; }
        if (has('vfa') && T.vfa === null) { v *= .7; reason = 'Slower, to reduce vertical lines'; }
        if (has('seam')) { v *= .85; reason = 'Slower, for a flatter seam'; }
      }
      if (f.k === 'top_surface_speed' && has('top')) { v *= .6; reason = 'Slower, for a smoother top'; }
      if (f.k === 'inner_wall_speed' && has('banding')) {
        const max = K.outer_wall_speed * 1.3;
        if (v > max) { v = max; reason = 'Closer to outer wall speed, for even gloss'; }
      }
      if (v >= cap - 5) reason = `Flow limit, ${flow} mm³/s`;
      v = Math.max(5, Math.floor(Math.min(v, cap) / 5) * 5);
      K[f.k] = v; set(P, f.k, v, reason);
      lines.push({ ...f, w, cap, tuned: v, before: B(f.k) });
    }
    for (const [k, f, step] of OTHER) {
      const ref = S(k); if (!ref) continue;
      let v = curve(f, goal, ref, k.includes('acceleration') ? machine.accel : Infinity), reason = goalWord;
      if (has('ringing') && k === 'outer_wall_acceleration') { v *= .6; reason = 'Gentler corners, to stop ghosting'; }
      if (has('ringing') && k === 'default_acceleration') { v *= .75; reason = 'Gentler corners, to stop ghosting'; }
      set(P, k, Math.max(step, Math.round(v / step) * step), reason);
    }
    if (P.outer_wall_acceleration > P.default_acceleration) P.outer_wall_acceleration = P.default_acceleration;
    if (has('overhang')) for (const k of ['overhang_2_4_speed', 'overhang_3_4_speed', 'overhang_4_4_speed'])
      if (S(k)) set(P, k, Math.max(5, Math.round(S(k) * .6)), 'Slower, so overhangs set in time');
    if (has('top')) set(P, 'top_shell_layers', Math.min(7, Math.max(5, B('top_shell_layers') + 1)), 'More layers to bridge the infill');
    if (has('gaps')) set(P, 'infill_wall_overlap', Math.min(35, B('infill_wall_overlap') + 10) + '%', 'More overlap to close gaps');
    if (has('seam')) set(P, 'seam_position', 'back', 'Keeps the seam on the back face');
    if (has('warp')) { set(P, 'brim_type', 'outer_only', 'Holds corners down'); set(P, 'brim_width', 8, 'Holds corners down'); }
    if (infill) set(P, 'sparse_infill_pattern', infill, 'Prints faster than your current pattern');
    if (has('foot')) set(P, 'elefant_foot_compensation', +Math.min(.4, B('elefant_foot_compensation') + .05).toFixed(2), 'Trims the first layer');
    // The cube was printed with the current profile, so its error adds to what is already set
    if (T.contour !== null) {
      if (Math.abs(T.contour) > .3) notes.push('The cube is more than 0.6 mm off. Recheck the flow test and the caliper reading before trusting this.');
      set(P, 'xy_contour_compensation', +(B('xy_contour_compensation') + clamp(T.contour, -.3, .3)).toFixed(3), 'Your cube measurement');
      if (T.skew > .1) notes.push(`X and Y differ by ${T.skew.toFixed(2)} mm. Size compensation can't fix that; check belt tension.`);
    }
    if (T.hole !== null) set(P, 'xy_hole_compensation', +(B('xy_hole_compensation') + clamp(T.hole, -.3, .3)).toFixed(3), 'Your hole measurement');

    // Only what really differs from the starting profile
    const changes = [];
    const diff = (kind, o, src, i) => { for (const k in o) {
      const b = at(src[k], i), same = num(b) !== null && num(o[k]) !== null ? num(b) === num(o[k]) : String(b) === String(o[k]);
      if (same) delete o[k]; else changes.push({ kind, k, before: b, after: o[k], why: why[k] });
    } };
    diff('process', P, base, slot); diff('filament', F, filament, fs);
    return { process: P, filament: F, changes, lines, notes, flow, stockFlow, temp, tests: T, h, fs };
  }

  // Time to run a straight move from rest to rest
  const move = (len, v, a) => len < v * v / a ? 2 * Math.sqrt(len / a) : len / v + v / a;
  // Rough time for a solid-sided box. Good for comparing profiles, not for predicting a real print.
  function estimate(base, over, flow, slot, minLayer, part) {
    const g = k => num(k in over ? over[k] : at(base[k], slot)) || 0, { x, y, z } = part;
    const h = g('layer_height'), n = Math.max(1, Math.round(z / h)), def = g('default_acceleration') || 5000;
    const walls = g('wall_loops'), solid = Math.min(n, g('top_shell_layers') + g('bottom_shell_layers')), per = 2 * (x + y);
    const W = k => g(k) || .42, V = (k, w) => Math.min(g(k), flow / area(w, h));
    const wall = (k, a) => { const w = W(k + '_line_width'), v = V(k + '_speed', w), ac = g(a) || def; return 2 * move(x, v, ac) + 2 * move(y, v, ac); };
    const fill = (k, density, acc) => { const w = W(k + '_line_width'), v = V(k + '_speed', w), seg = Math.min(x, y) * .8; return x * y * density / w / seg * move(seg, v, acc || def); };
    const loops = wall('outer_wall', 'outer_wall_acceleration') + (walls - 1) * wall('inner_wall', 'inner_wall_acceleration');
    // Gyroid is all short curves. 2.5 brings the default box within about 10% of Bambu Studio's own time.
    const curvy = ('sparse_infill_pattern' in over ? over.sparse_infill_pattern : base.sparse_infill_pattern) === 'gyroid' ? 2.5 : 1;
    const over_ = 1.5 + per / 400;
    const mid = loops + fill('sparse_infill', g('sparse_infill_density') / 100) * curvy + over_;
    const top = loops + fill('top_surface', 1, g('top_surface_acceleration')) + over_, sol = loops + fill('internal_solid_infill', 1) + over_;
    const slow = t => Math.max(t, minLayer || 0);
    return { sec: slow(top) + Math.max(0, solid - 1) * slow(sol) + (n - solid) * slow(mid), cooling: mid < (minLayer || 0) };
  }

  const isList = k => /_(speed|acceleration)$/.test(k);
  const version = D.version.split('.').map(Number).join('.');
  // Bambu Studio user preset: parent name plus only the values that differ from it
  function exportPreset(kind, { name, parent, stock, delta, values, slot }) {
    const o = { ...(delta || {}) }, len = kind === 'process' ? slots(stock).length : list(stock.filament_extruder_variant).length;
    delete o.setting_id; delete o.n;
    for (const k in values) {
      const v = String(values[k]);
      if (kind === 'process' && !isList(k)) { o[k] = v; continue; }
      const l = Array.isArray(o[k]) ? [...o[k]] : [];
      while (l.length < len) l.push('nil');
      l[slot] = v; o[k] = l;
    }
    Object.assign(o, { from: 'User', inherits: parent, name, version: delta?.version || version });
    if (kind === 'process') {
      o.print_settings_id = name;
      o.print_extruder_id = list(stock.print_extruder_id || '1'); o.print_extruder_variant = list(stock.print_extruder_variant || 'Direct Drive Standard');
    } else { o.filament_settings_id = [name]; o.filament_extruder_variant = list(stock.filament_extruder_variant); }
    return JSON.stringify(Object.fromEntries(Object.entries(o).sort(([a], [b]) => a < b ? -1 : 1)), null, 4);
  }

  function readPreset(text) {
    let d; try { d = JSON.parse(text); } catch { throw Error('That file is not a Bambu Studio preset (it is not valid JSON).'); }
    if (!d || typeof d !== 'object' || !d.name) throw Error('That file is not a Bambu Studio preset.');
    const kind = d.filament_settings_id || d.filament_extruder_variant ? 'filament' : d.print_settings_id || d.print_extruder_variant ? 'process' : null;
    if (!kind) throw Error('Only process and filament presets can be loaded, and this looks like neither.');
    const i = byName(kind === 'process' ? D.P : D.F, d.inherits);
    if (i < 0) throw Error(d.inherits ? `Its parent preset, "${d.inherits}", is not in the stock Bambu list.` : 'This preset has no stock parent to compare with. Load one that you saved from a Bambu preset.');
    return { kind, parent: i, delta: d };
  }
  return { D, proc, fil, byName, overlay, slots, filSlot, area, FEATURES, SYMPTOMS, readTests, tune, estimate, exportPreset, readPreset, at, num, list };
})();
