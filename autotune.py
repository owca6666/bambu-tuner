"""Bambu Tuner, automatic mode. Runs only on this computer (127.0.0.1).
Reads your Bambu Studio selection and presets, slices candidates with Bambu Studio
itself, and adds presets when you press Install. It never edits or replaces a preset."""
import base64, ctypes, hashlib, http.server, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.request, uuid, winreg
import extract_profiles, testprints
VERSION = '1.23'
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('BAMBU_DATA') or os.path.join(os.environ['APPDATA'], 'BambuStudio')
HOME = os.environ.get('TUNER_HOME') or os.path.join(os.environ.get('LOCALAPPDATA') or os.environ['APPDATA'], 'BambuTuner')  # this app's own files
PORT, TOKEN = int(os.environ.get('TUNER_PORT', 8766)), secrets.token_urlsafe(24)
EXE = SYS = ''
def documents():  # asks Windows, because OneDrive and some PCs keep Documents elsewhere
    p = ctypes.c_wchar_p(); g = (ctypes.c_char * 16).from_buffer_copy(uuid.UUID('FDD39AD0-238F-46AF-ADB4-6C85480369C7').bytes_le)
    ok = ctypes.windll.shell32.SHGetKnownFolderPath(g, 0, None, ctypes.byref(p)) == 0 and p.value
    return p.value if ok and os.path.isdir(p.value) else os.path.expanduser('~')
