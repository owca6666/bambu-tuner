"""Test prints for the tuner. Each one builds its own shape, sets it up for slicing, and where needed
edits the sliced file so that every height or block gets its own value.
K commands, K ranges and the flow block settings follow Bambu Studio's own calibration code."""
import base64, hashlib, math, re, zipfile

def solid(points, faces):  # convex solid; triangles are turned to face away from the middle
    c = [sum(a) / len(points) for a in zip(*points)]; out = []
    for f in faces:
        for i in range(1, len(f) - 1):
            a, b, d = points[f[0]], points[f[i]], points[f[i + 1]]
            u, v = [b[k] - a[k] for k in range(3)], [d[k] - a[k] for k in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            out.append((a, b, d) if sum(n[k] * (a[k] - c[k]) for k in range(3)) >= 0 else (a, d, b))
    return out
def prism(poly, lo, hi, axis='z'):
    at = (lambda p, h: (p[0], p[1], h)) if axis == 'z' else (lambda p, h: (p[0], h, p[1]))
    n = len(poly)
    return solid([at(p, lo) for p in poly] + [at(p, hi) for p in poly], [range(n), range(n, 2 * n)] + [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)])
def box(x0, x1, y0, y1, z0, z1): return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)
def write(path, tris):
    with open(path, 'w') as f:
        f.write('solid test\n')
        for t in tris: f.write('facet normal 0 0 0\nouter loop\n' + ''.join('vertex %.4f %.4f %.4f\n' % p for p in t) + 'endloop\nendfacet\n')
        f.write('endsolid test\n')

SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}
def digits(text, x, y, z, w=3.4, h=6, s=.9, gap=.9):  # raised numbers on the front face
    out = []
    for ch in text:
        m = z + h / 2
        r = dict(a=(0, w, z + h - s, z + h), d=(0, w, z, z + s), g=(0, w, m - s / 2, m + s / 2), f=(0, s, m, z + h), e=(0, s, z, m), b=(w - s, w, m, z + h), c=(w - s, w, z, m))
        for k in SEG[ch]: a, b, lo, hi = r[k]; out += box(x + a, x + b, y - .6, y + .5, lo, hi)
        x += w + gap
    return out
def tower(temps):
    t = box(-33, 26, -8, 8, 0, 1)
    for i, v in enumerate(temps):
        z = i * 10
        t += box(-25, -11, -7, 7, z, z + 10) + box(15, 25, -5, 5, z, z + 10) + box(-12, 16, -4, 4, z + 8.6, z + 10)  # two posts and a bridge
        t += prism([(-24.5, z + 2), (-24.5, z + 9), (-31.5, z + 9)], -6, 6, 'y')  # 45 degree overhang
        t += digits(str(v), -24, -7, z + 1.6)
    return t
def ring(length, width, height, n=24):  # rounded slot shape, printed as a single wall
    r, s = width / 2, length / 2 - width / 2
    p = [(s + r * math.cos(a), r * math.sin(a)) for a in (-math.pi / 2 + math.pi * i / n for i in range(n + 1))]
    return prism(p + [(-x, -y) for x, y in p], 0, height)

def flat_digits(text, x, y, z0, z1, w=3.6, h=6.5, s=1.1, gap=1.3):  # numbers lying on a tab, read from above
    out = []
    for ch in text:
        m = y + h / 2
        if ch == '-': out += box(x, x + w * .8, m - s / 2, m + s / 2, z0, z1)
        else:
            q = dict(a=(0, w, y + h - s, y + h), d=(0, w, y, y + s), g=(0, w, m - s / 2, m + s / 2), f=(0, s, m, y + h), e=(0, s, y, m), b=(w - s, w, m, y + h), c=(w - s, w, y, m))
            for k in SEG[ch]: a, b, lo, hi = q[k]; out += box(x + a, x + b, lo, hi, z0, z1)
        x += w + gap
    return out
