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
def tower(temps, reach=7, rise=7):
    t = box(-30 - reach, 31, -15, 15, 0, 1.2)  # a wide foot instead of a brim
    for i, v in enumerate(temps):
        z = i * 10
        t += box(-25, -11, -7, 7, z, z + 10) + box(15, 25, -5, 5, z, z + 10) + box(-12, 16, -4, 4, z + 8.6, z + 10)  # two posts and a bridge
        t += prism([(-24.5, z + 9 - rise), (-24.5, z + 9), (-24.5 - reach, z + 9)], -6, 6, 'y')  # overhang, 45 degrees unless told otherwise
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
def ripple(bands):  # hollow square with a slot and a rib on the front (X) and right (Y) faces, and flat runs after them
    top = bands * 5; t = box(-42, 42, -42, 42, 0, top) + box(-45, -41, -45, 45, 0, top) + box(-45, -40, 41, 45, 0, top) + box(-32, 45, 41, 45, 0, top) + box(-41, -31, 41, 44.4, 0, top)
    for a, b in ((-45, -22), (-18, 45)): t += box(a, b, -45, -41, 0, top) + box(41, 45, a, b, 0, top)  # the gap between them is the slot
    t += box(12, 16, -47, -44, 0, top) + box(44, 47, 12, 16, 0, top)
    # grooves on the back mark the bands. Marks that stick out would make the slicer turn the tower off the printer's axes
    for i in range(bands): t += box(-41, -31, 44, 45, i * 5, i * 5 + (4.6 if i < bands - 1 else 5))
    return t
def marked_cube(c=10, d=.6, z0=5, z1=12, w=6, s=1.5, row=.4):  # sunken letters: X on the front, which runs along X, and Y on the right side, which runs along Y
    t = cube(2 * (c - d), high=2 * c) + box(-c, -c + d + .2, -c, c, 0, 2 * c) + box(-c, c, c - d - .2, c, 0, 2 * c)
    for letter in 'XY':
        wall = lambda a, b, lo, hi: box(c - d - .2, c, a, b, lo, hi) if letter == 'Y' else box(a, b, -c, -c + d + .2, lo, hi)
        t += wall(-c, c, 0, z0) + wall(-c, c, z1, 2 * c)
        for i in range(round((z1 - z0) / row)):
            u = (i + .5) * row / (z1 - z0); k = (w - s) / 2 * (abs(2 * u - 1) if letter == 'X' else max(0, 2 * u - 1)); lo = z0 + i * row; hi = min(z1, lo + row)
            t += wall(-c, -k - s / 2, lo, hi) + wall(k + s / 2, c, lo, hi)
            if k > s / 2: t += wall(-k + s / 2, k - s / 2, lo, hi)
    return t
def cube(size=20, hole=10, n=96, high=None):  # calibration cube with a round hole straight through
    c, out, high = size / 2, [], high or size
    ring = []
    for i in range(n):
        a = 2 * math.pi * i / n; x, y = math.cos(a), math.sin(a); k = c / max(abs(x), abs(y))
        ring.append(((x * k, y * k), (x * hole / 2, y * hole / 2)))
    for i in range(n):
        (a, b), (d, e) = ring[i], ring[(i + 1) % n]; up = lambda p: (*p, high); lo = lambda p: (*p, 0)
        for q in ((lo(a), lo(d), up(d), up(a)), (up(b), up(e), lo(e), lo(b)), (up(b), up(a), up(d), up(e)), (lo(b), lo(e), lo(d), lo(a))): out += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    return out

def shift(tris, x, y, z=0): return [tuple((p[0] + x, p[1] + y, p[2] + z) for p in t) for t in tris]
def rod(x, y, r, z0, z1, n=96): return prism([(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)], z0, z1)
def fit(gaps):  # a row of numbered holes, each a little wider than the 10 mm peg in front of it
    t = []
    for i, g in enumerate(gaps):
        x = (i - (len(gaps) - 1) / 2) * 15.5  # the cells overlap by half a millimetre
        t += shift(cube(16, 11.2, high=.9), x, 0) + shift(cube(16, 10 + g, high=7.2), x, 0, .8) + digits(str(i + 1), x - 1.7, -8, 1)  # wider at the plate, where the first layers spread
    return t + rod(0, -26, 9, 0, 6) + rod(0, -26, 5, 5.5, 21) + rod(0, -26, 4.4, 20.5, 22)
