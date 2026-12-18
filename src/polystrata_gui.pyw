"""PolyStrata Control - polished desktop start/stop + model manager for the local LLM."""
import ctypes
import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
import urllib.request
import webbrowser
from pathlib import Path

BASE = Path(r"E:\AI\PolyStrata\terminal")
PYTHON = BASE / ".venv" / "Scripts" / "python.exe"
SERVER = BASE / "serve" / "server.py"
PORT = 8080
HOST_IP = "192.168.18.209"
NO_WINDOW = 0x08000000
NEW_CONSOLE = 0x00000010
LOG = BASE / "strata-gui-server.log"

# ---- theme -----------------------------------------------------------------
BG = "#0d1117"
CARD = "#161b22"
CARD2 = "#161b22"
CARD_HOVER = "#1f2630"
BORDER = "#30363d"
BORDER_HOVER = "#484f58"
FG = "#e6edf3"
FG_SOFT = "#c9d1d9"
MUTED = "#8b949e"
FAINT = "#6e7681"
GREEN = "#2ea043"
GREEN_H = "#3fb950"
GREEN_DARK = "#238636"
RED = "#f85149"
RED_DARK = "#da3633"
AMBER = "#d29922"
BLUE = "#58a6ff"
GRAY = "#30363d"
GRAY_H = "#3d444d"
PILL_BG = "#12261a"
AMBER_BG = "#2b2413"

MODELS = [
    # family, display, download, fit on RTX 2070 SUPER 8 GB + 32 GB RAM, note
    ("lfm25", "LFM2.5-24B-A2B", "11–25 GB", "FITS", "Liquid AI · fast chat, text only"),
    ("qwen36", "Qwen3.6-35B-A3B", "13–23 GB", "FITS", "Qwen MoE · strong coding + vision, fast"),
    ("gemma4", "Gemma 4 26B-A4B", "11–17 GB", "FITS", "Google · multimodal, lightweight"),
    ("flint", "Flint 40B-A2.5B", "18–42 GB", "FITS", "Recursive · built for coding agents"),
    ("clover", "Clover-35B-A3B-Preview", "13–21 GB", "FITS", "DiffuSpace · block-diffusion writing"),
    ("ornith", "Ornith 1.5 35B-A3B", "14–24 GB", "FITS", "Ornith AI · Qwen3.6 arch + vision"),
    ("tiel", "Tiel Coder 35B-A3B", "14–23 GB", "FITS", "Ornith quant · coding agent focus"),
    ("minicpmv", "MiniCPM-V 4.7 35B-A3B", "16–29 GB", "FITS", "OpenBMB · vision focused"),
    ("groot", "Groot 19B-A3B", "12.5–20 GB", "FITS", "Experimental · small active params"),
    ("inkling", "Inkling 2 Mini", "9–18 GB", "FITS", "Thinking Machines · current model"),
    ("qwen4", "Qwen4-35B-A3B", "24.5–62 GB", "TIGHT", "Qwen · newer MoE, heavier RAM use"),
    ("kolibri", "Kolibri 1", "29–48 GB", "TIGHT", "Aleph Alpha · German + English"),
    ("qwen", "Qwen3.8-Flash-Next", "37–188 GB", "TOO BIG", "needs 12 GB+ VRAM and 38 GB+ RAM"),
    ("glm", "GLM 5.3 Flash", "79–114 GB", "NO", "Linux only · needs 32 GB card"),
    ("deepseek", "DeepSeek V4 Flash", "91 GB", "NO", "Linux only · needs 32 GB card"),
    ("hy4-flash", "Hy4-Flash (220B-A12B)", "130–181 GB", "NO", "needs 64 GB RAM"),
]
FIT_COLOR = {"FITS": GREEN_H, "TIGHT": AMBER, "TOO BIG": RED, "NO": RED, "INSTALLED": BLUE}
FIT_BG = {"FITS": "#12261a", "TIGHT": "#2b2413", "TOO BIG": "#2d1416", "NO": "#2d1416", "INSTALLED": "#13233b"}

state = {"running": False, "loading": False, "model": "", "ctx": 0, "vram": (0, 0), "ram_free": 0.0,
         "config": None}
q = queue.Queue()
busy = False


def asset_path(name):
    candidates = []
    try:
        candidates.append(Path(getattr(sys, "_MEIPASS", "")) / name)
    except Exception:
        pass
    try:
        candidates.append(Path(__file__).resolve().parent / name)
    except Exception:
        pass
    try:
        candidates.append(Path(sys.executable).resolve().parent / name)
    except Exception:
        pass
    for p in candidates:
        if p and p.exists():
            return p
    return None