PRINTS = os.environ.get('TUNER_PRINTS') or os.path.join(documents(), 'Bambu test prints')  # short on purpose: Windows' usual limit is 260 characters
def studios():  # every place Bambu Studio might be, best first
    if os.environ.get('BAMBU_EXE'): yield os.environ['BAMBU_EXE']; return
    try:
        with open(os.path.join(HOME, 'studio.txt'), encoding='utf-8') as f: yield f.read().strip()
    except OSError: pass
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(root, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Bambu Studio', 0, winreg.KEY_READ | view) as k: yield winreg.QueryValueEx(k, 'DisplayIcon')[0].split(',')[0].strip('" ')
            except OSError: pass
    for v in ('ProgramW6432', 'ProgramFiles', 'LOCALAPPDATA'):
        if os.environ.get(v): yield os.path.join(os.environ[v], *(['Programs'] if v == 'LOCALAPPDATA' else []), 'Bambu Studio', 'bambu-studio.exe')
def locate():  # finds Bambu Studio and its stock presets
    global EXE, SYS
    EXE = next((p for p in studios() if os.path.basename(p).lower() == 'bambu-studio.exe' and os.path.isfile(p)), '')
    spots = [os.path.join(DATA, 'system', 'BBL')] + ([os.path.join(os.path.dirname(EXE), 'resources', 'profiles', 'BBL')] if EXE else [])
    SYS = next((d for d in spots if os.path.isfile(d + '.json') and all(os.path.isdir(os.path.join(d, k)) for k in ('machine', 'process', 'filament'))), '')
    return bool(EXE and SYS)
def remember(path):
    os.makedirs(HOME, exist_ok=True)
    with open(os.path.join(HOME, 'studio.txt'), 'w', encoding='utf-8') as f: f.write(path)
# Bambu Studio's slicing mode cannot use a temp folder with letters like \u0141 or \u65e5 in its path, so such PCs get a private folder in ProgramData
WORK = tempfile.mkdtemp(prefix='bambu-tuner-', dir=None if tempfile.gettempdir().isascii() else os.environ.get('ProgramData', r'C:\ProgramData'))
held = open(os.path.join(WORK, 'in-use'), 'w')  # Windows won't delete an open file, so this marks the folder as belonging to a running copy
def sweep():  # clears folders left by a copy that was ended by force
    root = os.path.dirname(WORK)
    for n in os.listdir(root):
        mark = os.path.join(root, n, 'in-use')
        if n.startswith('bambu-tuner-') and os.path.join(root, n) != WORK and os.path.isfile(mark):
            try: os.remove(mark)
            except OSError: continue
            shutil.rmtree(os.path.join(root, n), ignore_errors=True)
# Slicing jobs are tied to this program: however it ends, Windows ends them too. Bambu Studio windows opened for printing are not tied.
k32 = ctypes.WinDLL('kernel32', use_last_error=True); HANDLE = ctypes.c_void_p
k32.CreateJobObjectW.restype = k32.OpenProcess.restype = HANDLE
k32.SetInformationJobObject.argtypes = (HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
k32.AssignProcessToJobObject.argtypes = (HANDLE, HANDLE); k32.TerminateJobObject.argtypes = (HANDLE, ctypes.c_uint32); k32.WaitForSingleObject.argtypes = (HANDLE, ctypes.c_uint32)
class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [('times', ctypes.c_int64 * 2), ('flags', ctypes.c_uint32), ('sizes', ctypes.c_size_t * 2), ('active', ctypes.c_uint32), ('affinity', ctypes.c_size_t), ('priority', ctypes.c_uint32 * 2), ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]
JOB = k32.CreateJobObjectW(None, None); _l = Limits(flags=0x2000)  # end everything in the job when this program ends
k32.SetInformationJobObject(JOB, 9, ctypes.byref(_l), ctypes.sizeof(_l))
closing = False
def slicer(cmd, d):
    if closing: raise ValueError('Bambu Tuner is closing')
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000, cwd=d, env=dict(os.environ, TEMP=WORK, TMP=WORK)) as p:
        k32.AssignProcessToJobObject(JOB, int(p._handle))
        if closing: p.kill()
        try: p.wait(600)
        except subprocess.TimeoutExpired: p.kill(); raise
def follow_parent():  # the .exe runs as two processes; if the outer one is ended, this one must not stay behind
    h = k32.OpenProcess(0x00100000, False, os.getppid())
    if h: threading.Thread(target=lambda: (k32.WaitForSingleObject(h, 0xFFFFFFFF), stop()), daemon=True).start()
def stop():
    global closing
    closing = True; k32.TerminateJobObject(JOB, 1); held.close()
    for _ in range(20):  # the slicer lets go of its files a moment after it ends
        shutil.rmtree(WORK, ignore_errors=True)
        if not os.path.exists(WORK): break
        time.sleep(.1)
    os._exit(0)
# Bambu Studio's build plates in its own order, with the filament setting that holds each one's temperature
PLATES = {'Cool Plate': 'cool_plate_temp', 'Engineering Plate': 'eng_plate_temp', 'High Temp Plate': 'hot_plate_temp', 'Textured PEI Plate': 'textured_plate_temp', 'Supertack Plate': 'supertack_plate_temp', '3D Effect Plate': 'effect_plate_temp'}
KINDS, lock, cache, models = ('machine', 'process', 'filament'), threading.Lock(), {}, {}
SINGLE = ('support_filament', 'support_interface_filament', 'wall_filament', 'sparse_infill_filament', 'solid_infill_filament')

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
stock = {}
def index():
    for k in KINDS:
        for f in os.listdir(os.path.join(SYS, k)):
            if f.endswith('.json'):
                d = load(os.path.join(SYS, k, f)); stock[k, d.get('name', f[:-5])] = d
def flat(kind, name):
    if (kind, name) not in stock: raise ValueError(f'"{name}" is not a stock Bambu {kind} preset')
    d = stock[kind, name]; o = flat(kind, d['inherits']) if d.get('inherits') else {}
    for i in d.get('include') or []:
        if (kind, i) in stock: o.update({k: v for k, v in flat(kind, i).items() if k not in ('name', 'inherits', 'instantiation')})
    o.update(d); return o
def full(kind, preset):  # stock parent plus the user's values; "nil" keeps the parent's entry
    o = flat(kind, preset['inherits']); o.pop('include', None)
    for k, v in preset.items():
        if isinstance(v, list) and 'nil' in v:
            p = o.get(k); p = p if isinstance(p, list) else [p] if p is not None else []
            v = [(p[i] if i < len(p) else p[0] if p else 'nil') if x == 'nil' else x for i, x in enumerate(v)]
        o[k] = v
    return o
def conf():  # only the fields needed here; the file also holds account data, which is never passed on
    try:
        with open(os.path.join(DATA, 'BambuStudio.conf'), encoding='utf-8') as f: d, _ = json.JSONDecoder().raw_decode(f.read())
    except (OSError, ValueError): d = {}  # Bambu Studio has not been set up here yet
    return d.get('presets', {}), d.get('app', {}).get('preset_folder') or 'default', d.get('nozzle_volume_types', {}), str(d.get('app', {}).get('curr_bed_type') or '')
def user_dir():
    root, name = os.path.join(DATA, 'user'), conf()[1]
    if name != os.path.basename(name) or name in ('.', '..'): raise ValueError('Could not find your Bambu Studio preset folder')
    return os.path.join(root, name)
def running():
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq bambu-studio.exe', '/NH'], capture_output=True, text=True, errors='replace', creationflags=0x08000000)
    return 'bambu-studio' in r.stdout.lower()
def seen(machine, now):
    # Opening a test print leaves only its own filament in Bambu Studio's list, so remember the ones used with this printer
    path = os.path.join(HOME, 'filaments.json')
    try: d = load(path); old = [x for x in d.get(machine, []) if isinstance(x, str)]
    except (OSError, ValueError, AttributeError, TypeError): d, old = {}, []
    names = list(dict.fromkeys([*now, *old]))[:30]
    if machine and names != old:
        try:
            os.makedirs(HOME, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f: json.dump({**d, machine: names}, f, ensure_ascii=False)
        except OSError: pass
    return names
def setup(_):
    p, _, vol, bed = conf(); own = []
    for k in ('process', 'filament'):
        d = os.path.join(user_dir(), k)
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.endswith('.json'):
                j = load(os.path.join(d, f))
                if (k, j.get('inherits')) in stock: own.append(dict(kind=k, time=os.path.getmtime(os.path.join(d, f)), preset=j))
    machine = p.get('machine')
    if machine and ('machine', machine) not in stock:  # a printer preset of your own: use the stock one it is based on
        try: machine = load(os.path.join(user_dir(), 'machine', os.path.basename(machine) + '.json')).get('inherits')
        except (OSError, ValueError): machine = None
    plate = list(PLATES)[int(bed) - 1] if bed.isdigit() and 0 < int(bed) <= len(PLATES) else None
    return dict(machine=machine, plate=plate, process=p.get('process'), filaments=p.get('filaments', []), seen=seen(machine, p.get('filaments', [])), nozzles=vol.get(p.get('machine'), ''), own=own, slicer=os.path.isfile(EXE))

def prepare(q):
    m, p, f = flat('machine', q['machine']), full('process', q['process']), full('filament', q['filament'])
    m.pop('include', None)
    for k in SINGLE:
        if k in p: p[k] = '0'  # one material, so times compare like for like
    if q.get('plate') not in PLATES: raise ValueError('Choose your build plate at the top of the page')
    if testprints.num(f.get(PLATES[q['plate']], ['0'])) <= 0: raise ValueError(f"{f['inherits'].split(' @')[0]} can't be printed on the {q['plate']}. Choose the plate you use at the top of the page.")
    p['curr_bed_type'] = q['plate']
    ext, n = int(q['extruder']), len(m.get('nozzle_diameter', ['']))
    if q['volume'] not in ('Standard', 'High Flow', 'E3D High Flow', 'TPU High Flow', 'TPU285'): raise ValueError('Unknown nozzle type')
    vol = ['Standard'] * n; vol[ext - 1] = q['volume']
    m['nozzle_volume_type'] = p['nozzle_volume_type'] = vol
    return m, p, f, ['--filament-map-mode', 'Manual', '--filament-map', str(ext)] if n > 1 else []
def run(d, m, p, f, extra, model):  # slices into folder d and returns Bambu Studio's own report
    for name, v in (('m', m), ('p', p), ('f', f)):
        with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as h: json.dump(v, h)
    name = 'model' + os.path.splitext(model)[1]; shutil.copyfile(model, os.path.join(d, name))
    cmd = [EXE, '--debug', '0', '--load-settings', 'm.json;p.json', '--load-filaments', 'f.json', '--arrange', '1', *extra, '--slice', '0', '--outputdir', 'out', name]
    try: slicer(cmd, d)
    except subprocess.TimeoutExpired: raise ValueError('Slicing took more than 10 minutes, so it was stopped. Try a smaller model.')
    try: r = load(os.path.join(d, 'out', 'result.json'))
    except (OSError, ValueError): raise ValueError('Bambu Studio could not slice this model with these settings')
    if r.get('return_code') != 0 or not r.get('sliced_plates'): raise ValueError('Bambu Studio said: ' + str(r.get('error_string')))
    return r
def slice_(q):
    model = models.get(q.get('model')) or os.path.join(WORK, 'box.stl')
    key = hashlib.sha256(json.dumps([q, model], sort_keys=True).encode()).hexdigest()
    with lock:
        if key in cache: return cache[key]
        d = tempfile.mkdtemp(dir=WORK)
        try:
            m, p, f, extra = prepare(q); out = dict(sec=0, grams=0, features={})
            for s in run(d, m, p, f, extra, model)['sliced_plates']:
                out['sec'] += s['main_predication']; out['grams'] += sum(x['total_used_g'] for x in s['filaments'])
                for k, v in s['feature_type_times'].items(): out['features'][k] = out['features'].get(k, 0) + v
            cache[key] = out
            return out
        finally: shutil.rmtree(d, ignore_errors=True)

TESTS = dict(temp='Temperature tower', flow='Maximum flow', vfa='Vertical lines', ring='Ringing', k='Flow dynamics', flow1='Flow rate pass 1', flow2='Flow rate pass 2', retract='Retraction', size='Size check', cool='Cooling', shrink='Large part size', fit='Fit', final='Final check', roll='New roll check')
def testprint(q):
    if q['kind'] not in TESTS: raise ValueError('Unknown test')
    with lock:
        d = tempfile.mkdtemp(dir=WORK)
        try:
            m, p, f, extra = prepare(q)
            tris, fix, info = testprints.plan(q['kind'], m, p, f, int(q['slot']), int(q['extruder']), q.get('ratio'), bool(q.get('check'))); testprints.write(os.path.join(d, 'test.stl'), tris)
            r = run(d, m, p, f, extra + ['--min-save', '--export-3mf', 'test.gcode.3mf'], os.path.join(d, 'test.stl')); made = os.path.join(d, 'out', 'test.gcode.3mf')
            testprints.sliced_only(made)
            if fix:
                b = r['sliced_plates'][0]['objects'][0]['bbox']; xs, ys = [c[0] for t in tris for c in t], [c[1] for t in tris for c in t]
                if abs(b['width'] - (max(xs) - min(xs))) > .5 or abs(b['depth'] - (max(ys) - min(ys))) > .5: raise ValueError(testprints.ODD)
                testprints.edit(made, fix, (b['x'], b['y']))
            image = testprints.picture(made)
            os.makedirs(PRINTS, exist_ok=True)
            label = re.sub(r'[^\w .+-]', '-', f"{TESTS[q['kind']]}{' with new settings' if q.get('check') and q['kind'] != 'roll' else ''} - {q['filament']['inherits'].split(' @')[0]}")
            path = os.path.join(PRINTS, label + time.strftime(' %Y-%m-%d %H%M%S') + '.gcode.3mf'); shutil.copyfile(made, path)
        finally: shutil.rmtree(d, ignore_errors=True)
    if q.get('open', True): subprocess.Popen([EXE, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x208)
    return dict(info, image=image, kind=q['kind'], sec=r['sliced_plates'][0]['main_predication'], file=os.path.basename(path), folder=PRINTS)

def install(q):
    if not os.path.isfile(os.path.join(DATA, 'BambuStudio.conf')): raise ValueError('Open Bambu Studio once and finish its setup, then press Install again.')
    base, done, todo = user_dir(), [], []
    for j in q['presets']:
        kind = 'filament' if 'filament_settings_id' in j else 'process'
        if (kind, j.get('inherits')) not in stock: raise ValueError('This preset has no stock Bambu parent')
        full(kind, j); todo.append((kind, j))
    for kind, j in todo:
        d = os.path.join(base, kind); os.makedirs(d, exist_ok=True)
        want = re.sub(r'[<>\[\]:/\\|?*"\x00-\x1f]', '-', str(j['name'])).strip(' .')[:100] or 'Tuned preset'
        taken = {x.lower() for x in os.listdir(d)} | {n.lower() + '.json' for k, n in stock if k == kind}
        name, i = want, 2
        while name.lower() + '.json' in taken: name, i = f'{want} {i}', i + 1
        j = dict(j, name=name, **{kind == 'process' and 'print_settings_id' or 'filament_settings_id': name if kind == 'process' else [name]})
        with open(os.path.join(d, name + '.json'), 'x', encoding='utf-8') as f: json.dump(j, f, indent=4, ensure_ascii=False)
        # same sidecar Bambu Studio writes for a preset it has just saved
        uid = os.path.basename(base)
        with open(os.path.join(d, name + '.info'), 'w', encoding='utf-8') as f:
            f.write(f"sync_info = create\nuser_id = {uid if uid != 'default' else ''}\nsetting_id = \nbase_id = {flat(kind, j['inherits']).get('setting_id', '')}\nupdated_time = {int(time.time())}\n")
        done.append(name)
    return dict(names=done, running=running())

# Test results: one entry per printer, nozzle, hotend and filament. The page checks what is inside an entry before using it.
files_lock = threading.Lock()
def results(_=None):
    path = os.path.join(HOME, 'results.json')
    try:
        with open(path, encoding='utf-8') as f: d = json.load(f)
        if not isinstance(d, dict) or not isinstance(d.get('entries'), dict): raise ValueError
    except FileNotFoundError: return dict(entries={})
    except ValueError:  # damaged: keep it for rescue and start again
        aside = time.strftime('results-damaged-%Y%m%d-%H%M%S.json'); os.replace(path, os.path.join(HOME, aside))
        return dict(entries={}, damaged=os.path.join(HOME, aside))
    if d.get('format', 1) > 1: raise ValueError('Your results were saved by a newer Bambu Tuner. Use that version instead.')
    return dict(entries=d['entries'])
def save(q):
    new = q['entries']
    if not isinstance(new, dict) or not all(isinstance(v, dict) and len(k) < 400 for k, v in new.items()): raise ValueError('These results could not be read')
    with files_lock:
        old = results()['entries']; old.update(new); os.makedirs(HOME, exist_ok=True)
        tmp = os.path.join(HOME, 'results.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dict(app='Bambu Tuner', format=1, entries=old), f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, os.path.join(HOME, 'results.json'))  # swapped in whole, so a crash can't leave half a file
    return dict(saved=len(new))

def photo(q):  # pictures that belong to print notes, kept next to the results
    if not re.fullmatch('[0-9a-f]{16}', str(q['id'])): raise ValueError('That photo could not be found')
    d = os.path.join(HOME, 'photos'); path = os.path.join(d, q['id'] + '.jpg'); head = 'data:image/jpeg;base64,'
    if q.get('drop'):
        if os.path.isfile(path): os.remove(path)
        return {}
    if 'image' in q:
        if not str(q['image']).startswith(head) or len(q['image']) > 8 << 20: raise ValueError('That photo could not be used')
        b = base64.b64decode(q['image'][len(head):], validate=True)
        if b[:3] != b'\xff\xd8\xff': raise ValueError('That photo could not be used')
        os.makedirs(d, exist_ok=True)
        with open(path + '.tmp', 'wb') as f: f.write(b)
        os.replace(path + '.tmp', path); return {}
    if not os.path.isfile(path): return dict(image=None)
    with open(path, 'rb') as f: return dict(image=head + base64.b64encode(f.read()).decode())

def box():
    x, y, z = 80, 60, 40
    q = ['000 010 110 100', '001 101 111 011', '000 100 101 001', '100 110 111 101', '110 010 011 111', '010 000 001 011']
    with open(os.path.join(WORK, 'box.stl'), 'w') as f:
        f.write('solid box\n')
        for s in q:
            c = [(x * int(p[0]), y * int(p[1]), z * int(p[2])) for p in s.split()]
            for t in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
                f.write('facet normal 0 0 0\nouter loop\n' + ''.join('vertex %d %d %d\n' % p for p in t) + 'endloop\nendfacet\n')
        f.write('endsolid box\n')

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, kind='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (('Content-Type', kind), ('Content-Length', str(len(b))), ('Cache-Control', 'no-store'), ('X-Frame-Options', 'DENY')): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def here(self): return self.headers.get('Host') in (f'127.0.0.1:{PORT}', f'localhost:{PORT}')
    def do_GET(self):
        if not self.here(): return self.send(403, {'error': 'Refused'})
        if self.path == '/hello': return self.send(200, {'app': 'Bambu Tuner', 'version': VERSION})
        f = {'/': 'index.html', '/tuner.js': 'tuner.js', '/profiles.js': 'profiles.js'}.get(self.path.split('?')[0])
        if not f: return self.send(404, {'error': 'Not found'})
        with open(os.path.join(HOME if f == 'profiles.js' else HERE, f), 'rb') as h: b = h.read()
        if f == 'index.html': b = b.replace(b'<script src="profiles.js">', b'<script>window.LOCAL=' + json.dumps(TOKEN).encode() + b'</script><script src="profiles.js">')
        self.send(200, b, 'text/html; charset=utf-8' if f == 'index.html' else 'text/javascript; charset=utf-8')
    def do_POST(self):
        if not self.here() or not secrets.compare_digest(self.headers.get('X-Tuner', ''), TOKEN): return self.send(403, {'error': 'This page is out of date. Reload it.'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n > 300 << 20: raise ValueError('That model is over 300 MB')
            body = self.rfile.read(n)
            if self.path == '/api/model':
                ext = self.headers.get('X-Ext', '')
                if ext not in ('stl', '3mf'): raise ValueError('Use an STL or 3MF file')
                i = hashlib.sha256(body).hexdigest()[:16]; models[i] = os.path.join(WORK, i + '.' + ext)
                with open(models[i], 'wb') as f: f.write(body)
                return self.send(200, {'id': i})
            fn = {'/api/setup': setup, '/api/slice': slice_, '/api/install': install, '/api/testprint': testprint, '/api/results': results, '/api/save': save, '/api/photo': photo}.get(self.path)
            if not fn: return self.send(404, {'error': 'Not found'})
            self.send(200, fn(json.loads(body or b'{}')))
        except (ValueError, KeyError, OSError) as e: self.send(400, {'error': str(e) if isinstance(e, ValueError) else f'{type(e).__name__}: {e}'})
        except Exception as e: self.send(500, {'error': f'Something unexpected went wrong ({type(e).__name__}: {e})'})

class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows the default lets two copies share one address
    daemon_threads = True
class Older(Exception): pass
def close_older():  # ends whatever copy of this app holds the address; serve() has already checked that it is one
    r = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True, errors='replace', creationflags=0x08000000)
    for l in r.stdout.splitlines():
        w = l.split()
        if len(w) == 5 and w[1] == f'127.0.0.1:{PORT}' and w[2] == '0.0.0.0:0' and w[4].isdigit() and int(w[4]) not in (0, 4, os.getpid()):
            subprocess.run(['taskkill', '/F', '/PID', w[4]], capture_output=True, creationflags=0x08000000)
    time.sleep(1)
def serve():
    """Starts the service. Returns (server or None, address); None means this app is already running there."""
    global PORT
    try:  # presets are read from this PC's own Bambu Studio, and again whenever it updates them
        with open(SYS + '.json', encoding='utf-8') as f: ver = json.load(f)['version']
        with open(os.path.join(HOME, 'profiles.js'), encoding='utf-8') as f: head = f.readline(); old = ver not in head or '(layout 5)' not in head
    except OSError: old = True
    if old:
        os.makedirs(HOME, exist_ok=True); tmp = os.path.join(HOME, f'profiles.{os.getpid()}.tmp')
        extract_profiles.build(SYS, tmp); os.replace(tmp, os.path.join(HOME, 'profiles.js'))
    index(); box(); sweep()
    for PORT in range(PORT, PORT + 10):
        url = f'http://127.0.0.1:{PORT}/'
        try: return Server(('127.0.0.1', PORT), H), url
        except OSError: pass
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=3) as r: ours = b'Bambu profile tuner' in r.read(200000)
        except OSError: continue  # some other program is using this port
        if not ours: continue
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + 'hello', timeout=3) as r:
                if json.load(r).get('version') == VERSION: return None, url
        except (OSError, ValueError): pass
        raise Older()
    raise OSError('No free port was found')

if __name__ == '__main__':  # without the window, for testing
    if not locate(): sys.exit('Bambu Studio was not found')
    server, url = serve(); print(url, flush=True)
    try: server and server.serve_forever()
    except KeyboardInterrupt: pass
    finally: stop()