BAR = 145  # long, but still within 150 mm calipers
def bar(): return prism([(-BAR / 2 + 1, 0), (BAR / 2 - 1, 0), (BAR / 2, 1), (BAR / 2, 9), (-BAR / 2, 9), (-BAR / 2, 1)], -6, 6, 'y')  # the ends lean in at the plate, where the first layers spread
def proof():  # a bit of everything, for one last look at the finished profile
    t = box(-45, 45, -28, 28, 0, 1.2) + shift(marked_cube(), -30, -12)
    t += box(8, 16, -26, -14, 0, 14) + box(34, 42, -26, -14, 0, 14) + box(8, 42, -26, -14, 12.5, 14)  # bridge
    t += box(-4, 4, 2, 14, 0, 20) + prism([(3.5, 11), (3.5, 19), (13, 19)], 2, 14, 'y')  # overhang
    return t + box(-36, -8, 19, 25, 0, 20) + box(38, 42, 20, 24, 0, 20) + box(-43, -39, 20, 24, 0, 20) + box(38, 42, -4, 0, 0, 20)  # long wall and thin posts

def sample():  # small print for a new roll: one flat plate to judge the top, with a bridge, an overhang and thin posts on it
    t = box(-36, 36, -15, 15, 0, 2.4) + box(-34, -29, 7, 12, 2.2, 12) + box(29, 34, 7, 12, 2.2, 12)
    t += box(-17, -10, 6, 13, 2.2, 9) + box(10, 17, 6, 13, 2.2, 9) + box(-17, 17, 6, 13, 7.8, 9)  # bridge
    return t + prism([(16.5, 3.3), (16.5, 7.8), (21, 7.8)], 6, 13, 'y')  # overhang

num = lambda v: float(str(v[0] if isinstance(v, list) else v).rstrip('%'))
def every(d, k, v): d[k] = [str(v)] * len(d[k]) if isinstance(d.get(k), list) else str(v)
def pick(d, k, i): v = d[k]; return float((v[i] if i < len(v) else v[0]) if isinstance(v, list) else v)
area = lambda w, h: h * (w - h * (1 - math.pi / 4))