def blocks(mods, h):  # flow rate blocks, each with a numbered tab; returns the shapes and each block's area
    t, areas, cols = [], [], 3 if len(mods) < 10 else 4
    for i, v in enumerate(mods):
        x, y = i % cols * 40, -(i // cols) * 46
        t += box(x, x + 32, y, y + 30, 0, 7 * h) + box(x, x + 32, y - 10, y + .5, 0, 3 * h) + flat_digits(str(v), x + 9, y - 8.5, 2.5 * h, 5 * h)
        areas.append((x, x + 32, y, y + 30, v))
    return t, areas
def cube(size=20, hole=10, n=96):  # calibration cube with a round hole straight through
    c, out = size / 2, []
    ring = []
    for i in range(n):
        a = 2 * math.pi * i / n; x, y = math.cos(a), math.sin(a); k = c / max(abs(x), abs(y))
        ring.append(((x * k, y * k), (x * hole / 2, y * hole / 2)))
    for i in range(n):
        (a, b), (d, e) = ring[i], ring[(i + 1) % n]; up = lambda p: (*p, size); lo = lambda p: (*p, 0)
        for q in ((lo(a), lo(d), up(d), up(a)), (up(b), up(e), lo(e), lo(b)), (up(b), up(a), up(d), up(e)), (lo(b), lo(e), lo(d), lo(a))): out += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    return out

num = lambda v: float(str(v[0] if isinstance(v, list) else v).rstrip('%'))
def every(d, k, v): d[k] = [str(v)] * len(d[k]) if isinstance(d.get(k), list) else str(v)
def pick(d, k, i): v = d[k]; return float((v[i] if i < len(v) else v[0]) if isinstance(v, list) else v)
area = lambda w, h: h * (w - h * (1 - math.pi / 4))

def plan(kind, m, p, f, slot, ext=1, ratio=None):
    """Changes the presets in place. Returns triangles, an edit for the sliced lines (or None) and what the page shows."""
    nozzle = num(m['nozzle_diameter'])
    for k, v in dict(enable_support='0', enable_prime_tower='0', brim_type='outer_only', brim_width='5', spiral_mode='0', raft_layers='0', ironing_type='no ironing', fuzzy_skin='none', timelapse_type='0', xy_contour_compensation='0', xy_hole_compensation='0').items(): p[k] = v
    # things a profile may have switched on that would change what a test shows; only set where this Bambu Studio has them
    for k, v in dict(adaptive_layer_height='0', print_sequence='by layer', skirt_loops='0', draft_shield='disabled', infill_instead_top_bottom_surfaces='0', top_surface_density='100%', bottom_surface_density='100%', enable_mixed_color_sublayer='0', layer_time_smoothing='0', fill_multiline='1', interface_shells='0', infill_combination='0', enable_height_slowdown='0', reduce_crossing_wall='0').items():
        if k in p: p[k] = [v] * len(p[k]) if isinstance(p[k], list) else v
    if kind == 'temp':
        best, lo, hi = pick(f, 'nozzle_temperature', slot), num(f['nozzle_temperature_range_low']), num(f['nozzle_temperature_range_high'])
        temps = [int(t) for t in (best + d for d in (15, 10, 5, 0, -5, -10, -15)) if lo <= t <= hi]
        if len(temps) < 2: raise ValueError('This filament has too narrow a temperature range for a tower')
        h = num(p['layer_height'])
        m['layer_change_gcode'] = m.get('layer_change_gcode', '') + '\n' + ''.join('{if layer_z > %.3f && layer_z <= %.3f}M104 S%d ; tuner step{endif}\n' % (i * 10 + .01, i * 10 + h + .01, t) for i, t in enumerate(temps) if i)
        for k in ('nozzle_temperature', 'nozzle_temperature_initial_layer'): every(f, k, temps[0])
        return tower(temps), None, dict(bands=[dict(v=t, z0=i * 10, z1=i * 10 + 10) for i, t in enumerate(temps)])
    if kind in ('flow1', 'flow2'):
        mods = list(range(-20, 21, 5)) if kind == 'flow1' else list(range(-9, 1)); h = round(nozzle / 2, 2); w = str(round(nozzle * 1.2, 3))
        for k, v in dict(brim_type='no_brim', layer_height=str(h), initial_layer_print_height=str(h), wall_loops='3', only_one_wall_top='1', sparse_infill_density='35%', sparse_infill_pattern='zig-zag', bottom_shell_layers='1', top_shell_layers='5', top_shell_thickness='0', bottom_shell_thickness='0', detect_thin_wall='1', top_surface_line_width=w, internal_solid_infill_line_width=w, top_surface_pattern='monotonic', infill_direction='45', enable_arc_fitting='0', infill_combination='0').items(): p[k] = v
        every(p, 'top_solid_infill_flow_ratio', 1)
        if ratio is not None:
            if not .5 < float(ratio) < 1.5: raise ValueError('That flow ratio is out of range')
            every(f, 'filament_flow_ratio', round(float(ratio), 4))
        every(f, 'filament_max_volumetric_speed', round(pick(f, 'filament_max_volumetric_speed', slot) / 1.25, 1))  # room for the +20 block
        tris, areas = blocks(mods, h)
        return tris, lambda lines, at: scale_blocks(lines, at, areas), dict(bands=[dict(v=v) for v in mods])
    if kind == 'size':
        p['brim_type'] = 'no_brim'
        return cube(), None, {}
    if kind == 'k':
        types = m.get('extruder_type') or ['Direct Drive']; bowden = types[min(ext, len(types)) - 1] == 'Bowden'
        step, height = (.02, 50) if bowden else (.002, 50)
        for k, v in dict(wall_loops='2', top_shell_layers='0', bottom_shell_layers='1', sparse_infill_density='0%', wall_generator='classic', enable_arc_fitting='0', seam_position='back').items(): p[k] = v
        every(f, 'slow_down_for_layer_cooling', '0')
        t = box(-30, 30, -30, 30, 0, height)
        for z in range(10, height + 1, 10): t += digits(str(z), -4, -30, z - 5.5, h=5) + box(-12, 12, -30.6, -29.5, z - .6, z)
        return t, lambda lines, at: k_steps(lines, step, bowden), dict(step=step, height=height)
    if kind == 'retract':
        types = m.get('extruder_type') or ['Direct Drive']; bowden = types[min(ext, len(types)) - 1] == 'Bowden'
        vals = [round(1 + i * .5, 1) for i in range(10)] if bowden else [round(.2 * (i + 1), 1) for i in range(10)]
        every(m, 'wipe', '0'); every(m, 'retract_before_wipe', '0%'); every(f, 'filament_wipe', '0'); every(f, 'filament_retract_before_wipe', '0%')
        every(f, 'filament_retraction_length', '0.77')  # a marker the edit below looks for
        for k, v in dict(wall_loops='2', enable_arc_fitting='0').items(): p[k] = v
        t = box(-34, 34, -8, 8, 0, 1) + box(-30, -20, -5, 5, 0, 50) + box(20, 30, -5, 5, 0, 50)
        return t, lambda lines, at: retract_steps(lines, vals), dict(bands=[dict(v=v, z0=i * 5, z1=i * 5 + 5) for i, v in enumerate(vals)])
    # both speed tests: one continuous wall, no slowing down for cooling
    for k, v in dict(spiral_mode='1', wall_loops='1', top_shell_layers='0', bottom_shell_layers='1', sparse_infill_density='0%', wall_generator='classic', precise_outer_wall='0', detect_thin_wall='0', enable_arc_fitting='0', wall_sequence='inner wall/outer wall', wall_infill_order='inner wall/outer wall/infill').items(): p[k] = v
    every(f, 'slow_down_for_layer_cooling', '0')
    if kind == 'flow':
        cap = pick(f, 'filament_max_volumetric_speed', slot); every(f, 'filament_max_volumetric_speed', 200)
        lh, w = round(nozzle * .75, 2), round(nozzle * 1.75, 2)
        start = max(1, round(cap * .5)); step = max(.1, math.ceil(cap * 1.1 / 50 * 10) / 10); height = 50
        p['layer_height'] = p['initial_layer_print_height'] = str(lh)
        for k in ('line_width', 'outer_wall_line_width', 'inner_wall_line_width'): p[k] = str(w)
        speed = lambda z: (start + step * z) / area(w, lh)
        every(p, 'outer_wall_speed', round(speed(height / 2)))
        return ring(160, 50, height), lambda lines, at: speed_steps(lines, speed), dict(start=start, step=step, height=height, end=round(start + step * height, 1))
    if kind == 'vfa':
        w, lh = num(p['outer_wall_line_width']), num(p['layer_height'])
        top = min(500, pick(f, 'filament_max_volumetric_speed', slot) / area(w, lh) * .95)
        step = next((s for s in (10, 20, 25, 40, 50) if (top - 40) / s <= 11), 50)
        speeds = list(range(max(step, 40), int(top) + 1, step))
        if len(speeds) < 2: raise ValueError('This filament melts too slowly for a useful vertical line test')
        speed = lambda z: speeds[min(len(speeds) - 1, max(0, int((z - .001) / 5)))]
        every(p, 'outer_wall_speed', round(sum(speeds) / len(speeds)))
        return box(-55, 55, -55, 55, 0, 5 * len(speeds)), lambda lines, at: speed_steps(lines, speed), dict(bands=[dict(v=v, z0=i * 5, z1=i * 5 + 5) for i, v in enumerate(speeds)])
    raise ValueError('Unknown test')

def sliced_only(path):
    """With a model inside, Bambu Studio opens the file as a project and would re-slice it with ordinary settings."""
    with zipfile.ZipFile(path) as z:
        if b'<object' in z.read('3D/3dmodel.model') or not any(n.endswith('.gcode') for n in z.namelist()): raise ValueError('Bambu Studio did not save a sliced file, so no test print was made')

ODD = 'The sliced file was not laid out as expected, so no test print was made'
def speed_steps(lines, speed):
    # A spiral has one wall marker, then a bare "G1 F" line sets the speed at the start of every layer
    out, z, wall, base, layers, done = [], 0, False, None, set(), set()
    for l in lines:
        if l.startswith('; Z_HEIGHT:'): z = float(l.split(':')[1])
        elif l.startswith('; FEATURE:'): wall = 'Outer wall' in l
        elif wall and z > .5:
            if re.match(r'G1 .*[XY].* E[\d.]', l): layers.add(z)
            m = re.match(r'G1 F([\d.]+)\s*$', l)
            if m and (z not in done or m[1] == base): base = m[1]; l = 'G1 F%d' % round(speed(z) * 60); done.add(z)
        out.append(l)
    if len(layers) < 10 or len(layers - done) > 1: raise ValueError(ODD)
    return out
def k_steps(lines, step, bowden):  # one K per millimetre of height
    out, last = [], None
    for l in lines:
        out.append(l)
        if l.startswith('; Z_HEIGHT:') and int(float(l.split(':')[1])) != last:
            last = int(float(l.split(':')[1])); out += ['M400', ('M901 P0.75 K%.4g' if bowden else 'M900 K%.4g') % (last * step)]
    if last is None or last < 40: raise ValueError(ODD)
    return out
def scale_blocks(lines, at, areas):  # each block's extrusion times (1 + number / 100)
    out, hits = [], {a[4]: 0 for a in areas}; x0, y0 = min(a[0] for a in areas), min(a[2] for a in areas) - 10; x = y = 0
    for l in lines:
        if l.startswith('G1 '):
            m = {k: float(v) for k, v in re.findall(r'([XYE])(-?[\d.]+)', l)}; x, y = m.get('X', x), m.get('Y', y)
            if m.get('E', 0) > 0 and ('X' in m or 'Y' in m):
                u, v = x - at[0] + x0, y - at[1] + y0
                for a in areas:
                    if a[0] - .3 < u < a[1] + .3 and a[2] + .3 < v < a[3] + .3:
                        l = re.sub(r'E[\d.]+', 'E%.5f' % (m['E'] * (1 + a[4] / 100)), l, count=1); hits[a[4]] += 1; break
        out.append(l)
    if min(hits.values()) < 100: raise ValueError(ODD)
    return out
def retract_steps(lines, vals):
    out, z, now, bands = [], 0, None, set()
    for l in lines:
        if l.startswith('; Z_HEIGHT:'): z = float(l.split(':')[1])
        m = re.match(r'G1 E(-?)\.77( F[\d.]+)?\s*$', l)
        if m and m[1]: i = min(len(vals) - 1, max(0, int((z - .001) / 5))); now = vals[i]; bands.add(i); l = 'G1 E-%g%s' % (now, m[2] or '')
        elif m and now is not None: l = 'G1 E%g%s' % (now, m[2] or ''); now = None  # push back exactly what was pulled
        out.append(l)
    if len(bands) < len(vals): raise ValueError(ODD)
    return out

def edit(path, fix, at):
    """Rewrite the instructions in the sliced file and refresh its checksum."""
    with zipfile.ZipFile(path) as z: items = [(i, z.read(i)) for i in z.infolist()]
    g = next(i.filename for i, _ in items if i.filename.endswith('.gcode'))
    code = '\n'.join(fix(next(b for i, b in items if i.filename == g).decode('utf-8').split('\n'), at)).encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as o:
        for i, b in items: o.writestr(i.filename, code if i.filename == g else hashlib.md5(code).hexdigest().upper().encode() if i.filename == g + '.md5' else b)
def picture(path):
    with zipfile.ZipFile(path) as z: return 'data:image/png;base64,' + base64.b64encode(z.read('Metadata/plate_1.png')).decode()