def apply_dark_titlebar(win):
    """Ask DWM for a dark Windows 11 title bar (ignored silently on older builds)."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        if not hwnd:
            hwnd = win.winfo_id()
        dwm = ctypes.windll.dwmapi

        def set_attr(attr, value):
            v = ctypes.c_int(value)
            try:
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
            except Exception:
                pass

        set_attr(20, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 2004+/Win11)
        set_attr(19, 1)  # older builds
        set_attr(35, 0x17110D)  # caption color #0d1117 (COLORREF 0x00BBGGRR)
        set_attr(36, 0xF3EDE6)  # caption text #e6edf3
        set_attr(34, 0x3D3630)  # border color #30363d
    except Exception:
        pass


def scan_configs():
    out = []
    for p in sorted(BASE.glob("strata-*.json")):
        if p.name.endswith(".bak") or ".shared-settings" in p.name:
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if "display_name" in d or "model_name" in d:
                out.append((p, d.get("display_name") or d.get("model_name") or p.stem))
        except Exception:
            pass
    return out


def read_cfg(path=None):
    path = path or state["config"]
    if not path:
        return {}
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def configured_ctx(path=None):
    cfg = read_cfg(path)
    for key in ("context_length", "max_context", "max_model_len", "context"):
        v = cfg.get(key)
        if isinstance(v, (int, float)) and v > 0:
            return int(v)
    args = cfg.get("args") or []
    for i, a in enumerate(args):
        if a in ("--max-context", "--ctx", "--context", "-c") and i + 1 < len(args):
            try:
                return int(args[i + 1])
            except (TypeError, ValueError):
                pass
    return 0


def api_status(path=None):
    cfg = read_cfg(path)
    key = cfg.get("api_key", "")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/models", headers=headers)
        with urllib.request.urlopen(req, timeout=2) as r:
            j = json.loads(r.read().decode())
            d = (j.get("data") or [{}])[0]
            return True, d.get("id", "model"), d.get("context_length") or d.get("max_model_len") or 0
    except Exception:
        return False, "", 0


def free_ram_gb():
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / (1024 ** 3)


def gpu_mem():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=3, creationflags=NO_WINDOW)
        used, total = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
        return int(used) / 1024, int(total) / 1024
    except Exception:
        return 0.0, 0.0


def stop_engine():
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'strata-poly.exe' -or "
          "($_.Name -eq 'python.exe' -and $_.CommandLine -like '*PolyStrata*serve*server.py*') } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)


def start_engine(path):
    logf = open(LOG, "ab")
    subprocess.Popen([str(PYTHON), str(SERVER), "--engine", "strata", "--config", str(path), "--port", str(PORT)],
                     cwd=str(BASE), stdin=subprocess.DEVNULL, stdout=logf, stderr=logf,
                     creationflags=NO_WINDOW)


def worker_start():
    global busy
    q.put(("state", "LOADING", "Starting the engine and loading the model..."))
    try:
        start_engine(state["config"])
    except Exception as e:
        q.put(("state", "STOPPED", f"Could not start: {e}"))
        busy = False
        return
    for _ in range(150):
        time.sleep(1)
        ok, _, _ = api_status()
        if ok:
            q.put(("state", "RUNNING", ""))
            busy = False
            return
    q.put(("state", "STOPPED", "Timed out loading (see terminal log)."))
    busy = False


def worker_stop():
    global busy
    q.put(("state", "STOPPING", ""))
    stop_engine()
    for _ in range(20):
        time.sleep(0.4)
        if not api_status()[0]:
            break
    q.put(("state", "STOPPED", ""))
    busy = False


def worker_restart():
    global busy
    q.put(("state", "STOPPING", "Restarting..."))
    stop_engine()
    for _ in range(20):
        time.sleep(0.4)
        if not api_status()[0]:
            break
    busy = False
    worker_start()


def poll_loop():
    while True:
        ok, model, ctx = api_status()
        used, total = gpu_mem() if ok else (0.0, 0.0)
        q.put(("poll", ok, model, ctx, used, total, free_ram_gb()))
        time.sleep(2)


def run_async(fn):
    global busy
    if busy:
        return
    busy = True
    threading.Thread(target=fn, daemon=True).start()


# ---- canvas widgets --------------------------------------------------------
def _round_rect_points(x1, y1, x2, y2, r):
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def draw_round_rect(canvas, x1, y1, x2, y2, r, **kw):
    if x2 <= x1 or y2 <= y1:
        return None
    kw.setdefault("smooth", True)
    kw.setdefault("splinesteps", 24)
    return canvas.create_polygon(_round_rect_points(x1, y1, x2, y2, r), **kw)


def draw_icon(canvas, kind, x, cy, color):
    if kind == "play":
        canvas.create_polygon(x + 2, cy - 5, x + 2, cy + 5, x + 10, cy, fill=color, outline="")
    elif kind == "stop":
        canvas.create_rectangle(x + 2, cy - 5, x + 10, cy + 5, fill=color, outline="")
    elif kind == "restart":
        canvas.create_arc(x, cy - 6, x + 12, cy + 6, start=55, extent=280,
                          style="arc", outline=color, width=2)
        canvas.create_polygon(x + 12, cy - 7, x + 12, cy - 1, x + 7, cy - 4, fill=color, outline="")
    elif kind == "external":
        canvas.create_line(x, cy + 1, x, cy + 7, x + 8, cy + 7, fill=color, width=2)
        canvas.create_line(x + 4, cy - 6, x + 11, cy - 6, fill=color, width=2)
        canvas.create_line(x + 11, cy - 6, x + 11, cy + 1, fill=color, width=2)
        canvas.create_line(x + 5, cy + 1, x + 11, cy - 6, fill=color, width=2)
    elif kind == "copy":
        canvas.create_rectangle(x + 1, cy - 6, x + 9, cy + 3, outline=color, width=1)
        canvas.create_rectangle(x + 4, cy - 3, x + 12, cy + 6, outline=color, width=1)
    elif kind == "cube":
        pts = [(x + 6, cy - 6), (x + 12, cy - 2.5), (x + 12, cy + 3.5),
               (x + 6, cy + 7), (x, cy + 3.5), (x, cy - 2.5)]
        canvas.create_polygon(pts, outline=color, fill="", width=1)
        canvas.create_line(x + 6, cy - 6, x + 6, cy + 0.5, fill=color, width=1)
        canvas.create_line(x + 6, cy + 0.5, x + 0.5, cy + 3.5, fill=color, width=1)
        canvas.create_line(x + 6, cy + 0.5, x + 11.5, cy + 3.5, fill=color, width=1)


class RoundedCard(tk.Canvas):
    def __init__(self, parent, fill=CARD, outline=BORDER, radius=14, pad_x=22, pad_y=16, outer_bg=BG):
        super().__init__(parent, bg=outer_bg, highlightthickness=0, bd=0, height=pad_y * 2 + 2)
        self.fill = fill
        self.outline = outline
        self.radius = radius
        self.pad_x = pad_x
        self.pad_y = pad_y
        self._last_h = None
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad_x, pad_y, anchor="nw", window=self.inner)
        self.bind("<Configure>", self._on_canvas)
        self.inner.bind("<Configure>", self._on_inner)

    def _on_inner(self, _event=None):
        req = self.inner.winfo_reqheight() + 2 * self.pad_y
        if req < 2 * self.pad_y + 2:
            req = 2 * self.pad_y + 2
        if self._last_h != req:
            self._last_h = req
            self.configure(height=req)

    def _on_canvas(self, event):
        w, h = event.width, event.height
        if w < 2 or h < 2:
            return
        self.delete("bg")
        draw_round_rect(self, 1, 1, w - 1, h - 1, self.radius, fill=self.fill,
                        outline=self.outline, width=1, tags="bg")
        self.tag_lower("bg")
        self.coords(self._win, self.pad_x, self.pad_y)
        self.itemconfigure(self._win, width=max(1, w - 2 * self.pad_x),
                           height=max(1, h - 2 * self.pad_y))


class CanvasButton(tk.Canvas):
    def __init__(self, parent, text="", command=None, bg=CARD, hover=None, fg=FG,
                 border=BORDER, hover_border=None, height=44, width=None, radius=10,
                 font=("Segoe UI", 10), icon=None, icon_color=None, outer_bg=BG):
        kw = dict(height=height, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        if width is not None:
            kw["width"] = width
        super().__init__(parent, **kw)
        self.text = text
        self.command = command
        self.bg = bg
        self.hover = hover or CARD_HOVER
        self.fg = fg
        self.border = border
        self.hover_border = hover_border or self.border
        self.radius = radius
        self.font = font
        self.icon = icon
        self.icon_color = icon_color
        self._font = tkfont.Font(font=font)
        self._enabled = True
        self._inside = False
        self._pressed = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if self._enabled else "")
        self._draw()

    def _on_enter(self, _e):
        self._inside = True
        if self._enabled:
            self._draw()

    def _on_leave(self, _e):
        self._inside = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e):
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _on_release(self, _e):
        was_pressed = self._pressed
        self._pressed = False
        if not self._enabled:
            return
        self._draw()
        if was_pressed and self._inside and self.command:
            self.command()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 2)
        h = max(self.winfo_height(), 2)
        if self._enabled:
            fill = self.bg
            border = self.border
            fg = self.fg
            if self._inside:
                fill = self.hover
                border = self.hover_border
            if self._pressed:
                fill = self.hover
                border = self.hover_border
            icon_c = self.icon_color or fg
        else:
            fill = "#12161c"
            border = "#21262d"
            fg = FAINT
            icon_c = FAINT
        draw_round_rect(self, 1, 1, w - 1, h - 1, self.radius,
                        fill=fill, outline=border, width=1)
        text_w = self._font.measure(self.text) if self.text else 0
        icon_w = 14 if self.icon else 0
        gap = 8 if (self.icon and self.text) else 0
        total = icon_w + gap + text_w
        x = (w - total) / 2.0
        cy = h / 2.0
        if self.icon:
            draw_icon(self, self.icon, x, cy, icon_c)
            x += icon_w + gap
        if self.text:
            self.create_text(x, cy, text=self.text, anchor="w", fill=fg, font=self.font)


class StatusDot(tk.Canvas):
    def __init__(self, parent, outer_bg=CARD, size=16):
        super().__init__(parent, width=size, height=size, bg=outer_bg,
                         highlightthickness=0, bd=0)
        self._size = size
        self.set_color(GREEN_H)

    def set_color(self, color):
        s = self._size
        self.delete("all")
        self.create_oval(s * 0.18, s * 0.18, s * 0.82, s * 0.82, fill=color, outline="")


class StatusPill(tk.Canvas):
    PILL_COLORS = {
        "RUNNING": (PILL_BG, GREEN_DARK, GREEN_H, FG),
        "STOPPED": (CARD, BORDER, FAINT, FG_SOFT),
        "LOADING": (AMBER_BG, "#9e6a03", AMBER, FG),
        "STOPPING": (AMBER_BG, "#9e6a03", AMBER, FG),
    }

    def __init__(self, parent, outer_bg=BG, font=("Segoe UI", 10, "bold")):
        super().__init__(parent, width=110, height=34, bg=outer_bg,
                         highlightthickness=0, bd=0)
        self._font = tkfont.Font(font=font)
        self._status = "STOPPED"
        self.bind("<Configure>", lambda e: self._draw())

    def set_status(self, status):
        self._status = status
        tw = self._font.measure(status.capitalize())
        self.configure(width=max(108, 48 + tw))
        self._draw()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), int(float(self.cget("width"))))
        h = max(self.winfo_height(), 34)
        status = self._status.upper()
        fill, border, dot, fg = self.PILL_COLORS.get(status, self.PILL_COLORS["STOPPED"])
        draw_round_rect(self, 1, 1, w - 1, h - 1, (h - 2) / 2.0,
                        fill=fill, outline=border, width=1)
        cy = h / 2.0
        self.create_oval(13, cy - 5, 23, cy + 5, fill=dot, outline="")
        self.create_text(31, cy, text=status.capitalize(), anchor="w", fill=fg, font=self._font)


class SegmentedBar(tk.Canvas):
    def __init__(self, parent, segments=10, height=10, bg=CARD, fill=GREEN_H,
                 empty="#30363d", danger=RED):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0)
        self.segments = segments
        self.fill = fill
        self.empty = empty
        self.danger = danger
        self.frac = 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, frac):
        self.frac = max(0.0, min(1.0, frac))
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 4 or h < 2:
            return
        n = self.segments
        gap = 4
        sw = max(1.0, (w - gap * (n - 1)) / n)
        filled = round(self.frac * n)
        color = self.danger if self.frac > 0.9 else self.fill
        for i in range(n):
            x1 = i * (sw + gap)
            x2 = x1 + sw
            draw_round_rect(self, x1, 0, x2, h, min(3, h / 2.0),
                            fill=color if i < filled else self.empty, outline="")


class LogoMark(tk.Canvas):
    def __init__(self, parent, size=38, outer_bg=BG):
        super().__init__(parent, width=size, height=size, bg=outer_bg,
                         highlightthickness=0, bd=0)
        s = size
        cx = s / 2.0
        layers = [("#2f6f8f", 0.70), ("#1f7a43", 0.53), ("#3fb950", 0.36)]
        for color, bottom in layers:
            top = bottom - 0.34
            pts = [(cx, s * top), (s * 0.94, s * (top + 0.17)),
                   (cx, s * bottom), (s * 0.06, s * (top + 0.17))]
            self.create_polygon(pts, fill=color, outline="")


class ModelSelector(tk.Canvas):
    def __init__(self, parent, values, value, on_select, width=340, height=42,
                 outer_bg=BG, font=("Segoe UI", 11)):
        super().__init__(parent, width=width, height=height, bg=outer_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.values = list(values)
        self.value = value
        self.on_select = on_select
        self._font = tkfont.Font(font=font)
        self._top = None
        self._lb = None
        self._root_bind = None
        self._opened_at = 0.0
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", lambda e: self.toggle())

    def set_value(self, value):
        self.value = value
        self._draw()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 2)
        h = max(self.winfo_height(), 2)
        draw_round_rect(self, 1, 1, w - 1, h - 1, 10, fill=CARD2, outline=BORDER, width=1)
        maxw = w - 44
        text = self.value
        if self._font.measure(text) > maxw:
            while len(text) > 1 and self._font.measure(text + "…") > maxw:
                text = text[:-1]
            text += "…"
        self.create_text(14, h / 2.0, text=text, anchor="w", fill=FG, font=self._font)
        cx = w - 21
        cy = h / 2.0
        self.create_line(cx - 5, cy - 2, cx, cy + 3, fill=MUTED, width=2)
        self.create_line(cx, cy + 3, cx + 5, cy - 2, fill=MUTED, width=2)

    def toggle(self):
        if self._top is not None:
            self.close()
        else:
            self.open()

    def open(self):
        if self._top is not None:
            return
        w = max(self.winfo_width(), 240)
        rows = min(len(self.values), 8)
        rh = 30
        h = rows * rh + 10
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 4
        if y + h > self.winfo_screenheight() - 10:
            y = max(10, self.winfo_rooty() - h - 4)
        top = tk.Toplevel(self)
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg=BORDER)
        top.attributes("-topmost", True)
        holder = tk.Frame(top, bg=CARD2)
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        lb = tk.Listbox(holder, bg=CARD2, fg=FG, selectbackground="#1f6feb",
                        selectforeground="#ffffff", activestyle="none",
                        highlightthickness=0, bd=0, font=("Segoe UI", 11),
                        exportselection=False)
        for v in self.values:
            lb.insert("end", "  " + v)
        lb.pack(fill="both", expand=True)
        try:
            idx = self.values.index(self.value)
            lb.selection_set(idx)
            lb.activate(idx)
            lb.see(idx)
        except ValueError:
            pass
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.deiconify()
        top.update_idletasks()
        top.lift()
        self._top, self._lb = top, lb
        self._opened_at = time.time()
        lb.bind("<ButtonRelease-1>", self._pick)
        lb.bind("<Return>", self._pick_key)
        lb.bind("<Escape>", lambda e: (self.close(), "break")[1])
        lb.bind("<FocusOut>", self._focus_out)
        lb.bind("<MouseWheel>", self._wheel)
        self._root_bind = self.winfo_toplevel().bind("<Button-1>", self._root_click, add="+")
        try:
            top.focus_force()
            lb.focus_set()
        except Exception:
            pass

    def close(self):
        if self._top is None:
            return
        try:
            if self._root_bind is not None:
                self.winfo_toplevel().unbind("<Button-1>", self._root_bind)
        except Exception:
            pass
        self._root_bind = None
        top, self._top, self._lb = self._top, None, None
        try:
            top.destroy()
        except Exception:
            pass

    def _focus_out(self, _event=None):
        if self._top is not None and time.time() - self._opened_at > 0.25:
            self.close()

    def _wheel(self, event):
        if self._lb is not None:
            self._lb.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _root_click(self, event):
        if self._top is None:
            return
        if event.widget is self:
            return
        try:
            if str(event.widget).startswith(str(self._top)):
                return
        except Exception:
            pass
        self.close()

    def _pick(self, _event=None):
        if self._lb is None:
            return
        sel = self._lb.curselection()
        if sel:
            name = self.values[sel[0]]
            if name != self.value:
                self.value = name
                self._draw()
                self.on_select(name)
        self.close()

    def _pick_key(self, _event=None):
        if self._lb is None:
            return "break"
        sel = self._lb.curselection()
        if not sel:
            idx = self._lb.index("active")
            if idx >= 0:
                sel = (idx,)
        if sel:
            name = self.values[sel[0]]
            if name != self.value:
                self.value = name
                self._draw()
                self.on_select(name)
        self.close()
        return "break"


def label(parent, text="", size=10, color=FG, bg=CARD, weight="normal", **kw):
    return tk.Label(parent, text=text, font=("Segoe UI", size, weight), bg=bg, fg=color, **kw)


# ---- main app ---------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title("PolyStrata")
        root.geometry("700x592")
        root.resizable(False, False)
        root.configure(bg=BG)
        icon = asset_path("polystrata.ico")
        if icon:
            try:
                root.iconbitmap(default=str(icon))
            except Exception:
                pass

        cfgs = scan_configs()
        preferred = BASE / "strata-inkling-ud-q3_k_xl.json"
        state["config"] = next((p for p, _ in cfgs if p == preferred), cfgs[0][0] if cfgs else preferred)
        self.cfg_names = {name: path for path, name in cfgs}
        self.names = list(self.cfg_names.keys()) or ["(no model installed)"]

        # header
        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=30, pady=(20, 16))
        LogoMark(head, size=38, outer_bg=BG).pack(side="left")
        label(head, "PolyStrata", 22, FG, BG, "bold").pack(side="left", padx=(12, 0))
        divider = tk.Frame(head, bg=BORDER, width=1, height=24)
        divider.pack(side="left", padx=16)
        label(head, "Local AI", 12, MUTED, BG).pack(side="left")
        self.pill = StatusPill(head, outer_bg=BG)
        self.pill.pack(side="right")
        self.pill.set_status("STOPPED")

        # model selector
        row = tk.Frame(root, bg=BG)
        row.pack(fill="x", padx=30, pady=(0, 16))
        label(row, "MODEL", 9, MUTED, BG, "bold").pack(side="left")
        initial_name = self.display_for_config(state["config"])
        self.model_selector = ModelSelector(row, self.names, initial_name, self.on_model_change,
                                            width=340, height=42, outer_bg=BG)
        self.model_selector.pack(side="left", padx=(14, 14))
        self.ctx_lbl = label(row, self.context_text(), 10, FG_SOFT, BG)
        self.ctx_lbl.pack(side="left")

        # status card
        sc = RoundedCard(root, pad_x=22, pad_y=18, radius=14)
        sc.pack(fill="x", padx=30)
        inner = sc.inner
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x")
        self.status_dot = StatusDot(top, outer_bg=CARD)
        self.status_dot.pack(side="left")
        self.status_lbl = label(top, "Stopped", 18, FG, CARD, "bold")
        self.status_lbl.pack(side="left", padx=(8, 0))
        self.msg_lbl = label(top, "", 9, MUTED, CARD)
        self.msg_lbl.pack(side="left", padx=(12, 0))

        gpu_row = tk.Frame(inner, bg=CARD)
        gpu_row.pack(fill="x", pady=(14, 0))
        label(gpu_row, "GPU memory", 10, FG_SOFT, CARD).pack(side="left")
        self.vram_lbl = label(gpu_row, "—", 10, FG, CARD)
        self.vram_lbl.pack(side="right")

        self.bar = SegmentedBar(inner, segments=10, height=10, bg=CARD)
        self.bar.pack(fill="x", pady=(10, 9))

        self.ram_lbl = label(inner, "System RAM free: —", 10, FG_SOFT, CARD)
        self.ram_lbl.pack(anchor="w")

        # controls
        btns = tk.Frame(root, bg=BG)
        btns.pack(fill="x", padx=30, pady=(14, 14))
        for col in range(3):
            btns.grid_columnconfigure(col, weight=1, uniform="controls")
        btn_font = ("Segoe UI", 11, "bold")
        self.b_start = CanvasButton(btns, "Start", command=self.on_start, icon="play",
                                    bg=GREEN, hover=GREEN_H, fg="#ffffff",
                                    border=GREEN, hover_border=GREEN_H, height=46,
                                    radius=10, font=btn_font)
        self.b_stop = CanvasButton(btns, "Stop", command=lambda: run_async(worker_stop), icon="stop",
                                   bg="#14191f", hover="#261417", fg="#f0f6fc",
                                   border=RED, hover_border="#ff7b72", height=46,
                                   radius=10, font=btn_font)
        self.b_restart = CanvasButton(btns, "Restart", command=lambda: run_async(worker_restart), icon="restart",
                                      bg="#1b212a", hover=CARD_HOVER, fg=FG,
                                      border=BORDER, hover_border=BORDER_HOVER, height=46,
                                      radius=10, font=btn_font)
        self.b_start.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.b_stop.grid(row=0, column=1, sticky="ew", padx=6)
        self.b_restart.grid(row=0, column=2, sticky="ew", padx=(6, 0))

        # endpoints card
        ec = RoundedCard(root, pad_x=22, pad_y=16, radius=14)
        ec.pack(fill="x", padx=30)
        ep = ec.inner
        ep.grid_columnconfigure(1, weight=1)
        lbl_font = ("Segoe UI", 8, "bold")
        ep_copy = dict(bg=CARD2, hover=CARD_HOVER, fg=FG_SOFT, border=BORDER,
                       hover_border=BORDER_HOVER, width=30, height=26, radius=7)
        tk.Label(ep, text="LOCAL API", font=lbl_font, bg=CARD, fg=MUTED).grid(row=0, column=0, sticky="w")
        label(ep, self.local_api_url(), 10, FG, CARD).grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.copy_local_btn = CanvasButton(ep, "", command=self.copy_local_api, icon="copy", **ep_copy)
        self.copy_local_btn.grid(row=0, column=2, sticky="e", padx=(10, 0))
        tk.Label(ep, text="LAN API", font=lbl_font, bg=CARD, fg=MUTED).grid(row=1, column=0, sticky="w", pady=(8, 0))
        label(ep, f"{self.lan_api_url()}   ·   Bearer key", 10, FG, CARD).grid(
            row=1, column=1, sticky="w", padx=(14, 0), pady=(8, 0))
        self.copy_lan_btn = CanvasButton(ep, "", command=self.copy_lan_api, icon="copy", **ep_copy)
        self.copy_lan_btn.grid(row=1, column=2, sticky="e", padx=(10, 0), pady=(8, 0))
        tk.Label(ep, text="API KEY", font=lbl_font, bg=CARD, fg=MUTED).grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.key_lbl = label(ep, "••••••••••••••••••••", 10, FG_SOFT, CARD)
        self.key_lbl.grid(row=2, column=1, sticky="w", padx=(14, 0), pady=(8, 0))
        self.copy_icon_btn = CanvasButton(ep, "", command=self.copy_key, icon="copy", **ep_copy)
        self.copy_icon_btn.grid(row=2, column=2, sticky="e", padx=(10, 0), pady=(8, 0))

        # footer
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", padx=30, pady=(16, 20))
        for col in range(4):
            foot.grid_columnconfigure(col, weight=1, uniform="footer")
        foot_font = ("Segoe UI", 10)
        foot_btn = dict(bg="#141a22", hover=CARD_HOVER, fg=FG, border=BORDER,
                        hover_border=BORDER_HOVER, height=40, radius=10, font=foot_font)
        self.b_monitor = CanvasButton(foot, "Open Monitor", self.open_monitor, icon="external", **foot_btn)
        self.b_copy = CanvasButton(foot, "Copy API Key", self.copy_key, icon="copy", **foot_btn)
        self.b_copy_all = CanvasButton(foot, "Copy All", self.copy_all, icon="copy", **foot_btn)
        self.b_models = CanvasButton(foot, "Models…", self.open_models, icon="cube", **foot_btn)
        self.b_monitor.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.b_copy.grid(row=0, column=1, sticky="ew", padx=4)
        self.b_copy_all.grid(row=0, column=2, sticky="ew", padx=4)
        self.b_models.grid(row=0, column=3, sticky="ew", padx=(4, 0))

        self.apply_status("STOPPED")
        self.set_buttons("STOPPED")
        self.root.after(120, lambda: apply_dark_titlebar(self.root))
        self.root.after(120, self.pump)
        threading.Thread(target=poll_loop, daemon=True).start()

    # -- helpers
    def display_for_config(self, path):
        for name, p in self.cfg_names.items():
            if p == path:
                return name
        return "(no model installed)"

    def cfg(self):
        return read_cfg(state["config"])

    def context_text(self):
        ctx = state.get("ctx") or configured_ctx()
        return f"{int(ctx):,} token context" if ctx else "token context unknown"

    def update_ctx(self, running_ctx=0):
        if running_ctx:
            state["ctx"] = running_ctx
        self.ctx_lbl.config(text=self.context_text())

    def apply_status(self, st, msg=None):
        st = st.upper()
        colors = {"RUNNING": GREEN_H, "STOPPED": FAINT, "LOADING": AMBER, "STOPPING": AMBER}
        self.pill.set_status(st)
        self.status_dot.set_color(colors.get(st, FAINT))
        self.status_lbl.config(text=st.capitalize())
        if msg is not None:
            self.msg_lbl.config(text=msg, fg=(AMBER if st in ("LOADING", "STOPPING") else MUTED))

    def set_buttons(self, st):
        is_busy = st in ("LOADING", "STOPPING")
        for b in (self.b_start, self.b_stop, self.b_restart):
            b.set_enabled(not is_busy)

    def on_start(self):
        if state["running"] and not busy:
            self.msg_lbl.config(text="Already running", fg=MUTED)
            return
        run_async(worker_start)

    def open_monitor(self):
        webbrowser.open(f"http://127.0.0.1:{PORT}/")

    def local_api_url(self):
        return f"http://127.0.0.1:{PORT}/v1"

    def lan_api_url(self):
        return f"http://{HOST_IP}:{PORT}/v1"

    def api_key(self):
        return self.cfg().get("api_key", "")

    def copy_text(self, text, what):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()
        self.msg_lbl.config(text=f"{what} copied to clipboard", fg=GREEN_H)

        def reset_msg():
            if self.msg_lbl.cget("text").startswith(f"{what} copied"):
                self.msg_lbl.config(text="", fg=MUTED)

        self.root.after(2500, reset_msg)

    def copy_key(self):
        self.copy_text(self.api_key(), "API key")

    def copy_local_api(self):
        self.copy_text(self.local_api_url(), "Local API URL")

    def copy_lan_api(self):
        self.copy_text(self.lan_api_url(), "LAN API URL")

    def copy_all(self):
        text = "\n".join([
            f"Local API: {self.local_api_url()}",
            f"LAN API: {self.lan_api_url()}",
            f"API Key: {self.api_key()}",
            f"Monitor: http://127.0.0.1:{PORT}/",
        ])
        self.copy_text(text, "All endpoints")

    def on_model_change(self, name):
        path = self.cfg_names.get(name)
        if not path or path == state["config"]:
            return
        state["config"] = path
        state["ctx"] = 0
        self.update_ctx()
        if state["running"] and not busy:
            run_async(worker_restart)
        else:
            state["model"] = ""
            self.msg_lbl.config(text=f"Selected {name}", fg=MUTED)

    # -- queue pump
    def pump(self):
        try:
            while True:
                item = q.get_nowait()
                if item[0] == "state":
                    _, st, msg = item
                    state["loading"] = st in ("LOADING", "STOPPING")
                    if st == "RUNNING":
                        state["running"] = True
                    elif st == "STOPPED":
                        state["running"] = False
                    self.apply_status(st, msg)
                    self.update_ctx()
                    self.set_buttons(st)
                elif item[0] == "poll":
                    _, ok, model, ctx, used, total, ram = item
                    state["running"] = ok
                    state["model"] = model if ok else ""
                    state["vram"], state["ram_free"] = (used, total), ram
                    if not state["loading"]:
                        st = "RUNNING" if ok else "STOPPED"
                        self.apply_status(st)
                        self.set_buttons(st)
                    if ok:
                        self.update_ctx(ctx or configured_ctx())
                    else:
                        state["ctx"] = 0
                        self.update_ctx()
                    if total > 0:
                        frac = max(0.0, min(1.0, used / total))
                        self.bar.set(frac)
                        self.vram_lbl.config(text=f"{used:.1f} / {total:.1f} GB")
                    else:
                        self.bar.set(0.0)
                        self.vram_lbl.config(text="—")
                    self.ram_lbl.config(text=f"System RAM free: {ram:.1f} GB of 31.9 GB")
        except queue.Empty:
            pass
        self.root.after(200, self.pump)

    # -- models window
    def open_models(self):
        win = tk.Toplevel(self.root)
        win.title("PolyStrata — Models")
        win.configure(bg=BG)
        win.geometry("760x690")
        win.minsize(660, 500)
        win.transient(self.root)
        win.after(120, lambda: apply_dark_titlebar(win))

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=26, pady=(20, 4))
        label(head, "Supported models", 16, FG, BG, "bold").pack(side="left")
        label(win, "Fit is estimated for this PC: RTX 2070 SUPER 8 GB · 32 GB RAM · Windows 11. "
                   "PolyStrata loads one model at a time — stop the running model before switching. "
                   "Install opens PolyStrata's setup console to pick size and context.",
              9, MUTED, BG, wraplength=700, justify="left").pack(anchor="w", padx=26, pady=(2, 0))

        body_wrap = tk.Frame(win, bg=BG)
        body_wrap.pack(fill="both", expand=True, padx=26, pady=(14, 8))
        canvas = tk.Canvas(body_wrap, bg=BG, highlightthickness=0, bd=0)
        scroll = ttk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview,
                               style="Dark.Vertical.TScrollbar")
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(canvas, bg=BG)
        body_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(body_id, width=e.width))

        installed_cfgs = scan_configs()
        installed_names = {p.name for p, _ in installed_cfgs}
        for fam, name, size, fit, note in MODELS:
            rowcard = RoundedCard(body, pad_x=14, pad_y=11, radius=10)
            rowcard.pack(fill="x", pady=(0, 8), padx=(0, 10))
            row = rowcard.inner
            left = tk.Frame(row, bg=CARD)
            left.pack(side="left", fill="x", expand=True)
            label(left, name, 11, FG, CARD, "bold").pack(anchor="w")
            label(left, f"{note}   ·   download {size}", 9, MUTED, CARD).pack(anchor="w", pady=(2, 0))
            inst = any(f"strata-{fam}" in n or (fam == "qwen" and "qwen4" not in n and "strata-qwen-" in n)
                       for n in installed_names)
            if fam == "inkling" and any("inkling" in n for n in installed_names):
                inst = True
            badge_key = "INSTALLED" if inst else fit
            badge = tk.Label(row, text=badge_key, font=("Segoe UI", 8, "bold"),
                             bg=FIT_BG.get(badge_key, CARD2), fg=FIT_COLOR.get(badge_key, MUTED),
                             padx=8, pady=3)
            badge.pack(side="right", padx=(8, 0))
            if inst:
                label(row, "✓", 11, GREEN_H, CARD, "bold").pack(side="right", padx=(4, 0))
            else:
                CanvasButton(row, "Install…", command=lambda f=fam, n=name: self.launch_setup(f, n),
                             bg=CARD2, hover=CARD_HOVER, fg=FG, border=BORDER,
                             hover_border=BORDER_HOVER, width=94, height=32, radius=8,
                             font=("Segoe UI", 9)).pack(side="right", padx=(10, 0))

        def on_wheel(event):
            canvas.yview_scroll(int(-event.delta / 120), "units")
            return "break"

        win.bind("<MouseWheel>", on_wheel)

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", padx=26, pady=(0, 18))
        foot_btn = dict(bg="#141a22", hover=CARD_HOVER, fg=FG, border=BORDER,
                        hover_border=BORDER_HOVER, height=36, width=96, radius=9,
                        font=("Segoe UI", 10))
        CanvasButton(foot, "Close", command=win.destroy, **foot_btn).pack(side="right")
        CanvasButton(foot, "Refresh", command=lambda: (win.destroy(), self.open_models()),
                     **foot_btn).pack(side="right", padx=(0, 8))

    def launch_setup(self, family, name):
        subprocess.Popen(["cmd.exe", "/c", "START-HERE.bat", "--setup", "--family", family],
                         cwd=str(BASE.parent), creationflags=NEW_CONSOLE)


def setup_styles():
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Dark.Vertical.TScrollbar", gripcount=0, background=GRAY,
                    darkcolor=BG, lightcolor=BG, troughcolor=BG, bordercolor=BG,
                    arrowcolor=MUTED, relief="flat")
    style.map("Dark.Vertical.TScrollbar", background=[("active", BORDER_HOVER)])
    style.layout("Dark.Vertical.TScrollbar", [
        ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})
        ]})
    ])


if __name__ == "__main__":
    root = tk.Tk()
    setup_styles()
    App(root)
    root.mainloop()