def plan(kind, m, p, f, slot, ext=1, ratio=None, check=False):
    """With check, the same shape is printed with the tuned profile as it is, so nothing changes with height.
    Changes the presets in place. Returns triangles, an edit for the sliced lines (or None) and what the page shows."""
    nozzle = num(m['nozzle_diameter'])
    for k, v in dict(enable_support='0', enable_prime_tower='0', brim_type='no_brim', brim_width='0', spiral_mode='0', raft_layers='0', ironing_type='no ironing', fuzzy_skin='none', timelapse_type='0', xy_contour_compensation='0', xy_hole_compensation='0').items():
        if not check and kind not in ('fit', 'final', 'roll') or not k.startswith('xy_'): p[k] = v
    if not check and kind not in ('fit', 'final', 'roll') and 'filament_shrink' in f: every(f, 'filament_shrink', '100%')  # those two test the size corrections, the rest are printed without
    # things a profile may have switched on that would change what a test shows; only set where this Bambu Studio has them
    for k, v in dict(adaptive_layer_height='0', print_sequence='by layer', skirt_loops='0', draft_shield='disabled', infill_instead_top_bottom_surfaces='0', top_surface_density='100%', bottom_surface_density='100%', enable_mixed_color_sublayer='0', layer_time_smoothing='0', fill_multiline='1', interface_shells='0', infill_combination='0', enable_height_slowdown='0', reduce_crossing_wall='0', enable_circle_compensation='0').items():
        if k in p: p[k] = [v] * len(p[k]) if isinstance(p[k], list) else v
    if kind == 'temp' and check: return tower([round(pick(f, 'nozzle_temperature', slot))] * 3), None, {}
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
        tris, areas = blocks([0] if check else mods, h)
        if check: return tris, None, {}
        return tris, lambda lines, at: scale_blocks(lines, at, areas), dict(bands=[dict(v=v) for v in mods])
    if kind == 'size':
        p['brim_type'] = 'no_brim'
        return marked_cube(), None, {}
    if kind == 'shrink': return bar(), None, dict(length=BAR)
    if kind == 'fit':
        gaps = [.1, .15, .2, .3, .4, .5]
        return fit(gaps), None, dict(bands=[dict(v=v) for v in gaps])
    if kind == 'final': return proof(), None, {}
    if kind == 'roll': return sample(), None, {}
    if kind == 'cool' and check: return tower([round(num(f['overhang_fan_speed']))] * 3, 9, 6), None, {}
    if kind == 'cool':
        vals = [100, 80, 60, 40, 20, 0]  # least fan on top, where a failure can't spoil the other blocks
        return tower(vals, 9, 6), lambda lines, at: fan_steps(lines, vals), dict(bands=[dict(v=v, z0=i * 10, z1=i * 10 + 10) for i, v in enumerate(vals)])
    if kind == 'k':
        types = m.get('extruder_type') or ['Direct Drive']; bowden = types[min(ext, len(types)) - 1] == 'Bowden'
        step, height = .02 if bowden else .002, 20 if check else 50
        for k, v in dict(wall_loops='2', top_shell_layers='0', bottom_shell_layers='1', sparse_infill_density='0%', wall_generator='classic', enable_arc_fitting='0', seam_position='back').items(): p[k] = v
        every(f, 'slow_down_for_layer_cooling', '0')
        t = box(-30, 30, -30, 30, 0, height)
        for z in range(10, height + 1, 10): t += digits(str(z), -4, -30, z - 5.5, h=5) + box(-12, 12, -30.6, -29.5, z - .6, z)
        if check: return t, None, {}
        return t, lambda lines, at: k_steps(lines, step, bowden), dict(step=step, height=height)
    if kind == 'retract':
        types = m.get('extruder_type') or ['Direct Drive']; bowden = types[min(ext, len(types)) - 1] == 'Bowden'
        vals = [round(1 + i * .5, 1) for i in range(10)] if bowden else [round(.2 * (i + 1), 1) for i in range(10)]
        high = 20 if check else 50
        if not check:
            every(m, 'wipe', '0'); every(m, 'retract_before_wipe', '0%'); every(f, 'filament_wipe', '0'); every(f, 'filament_retract_before_wipe', '0%')
            every(f, 'filament_retraction_length', '0.77')  # a marker the edit below looks for
        for k, v in dict(wall_loops='2', enable_arc_fitting='0').items(): p[k] = v
        # long moves ooze most, so the posts stand as far apart as the plate and this hotend's reach allow, up to 180 mm
        room = min(max(xs) - min(xs) for xs in ([float(c.split('x')[0]) for c in a.split(',')] for a in [','.join(m['printable_area']), *(m.get('extruder_printable_area') or [])]))
        far = min(180, room - 50) / 2; t = []
        for x in (-far, far): t += box(x - 15, x + 15, -15, 15, 0, 1.2) + box(x - 5, x + 5, -5, 5, 0, high)
        if check: return t, None, {}
        return t, lambda lines, at: retract_steps(lines, vals), dict(bands=[dict(v=v, z0=i * 5, z1=i * 5 + 5) for i, v in enumerate(vals)])
    if kind == 'ring':
        most = num(m.get('machine_max_acceleration_extruding', ['20000'])); slow = pick(p, 'outer_wall_acceleration', slot) < 2000 and (m.get('extruder_type') or [''])[min(ext, len(m.get('extruder_type') or [''])) - 1] == 'Bowden'
        vals = [a for a in ((300, 600, 1000, 1500, 2000, 3000, 4000, 5000) if slow else (1000, 2000, 3000, 4000, 5000, 6500, 8000, 10000)) if a <= most]
        for k, v in dict(wall_loops='2', top_shell_layers='0', bottom_shell_layers='1', sparse_infill_density='0%', wall_generator='classic', enable_arc_fitting='0', seam_position='back', seam_slope_type='none', wall_sequence='inner wall/outer wall').items(): p[k] = v
        every(f, 'slow_down_for_layer_cooling', '0')
        if check: return ripple(3), None, {}
        for k in ('outer_wall_acceleration', 'inner_wall_acceleration'): every(p, k, MARK)  # a marker the edit below looks for
        return ripple(len(vals)), lambda lines, at: accel_steps(lines, vals), dict(bands=[dict(v=v, z0=i * 5, z1=i * 5 + 5) for i, v in enumerate(vals)])
    # both speed tests: one continuous wall, no slowing down for cooling
    for k, v in dict(spiral_mode='1', wall_loops='1', top_shell_layers='0', bottom_shell_layers='1', sparse_infill_density='0%', wall_generator='classic', precise_outer_wall='0', detect_thin_wall='0', enable_arc_fitting='0', wall_sequence='inner wall/outer wall', wall_infill_order='inner wall/outer wall/infill').items(): p[k] = v
    every(f, 'slow_down_for_layer_cooling', '0')
    if kind == 'flow':
        cap = pick(f, 'filament_max_volumetric_speed', slot)
        if not check: every(f, 'filament_max_volumetric_speed', 200)
        lh, w = round(nozzle * .75, 2), round(nozzle * 1.75, 2)
        start = max(1, round(cap * .5)); step = max(.1, math.ceil(cap * 1.1 / 50 * 10) / 10); height = 50
        p['layer_height'] = p['initial_layer_print_height'] = str(lh)
        for k in ('line_width', 'outer_wall_line_width', 'inner_wall_line_width'): p[k] = str(w)
        if check:  # asks for more than the filament's limit, so the limit sets the speed
            every(p, 'outer_wall_speed', math.ceil(cap * 1.5 / area(w, lh))); return ring(160, 50, 20), None, {}
        speed = lambda z: (start + step * z) / area(w, lh)
        every(p, 'outer_wall_speed', round(speed(height / 2)))
        return ring(160, 50, height), lambda lines, at: speed_steps(lines, speed), dict(start=start, step=step, height=height, end=round(start + step * height, 1))
    if kind == 'vfa' and check: return box(-55, 55, -55, 55, 0, 20), None, {}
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
MARK = 777
def accel_steps(lines, vals):
    out, z, layers, bands = [], 0, set(), set()
    for l in lines:
        if l.startswith('; Z_HEIGHT:'): z = float(l.split(':')[1])
        if re.match(r'\s*M204 S%d\s*$' % MARK, l): i = min(len(vals) - 1, max(0, int((z - .001) / 5))); l = 'M204 S%d' % vals[i]; layers.add(z); bands.add(i)
        out.append(l)
    if len(bands) < len(vals) or len(layers) < len(vals) * 5: raise ValueError(ODD)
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

def fan_steps(lines, vals):  # one part cooling fan speed for each 10 mm
    out, now, bands, end = [], None, set(), False
    for l in lines:
        if l.startswith(('; filament end gcode', '; MACHINE_END_GCODE_START', '; EXECUTABLE_BLOCK_END')) and now is not None: end = True
        if not end and l.startswith('; Z_HEIGHT:') and float(l.split(':')[1]) > 1:
            i = min(len(vals) - 1, max(0, int((float(l.split(':')[1]) - .001) / 10))); out.append(l)
            if i != now: now = i; bands.add(i); out.append('M106 S%g' % (vals[i] * 2.55))
            continue
        if not end and now is not None and re.match(r'M10(6 S[\d.]+|7)\s*(;.*)?$', l): continue  # the slicer's own changes
        out.append(l)
    if len(bands) < len(vals) or not end: raise ValueError(ODD)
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
