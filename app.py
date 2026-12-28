"""Bambu Tuner: the small window that finds Bambu Studio, runs the tuner and opens it in the browser."""
import ctypes, os, queue, sys, threading, tkinter as tk, webbrowser
from tkinter import filedialog, ttk
import autotune as A

class App:
    def __init__(self, root):
        self.root, self.q, self.server, self.url = root, queue.Queue(), None, None
        root.title('Bambu Tuner ' + A.VERSION); root.resizable(False, False); root.protocol('WM_DELETE_WINDOW', self.quit)
        try: root.iconbitmap(default=sys.executable if getattr(sys, 'frozen', False) else os.path.join(A.HERE, 'icon.ico'))
        except tk.TclError: pass
        f = ttk.Frame(root, padding=24); f.grid()
        self.title = ttk.Label(f, font=('Segoe UI Semibold', 14)); self.title.grid(sticky='w')
        self.text = ttk.Label(f, font=('Segoe UI', 10), wraplength=400, width=58); self.text.grid(sticky='w', pady=(6, 18))
        row = ttk.Frame(f); row.grid(sticky='w')
        self.main, self.other = ttk.Button(row), ttk.Button(row, text='Quit', command=self.quit)
        self.main.grid(row=0, column=0, padx=(0, 8)); self.other.grid(row=0, column=1)
        self.go()
    def show(self, title, text, label=None, action=None):
        self.title['text'], self.text['text'] = title, text
        if label: self.main.configure(text=label, command=action); self.main.grid(); self.main.focus()
        else: self.main.grid_remove()
    def go(self):
        if not A.locate():
            if A.EXE: return self.show('Presets not found', 'Bambu Studio is here, but its printer presets are missing. Open Bambu Studio once and finish its setup, then try again.', 'Try again', self.go)
            return self.show('Bambu Studio not found', 'Bambu Tuner needs Bambu Studio on this PC. If it is installed, show me where bambu-studio.exe is. If not, install it from bambulab.com and open this again.', 'Find Bambu Studio…', self.find)
        self.show('Starting', 'Reading the presets from your Bambu Studio.')
        threading.Thread(target=self.work, daemon=True).start(); self.root.after(100, self.poll)
    def work(self):
        try: self.q.put(A.serve())
        except Exception as e: self.q.put(e)
    def poll(self):
        try: r = self.q.get_nowait()
        except queue.Empty: return self.root.after(100, self.poll)
        if isinstance(r, A.Older): return self.show('Another version is open', 'An older Bambu Tuner is still running, maybe in the background. Bambu Tuner can close it and carry on. Your test answers are kept.', 'Close it and continue', self.replace)
        if isinstance(r, Exception): return self.show('Bambu Tuner could not start', f'{type(r).__name__}: {r}', 'Try again', self.go)
        self.server, self.url = r
        if not self.server: self.open(); return self.quit()  # already running: just bring up its page
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.show('Bambu Tuner is running', 'Use it in your browser. Keep this window open while you do; closing it stops the tuner.', 'Open in browser', self.open); self.open()
    def replace(self):
        A.close_older(); self.go()
    def open(self):
        if '--no-browser' not in sys.argv: webbrowser.open(self.url)
    def find(self):
        p = filedialog.askopenfilename(title='Find Bambu Studio', filetypes=[('Bambu Studio', 'bambu-studio.exe')])
        if p: A.remember(os.path.normpath(p)); self.go()
    def quit(self):
        self.root.destroy()

def main():
    try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError): pass
    ctypes.windll.kernel32.SetDllDirectoryW(None)  # so Bambu Studio never picks up this program's own libraries
    if getattr(sys, 'frozen', False): A.follow_parent()
    try: root = tk.Tk(); App(root); root.mainloop()
    finally: A.stop()  # ends any slicing still going, clears temporary files and exits
if __name__ == '__main__': main()
