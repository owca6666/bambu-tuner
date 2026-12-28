"""Makes dist/Bambu Tuner.exe. Needs: pip install pyinstaller"""
import os, struct, sys, zlib
import PyInstaller.__main__
os.chdir(os.path.dirname(os.path.abspath(__file__)))
def icon(n):  # three sliders on a dark tile, drawn at 4x and averaged
    k = 4; N = n * k; bars = [(.28, .68), (.5, .36), (.72, .56)]
    def px(x, y):
        x, y = (x + .5) / N, (y + .5) / N; c = .2; dx, dy = max(c - x, x - 1 + c, 0), max(c - y, y - 1 + c, 0)
        if dx * dx + dy * dy > c * c: return (0, 0, 0, 0)
        for by, at in bars:
            if (x - at) ** 2 + (y - by) ** 2 < .0072: return (255, 255, 255, 255)
            if abs(y - by) < .03 and .16 < x < .84: return (255, 104, 148, 255) if x < at else (110, 104, 84, 255)
        return (50, 42, 6, 255)
    big = [[px(x, y) for x in range(N)] for y in range(N)]; out = b''
    for y in range(n):
        out += b'\0'
        for x in range(n):
            s = [big[y * k + j][x * k + i] for i in range(k) for j in range(k)]; a = sum(p[3] for p in s)
            out += bytes([*(round(sum(p[c] * p[3] for p in s) / a) if a else 0 for c in range(3)), round(a / k / k)])
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 6, 0, 0, 0)) + ch(b'IDAT', zlib.compress(out, 9)) + ch(b'IEND', b'')
sizes = [16, 24, 32, 48, 256]; pics = [icon(n) for n in sizes]; at = 6 + 16 * len(sizes)
with open('icon.ico', 'wb') as f:
    f.write(struct.pack('<HHH', 0, 1, len(sizes)))
    for n, p in zip(sizes, pics): f.write(struct.pack('<BBBBHHII', n % 256, n % 256, 0, 0, 1, 32, len(p), at)); at += len(p)
    f.write(b''.join(pics))
work = sys.argv[1] if len(sys.argv) > 1 else 'build'
PyInstaller.__main__.run(['app.py', '--name', 'Bambu Tuner', '--onefile', '--windowed', '--noconfirm', '--clean', '--log-level', 'WARN', '--icon', os.path.abspath('icon.ico'),
    '--add-data', os.path.abspath('index.html') + ';.', '--add-data', os.path.abspath('tuner.js') + ';.', '--workpath', work, '--specpath', work, '--distpath', 'dist'])
