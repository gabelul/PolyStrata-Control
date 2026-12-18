"""PolyStrata Control - polished desktop start/stop + model manager for the local LLM."""
import base64
import ctypes
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

BASE = Path(r"E:\AI\PolyStrata\terminal")
DATA_ROOT = BASE.parent.parent / (BASE.parent.name + "-data")
PYTHON = BASE / ".venv" / "Scripts" / "python.exe"
SERVER = BASE / "serve" / "server.py"
DEFAULT_PORT = 8080
DEFAULT_CONTEXT = 32768
CONTEXT_MIN = 1024
CONTEXT_MAX = 1048576
TRAINED_CONTEXT = 262144
CONTEXT_BYTES_PER_TOKEN = 32768  # PolyStrata Inkling 2 Mini: 32 KiB attention rows per context token
CONTEXT_BASE_VRAM_GB = 3.6        # PolyStrata setup estimate beside experts at a 32K context (UD-Q3_K_XL)
PORT = DEFAULT_PORT
HOST_IP = "192.168.18.209"
NO_WINDOW = 0x08000000
NEW_CONSOLE = 0x00000010
LOG = BASE / "strata-gui-server.log"
SETTINGS_FILE = Path(os.environ.get("APPDATA", str(Path.home()))) / "PolyStrata-Control" / "settings.json"


def read_settings():
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def valid_port(value):
    return isinstance(value, int) and 1024 <= value <= 65535


def load_port():
    try:
        port = int(read_settings().get("port", DEFAULT_PORT))
    except Exception:
        return DEFAULT_PORT
    return port if valid_port(port) else DEFAULT_PORT


def save_port(port):
    global PORT
    data = read_settings()
    data["port"] = int(port)
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass
    PORT = int(port)


def port_available(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", int(port)))
        return True
    except OSError:
        return False
    finally:
        s.close()


def update_firewall_async(port):
    """Ask Windows (one UAC prompt) to move the PolyStrata inbound rule to the new port."""
    if os.name != "nt":
        return

    def run():
        inner = (
            "Get-NetFirewallRule -DisplayName 'PolyStrata*' -ErrorAction SilentlyContinue | "
            "Remove-NetFirewallRule -ErrorAction SilentlyContinue; "
            f"New-NetFirewallRule -DisplayName 'PolyStrata {int(port)}' -Direction Inbound "
            f"-Action Allow -Protocol TCP -LocalPort {int(port)} -Profile Any | Out-Null"
        )
        encoded = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
        outer = (
            "Start-Process -FilePath 'powershell.exe' -Verb RunAs -WindowStyle Hidden -Wait "
            "-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand',"
            f"'{encoded}'"
        )
        try:
            subprocess.run(["powershell.exe", "-NoProfile", "-Command", outer],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=NO_WINDOW, timeout=180)
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()


PORT = load_port()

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
FIT_BORDER = {"FITS": "#238636", "TIGHT": "#9e6a03", "TOO BIG": "#7d2b2b", "NO": "#7d2b2b", "INSTALLED": "#238636"}
FAMILY_TAG_PREFIXES = {
    "lfm25": ("lfm25-",),
    "qwen36": ("qwen36-", "qwen36s-"),
    "gemma4": ("gemma4-",),
    "flint": ("flint-",),
    "clover": ("clover-",),
    "ornith": ("ornith-",),
    "tiel": ("tiel-",),
    "minicpmv": ("minicpmv-",),
    "groot": ("groot-",),
    "inkling": ("inkling-",),
    "qwen4": ("qwen4-", "qwen4-gsq-", "qwen4-gsq-swift-"),
    "kolibri": ("kolibri1-", "kolibri-"),
    "qwen": ("qwen-", "qwen3.8-", "swift-", "coder-", "unsloth-", "gyro-", "nvfp4-"),
    "glm": ("glm-", "glm5-"),
    "deepseek": ("dsv4-", "deepseek-"),
    "hy4-flash": ("hy4-",),
}
ASSET_FLAGS = ("--model", "--native", "--draft-model", "--draft-native", "--mmproj", "--projector",
               "--expert-profile", "--tokenizer", "--tokenizer-dir")

state = {"running": False, "loading": False, "model": "", "ctx": 0, "vram": (0, 0), "ram_free": 0.0,
         "config": None, "status": "STOPPED", "status_msg": "", "log_start": 0}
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
        candidates.append(Path(__file__).resolve().parent.parent / "assets" / name)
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


def _cfg_asset_paths(cfg):
    paths = []
    cwd = Path(cfg.get("cwd") or BASE) if isinstance(cfg, dict) else BASE

    def add(raw):
        if not isinstance(raw, str) or not raw.strip():
            return
        try:
            p = Path(raw)
            if not p.is_absolute():
                p = cwd / p
            paths.append(p)
        except (OSError, ValueError):
            pass

    if not isinstance(cfg, dict):
        return paths
    for key in ("tokenizer", "expert_profile", "mmproj", "draft_model", "vision_model"):
        add(cfg.get(key))
    args = cfg.get("args") or []
    for i in range(len(args) - 1):
        if str(args[i]) in ASSET_FLAGS:
            add(args[i + 1])
    return paths


def _managed_unit(path):
    try:
        p = Path(path)
        rel = p.relative_to(DATA_ROOT)
    except (OSError, ValueError):
        return None
    if not rel.parts:
        return None
    group = rel.parts[0].lower()
    if group in ("models", "packs"):
        if len(rel.parts) < 2:
            return None
        return DATA_ROOT / rel.parts[0] / rel.parts[1]
    if len(rel.parts) < 2:
        return None
    return p


def _unit_group(unit):
    try:
        rel = Path(unit).relative_to(DATA_ROOT)
        return rel.parts[0].lower() if rel.parts else ""
    except (OSError, ValueError):
        return ""


def path_size(path):
    p = Path(path)
    try:
        if p.is_symlink() or p.is_file():
            return p.stat().st_size
        total = 0
        for root, _dirs, files in os.walk(p):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
        return total
    except OSError:
        return 0


def fmt_bytes(n):
    n = float(n or 0)
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


def family_of_config(path):
    stem = Path(path).stem.lower()
    tag = stem[len("strata-"):] if stem.startswith("strata-") else stem
    for fam, prefixes in FAMILY_TAG_PREFIXES.items():
        if any(tag.startswith(pref) for pref in prefixes):
            return fam
    return None


def build_delete_plan(config_path):
    """What deleting one installed model would remove: its run config, log and unshared data units."""
    cfg_path = Path(config_path)
    if not cfg_path.exists():
        return None
    cfg = read_cfg(cfg_path)
    if not isinstance(cfg, dict) or not cfg:
        return None

    def keys_of(other_cfg):
        out = set()
        for ref in _cfg_asset_paths(other_cfg):
            unit = _managed_unit(ref)
            if unit is not None:
                out.add(os.path.normcase(str(unit)))
        return out

    own_units = {}
    for ref in _cfg_asset_paths(cfg):
        unit = _managed_unit(ref)
        if unit is not None:
            own_units[os.path.normcase(str(unit))] = unit
    other_keys = set()
    try:
        own_resolved = cfg_path.resolve()
    except OSError:
        own_resolved = cfg_path
    for p, _name in scan_configs():
        try:
            if p.resolve() == own_resolved:
                continue
        except OSError:
            if p == cfg_path:
                continue
        other_keys |= keys_of(read_cfg(p))

    def overlaps(key, others):
        for k in others:
            if key == k or key.startswith(k + os.sep) or k.startswith(key + os.sep):
                return True
        return False

    items = []
    shared = []
    for key, unit in sorted(own_units.items()):
        if not unit.exists():
            continue
        if overlaps(key, other_keys):
            shared.append(unit)
            continue
        group = _unit_group(unit)
        if group == "models":
            item_label = "Model files"
        elif group == "packs":
            item_label = "Tokenizer & model packs"
        else:
            item_label = unit.name
        items.append({"path": unit, "role": "asset", "label": item_label,
                      "kind": "dir" if unit.is_dir() else "file", "size": path_size(unit)})

    log_path = cfg_path.with_suffix(".log")
    items.append({"path": cfg_path, "role": "config", "label": "Run config",
                  "kind": "file", "size": path_size(cfg_path)})
    if log_path.exists():
        items.append({"path": log_path, "role": "log", "label": "Log file",
                      "kind": "file", "size": path_size(log_path)})
    return {
        "config": cfg_path,
        "display_name": cfg.get("display_name") or cfg.get("model_name") or cfg_path.stem,
        "items": items,
        "shared": shared,
        "total_bytes": sum(i["size"] for i in items),
    }


def _remove_path(path):
    p = Path(path)
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def delete_model_plan(plan):
    """Delete asset units first, then the run config and log; stop on asset errors."""
    errors = []
    assets = [i for i in plan["items"] if i["role"] == "asset"]
    for item in assets:
        try:
            _remove_path(item["path"])
        except FileNotFoundError:
            pass
        except Exception as exc:
            errors.append((item["path"], str(exc)))
    if errors:
        detail = "; ".join(f"{Path(p).name}: {msg}" for p, msg in errors)
        raise OSError(f"Could not remove model files ({detail}). The run config was kept.")
    for item in plan["items"]:
        if item["role"] == "asset":
            continue
        try:
            _remove_path(item["path"])
        except FileNotFoundError:
            pass
        except Exception as exc:
            raise OSError(f"Could not remove {item['path'].name}: {exc}")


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


def _set_arg_pair(args, flag, value):
    """Set flag value in an engine args list, or remove the flag when value is None."""
    if flag in args:
        i = args.index(flag)
        if value is None:
            end = i + 2 if i + 1 < len(args) else i + 1
            del args[i:end]
            return
        if i + 1 < len(args):
            args[i + 1] = str(value)
        else:
            args.append(str(value))
    elif value is not None:
        args += [flag, str(value)]


def set_config_context(path, ctx):
    """Write --max-context into a run config's args; add/remove RoPE scaling past 262,144."""
    path = Path(path)
    ctx = int(ctx)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    args = list(cfg.get("args") or [])
    _set_arg_pair(args, "--max-context", ctx)
    if ctx > TRAINED_CONTEXT:
        _set_arg_pair(args, "--rope-scaling", "yarn")
        _set_arg_pair(args, "--rope-scale", f"{ctx / TRAINED_CONTEXT:g}")
    else:
        _set_arg_pair(args, "--rope-scaling", None)
        _set_arg_pair(args, "--rope-scale", None)
    cfg["args"] = args
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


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


def context_fit(ctx):
    """Estimate whether a token context fits this GPU from PolyStrata's Inkling memory profile."""
    if not isinstance(ctx, int) or isinstance(ctx, bool):
        return {"fits": False, "level": "error", "short": "INVALID · enter whole tokens",
                "text": "Enter a whole number of tokens.", "total": 8.0}
    if ctx < CONTEXT_MIN or ctx > CONTEXT_MAX:
        return {"fits": False, "level": "error", "short": f"RANGE · {CONTEXT_MIN:,} to {CONTEXT_MAX:,}",
                "text": f"Enter between {CONTEXT_MIN:,} and {CONTEXT_MAX:,} tokens.", "total": 8.0}
    try:
        total = float(state.get("vram", (0.0, 0.0))[1] or 0.0)
    except Exception:
        total = 0.0
    if total <= 0:
        total = gpu_mem()[1]
    if total <= 0:
        total = 8.0
    extra = (ctx - DEFAULT_CONTEXT) * CONTEXT_BYTES_PER_TOKEN / (1024 ** 3)
    beside = max(0.0, CONTEXT_BASE_VRAM_GB + extra)
    left = total - beside
    ctx_gb = ctx * CONTEXT_BYTES_PER_TOKEN / (1024 ** 3)
    rope = ctx > TRAINED_CONTEXT
    factor = ctx / TRAINED_CONTEXT if rope else 0.0
    base = {"total": total, "left": left, "beside": beside, "ctx_gb": ctx_gb, "rope": rope}
    if left < 0.5:
        return {**base, "fits": False, "level": "error",
                "short": f"TOO BIG · needs {beside:.1f} GB VRAM",
                "text": f"Too big for this {total:.1f} GB GPU: needs about {beside:.1f} GB before experts. Lower the context or use a bigger GPU."}
    if rope:
        return {**base, "fits": True, "level": "warn",
                "short": f"ROPE ×{factor:g} · {left:.1f} GB left for experts",
                "text": f"Fits with scaling: {ctx:,} tokens needs about {beside:.1f} GB before experts, leaving about {left:.1f} GB for experts; adds RoPE yarn ×{factor:g}."}
    if ctx <= DEFAULT_CONTEXT:
        saved = max(0.0, (DEFAULT_CONTEXT - ctx) * CONTEXT_BYTES_PER_TOKEN / (1024 ** 3))
        tail = ("the verified default; keeps the most room for experts." if ctx == DEFAULT_CONTEXT
                else f"frees about {saved:.1f} GB VRAM for experts vs 32K.")
        return {**base, "fits": True, "level": "ok",
                "short": f"FITS · {left:.1f} GB left for experts",
                "text": f"Fits: {ctx:,} tokens, {tail}"}
    if left >= 2.0:
        return {**base, "fits": True, "level": "ok",
                "short": f"FITS · {left:.1f} GB left for experts",
                "text": f"Fits: {ctx:,} tokens, uses about {max(0.0, extra):.1f} GB more VRAM than 32K and leaves about {left:.1f} GB for experts."}
    return {**base, "fits": True, "level": "warn",
            "short": f"TIGHT · {left:.1f} GB left for experts",
            "text": f"Tight: {ctx:,} tokens, uses about {max(0.0, extra):.1f} GB more VRAM than 32K and leaves only about {left:.1f} GB for experts. Expect slower generation; a running engine verifies and rolls back on failure."}


def stop_engine():
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'strata-poly.exe' -or "
          "($_.Name -eq 'python.exe' -and $_.CommandLine -like '*PolyStrata*serve*server.py*') } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)


def tail_log_since(pos, max_bytes=8192):
    """Return new non-empty log lines after byte pos and the updated position."""
    try:
        size = LOG.stat().st_size
        if pos is None or pos < 0 or pos > size:
            pos = max(0, size - 2000)
        with open(LOG, "rb") as f:
            f.seek(pos)
            data = f.read(max_bytes)
            new_pos = f.tell()
        lines = [ln.strip() for ln in data.decode("utf-8", "replace").splitlines() if ln.strip()]
        return lines, new_pos
    except Exception:
        return [], pos


def start_engine(path):
    logf = open(LOG, "ab")
    proc = subprocess.Popen([str(PYTHON), str(SERVER), "--engine", "strata", "--config", str(path), "--port", str(PORT)],
                            cwd=str(BASE), stdin=subprocess.DEVNULL, stdout=logf, stderr=logf,
                            creationflags=NO_WINDOW)
    logf.close()
    return proc


def _stop_and_wait():
    stop_engine()
    for _ in range(20):
        time.sleep(0.4)
        if not api_status()[0]:
            return


def _start_and_wait(timeout_s=150):
    """Start the engine now and poll the API until it reports ready."""
    try:
        state["log_start"] = LOG.stat().st_size if LOG.exists() else 0
    except OSError:
        state["log_start"] = 0
    q.put(("state", "LOADING", "Starting the engine and loading the model..."))
    try:
        proc = start_engine(state["config"])
    except Exception as e:
        return False, 0, f"Could not start: {e}"
    for _ in range(timeout_s):
        time.sleep(1)
        ok, _model, ctx = api_status()
        if ok:
            return True, ctx, ""
        if proc is not None and proc.poll() is not None:
            return False, 0, "Engine exited while starting (see terminal log)."
    return False, 0, "Timed out loading (see terminal log)."


def worker_start():
    global busy
    ok, _ctx, err = _start_and_wait()
    if ok:
        q.put(("state", "RUNNING", ""))
    else:
        q.put(("state", "STOPPED", err))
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
    _stop_and_wait()
    worker_start()


def worker_context_reload(old_ctx, new_ctx, cfg_path):
    """Restart with the new context; verify it through /v1/models and roll back if it fails."""
    global busy
    ctx_changed = bool(new_ctx) and old_ctx != new_ctx
    q.put(("state", "STOPPING", "Restarting engine for new settings..."))
    _stop_and_wait()
    ok, actual, err = _start_and_wait(180)
    if ok and (not ctx_changed or int(actual or 0) == int(new_ctx)):
        q.put(("state", "RUNNING", f"Context {int(new_ctx):,} tokens active" if ctx_changed else ""))
        busy = False
        return
    if ctx_changed:
        detail = err or f"engine reported context {actual or 'unknown'}"
        q.put(("state", "STOPPING", "Restarting engine to restore the previous context..."))
        try:
            set_config_context(cfg_path, old_ctx)
            state["ctx"] = old_ctx
        except Exception as exc:
            q.put(("state", "STOPPED", f"Context {new_ctx:,} failed ({detail}); could not restore config: {exc}"))
            busy = False
            return
        _stop_and_wait()
        ok2, _actual2, err2 = _start_and_wait(180)
        if ok2:
            q.put(("state", "RUNNING", f"Context {new_ctx:,} failed on this machine · restored {old_ctx:,} tokens"))
        else:
            q.put(("state", "STOPPED", f"Context failed and restore did not load: {err2}"))
        busy = False
        return
    q.put(("state", "STOPPED", err or "Engine did not restart cleanly."))
    busy = False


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
    elif kind == "trash":
        canvas.create_line(x + 1, cy - 4, x + 11, cy - 4, fill=color, width=2)
        canvas.create_line(x + 4, cy - 6, x + 8, cy - 6, fill=color, width=2)
        canvas.create_line(x + 3, cy - 4, x + 4, cy + 6, fill=color, width=1)
        canvas.create_line(x + 9, cy - 4, x + 8, cy + 6, fill=color, width=1)
        canvas.create_line(x + 4, cy + 6, x + 8, cy + 6, fill=color, width=1)
        canvas.create_line(x + 5, cy - 1, x + 5, cy + 4, fill=color, width=1)
        canvas.create_line(x + 8, cy - 1, x + 8, cy + 4, fill=color, width=1)
    elif kind == "download":
        canvas.create_line(x + 6, cy - 6, x + 6, cy + 3, fill=color, width=2)
        canvas.create_line(x + 2, cy - 1, x + 6, cy + 3, fill=color, width=2)
        canvas.create_line(x + 10, cy - 1, x + 6, cy + 3, fill=color, width=2)
        canvas.create_line(x + 1, cy + 6, x + 11, cy + 6, fill=color, width=2)
    elif kind == "refresh":
        canvas.create_arc(x + 1, cy - 5, x + 11, cy + 5, start=45, extent=285,
                          style="arc", outline=color, width=2)
        canvas.create_polygon(x + 10, cy - 7, x + 12, cy - 1, x + 6, cy - 3, fill=color, outline="")
    elif kind == "search":
        canvas.create_oval(x + 1, cy - 6, x + 9, cy + 2, outline=color, width=2)
        canvas.create_line(x + 8, cy + 1, x + 12, cy + 5, fill=color, width=2)
    elif kind == "gear":
        canvas.create_oval(x + 3, cy - 4, x + 11, cy + 4, outline=color, width=2)
        canvas.create_oval(x + 6, cy - 1, x + 8, cy + 1, outline=color, width=1)
        for x1, y1, x2, y2 in ((7, cy - 7, 7, cy - 5), (7, cy + 5, 7, cy + 7),
                               (x - 1, cy, x + 1, cy), (x + 13, cy, x + 11, cy),
                               (x + 2.5, cy - 4.5, x + 4, cy - 3), (x + 10, cy - 3, x + 11.5, cy - 4.5),
                               (x + 2.5, cy + 4.5, x + 4, cy + 3), (x + 10, cy + 3, x + 11.5, cy + 4.5)):
            canvas.create_line(x1, y1, x2, y2, fill=color, width=2)


class Badge(tk.Canvas):
    def __init__(self, parent, text, fg=FG, bg=CARD2, outline=None, outer_bg=CARD,
                 font=("Segoe UI", 8, "bold"), pad_x=8, pad_y=3):
        f = tkfont.Font(font=font)
        w = f.measure(text) + pad_x * 2
        h = f.metrics("linespace") + pad_y * 2
        super().__init__(parent, width=w, height=h, bg=outer_bg, highlightthickness=0, bd=0)
        draw_round_rect(self, 1, 1, w - 1, h - 1, min(7, (h - 2) / 2.0),
                        fill=bg, outline=outline or bg, width=1)
        self.create_text(w / 2.0, h / 2.0, text=text, fill=fg, font=font)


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


class FilterChip(CanvasButton):
    def __init__(self, parent, text, command, outer_bg=BG):
        font = ("Segoe UI", 9, "bold")
        width = max(68, tkfont.Font(font=font).measure(text) + 28)
        super().__init__(parent, text, command=command, bg=CARD2, hover=CARD_HOVER,
                         fg=FG_SOFT, border=BORDER, hover_border=BORDER_HOVER,
                         height=34, width=width, radius=9, font=font, outer_bg=outer_bg)
        self.active = False
        self._apply_style()

    def set_active(self, active):
        self.active = bool(active)
        self._apply_style()
        self._draw()

    def _apply_style(self):
        if self.active:
            self.bg, self.hover, self.fg = "#173323", "#1d3b2b", GREEN_H
            self.border, self.hover_border = GREEN_DARK, GREEN_H
        else:
            self.bg, self.hover, self.fg = CARD2, CARD_HOVER, FG_SOFT
            self.border, self.hover_border = BORDER, BORDER_HOVER


class StatusDot(tk.Canvas):
    def __init__(self, parent, outer_bg=CARD, size=16):
        super().__init__(parent, width=size, height=size, bg=outer_bg,
                         highlightthickness=0, bd=0)
        self._size = size
        self._color = GREEN_H
        self._pulse = False
        self._pulse_i = 0
        self._job = None
        self._draw()

    def set_color(self, color):
        self._color = color
        self._draw()

    def set_pulse(self, active):
        active = bool(active)
        if active == self._pulse:
            return
        self._pulse = active
        if active:
            self._pulse_i = 0
            self._tick()
        else:
            if self._job is not None:
                try:
                    self.after_cancel(self._job)
                except Exception:
                    pass
                self._job = None
            self._draw()

    def _tick(self):
        if not self._pulse:
            return
        self._pulse_i = (self._pulse_i + 1) % 4
        self._draw()
        self._job = self.after(110, self._tick)

    def _draw(self):
        self.delete("all")
        s = self._size
        c = s / 2.0
        if self._pulse:
            phase = (0.0, 0.45, 0.9, 0.45)[self._pulse_i % 4]
            halo = AMBER if phase > 0.55 else "#5a4214"
            outer = 3.0 + phase * 2.4
            self.create_oval(c - outer, c - outer, c + outer, c + outer,
                             outline=halo, width=1)
            r = 2.6 + phase * 0.9
            self.create_oval(c - r, c - r, c + r, c + r, fill=AMBER, outline="")
        else:
            self.create_oval(s * 0.18, s * 0.18, s * 0.82, s * 0.82,
                             fill=self._color, outline="")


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
        self.loading = False
        self._phase = 0
        self._job = None
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, frac):
        self.frac = max(0.0, min(1.0, frac))
        self._draw()

    def set_loading(self, active):
        active = bool(active)
        if active == self.loading:
            return
        self.loading = active
        if active:
            self._phase = 0
            self._tick()
        else:
            if self._job is not None:
                try:
                    self.after_cancel(self._job)
                except Exception:
                    pass
                self._job = None
            self._draw()

    def _tick(self):
        if not self.loading:
            return
        self._phase = (self._phase + 1) % max(1, self.segments)
        self._draw()
        self._job = self.after(105, self._tick)

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 4 or h < 2:
            return
        n = self.segments
        gap = 4
        sw = max(1.0, (w - gap * (n - 1)) / n)
        if self.loading:
            head = self._phase % n
            trail = (AMBER, "#9e6a03", "#5c4308", "#3a2c0d")
            for i in range(n):
                x1 = i * (sw + gap)
                x2 = x1 + sw
                d = (head - i) % n
                color = trail[d] if d < len(trail) else self.empty
                draw_round_rect(self, x1, 0, x2, h, min(3, h / 2.0),
                                fill=color, outline="")
            return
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
        self.port_btn = CanvasButton(head, "Settings", command=self.open_settings, icon="gear",
                                     bg=CARD2, hover=CARD_HOVER, fg=FG_SOFT, border=BORDER,
                                     hover_border=BORDER_HOVER, width=118, height=34, radius=9,
                                     font=("Segoe UI", 9, "bold"), outer_bg=BG)
        self.port_btn.pack(side="right", padx=(0, 10))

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
        self.log_lbl = tk.Label(inner, text="› Initializing engine...", font=("Consolas", 9),
                                bg=CARD, fg=MUTED, anchor="w")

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
        self.local_url_lbl = label(ep, self.local_api_url(), 10, FG, CARD)
        self.local_url_lbl.grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.copy_local_btn = CanvasButton(ep, "", command=self.copy_local_api, icon="copy", **ep_copy)
        self.copy_local_btn.grid(row=0, column=2, sticky="e", padx=(10, 0))
        tk.Label(ep, text="LAN API", font=lbl_font, bg=CARD, fg=MUTED).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.lan_url_lbl = label(ep, f"{self.lan_api_url()}   ·   Bearer key", 10, FG, CARD)
        self.lan_url_lbl.grid(row=1, column=1, sticky="w", padx=(14, 0), pady=(8, 0))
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

        self._loading_since = 0.0
        self._load_log_pos = 0
        self._loading_tick_job = None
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
        pulsing = st in ("LOADING", "STOPPING")
        self.pill.set_status(st)
        self.status_dot.set_color(colors.get(st, FAINT))
        self.status_dot.set_pulse(pulsing)
        self.bar.set_loading(pulsing)
        if pulsing:
            if self.ram_lbl.winfo_manager():
                self.ram_lbl.pack_forget()
            if not self.log_lbl.winfo_manager():
                self.log_lbl.pack(anchor="w")
        else:
            if self.log_lbl.winfo_manager():
                self.log_lbl.pack_forget()
            if not self.ram_lbl.winfo_manager():
                self.ram_lbl.pack(anchor="w")
        self.status_lbl.config(text=st.capitalize())
        if msg is not None:
            self.msg_lbl.config(text=msg, fg=(AMBER if pulsing else MUTED))
        elif not pulsing:
            cur = self.msg_lbl.cget("text")
            if cur.startswith(("Loading model", "Stopping engine", "Restarting engine")):
                self.msg_lbl.config(text="", fg=MUTED)

    def _loading_tick(self):
        self._loading_tick_job = None
        if not state.get("loading"):
            return
        st = state.get("status", "")
        if st == "LOADING":
            lines, pos = tail_log_since(self._load_log_pos)
            if lines:
                self._load_log_pos = pos
                last = lines[-1]
                if len(last) > 96:
                    last = last[:93] + "..."
                self.log_lbl.config(text="› " + last)
            elapsed = max(0, int(time.time() - self._loading_since))
            self.msg_lbl.config(text=f"Loading model... {elapsed}s", fg=AMBER)
        elif st == "STOPPING":
            if "Restart" in (state.get("status_msg") or ""):
                self.msg_lbl.config(text="Restarting engine...", fg=AMBER)
                self.log_lbl.config(text="› Stopping current engine...")
            else:
                self.msg_lbl.config(text="Stopping engine...", fg=AMBER)
                self.log_lbl.config(text="› Stopping engine...")
        self._loading_tick_job = self.root.after(400, self._loading_tick)

    def set_buttons(self, st):
        is_busy = st in ("LOADING", "STOPPING")
        has_model = bool(state.get("config"))
        self.b_start.set_enabled(not is_busy and has_model)
        self.b_stop.set_enabled(not is_busy)
        self.b_restart.set_enabled(not is_busy and has_model)

    def is_running_config(self, path):
        cur = state.get("config")
        if not cur or not (state.get("running") or state.get("loading")):
            return False
        try:
            return Path(cur).resolve() == Path(path).resolve()
        except OSError:
            return Path(cur) == Path(path)

    def reload_configs(self):
        cfgs = scan_configs()
        self.cfg_names = {name: path for path, name in cfgs}
        self.names = list(self.cfg_names.keys()) or ["(no model installed)"]
        paths = []
        for p in self.cfg_names.values():
            try:
                paths.append(p.resolve())
            except OSError:
                paths.append(Path(p))
        cur = state.get("config")
        try:
            cur_res = Path(cur).resolve() if cur else None
        except OSError:
            cur_res = Path(cur) if cur else None
        if cur_res not in paths:
            state["config"] = next(iter(self.cfg_names.values()), None)
            state["ctx"] = 0
            self.update_ctx()
        self.model_selector.values = self.names
        self.model_selector.value = self.display_for_config(state["config"])
        self.model_selector._draw()
        st = "LOADING" if state.get("loading") else ("RUNNING" if state.get("running") else "STOPPED")
        self.set_buttons(st)

    def on_start(self):
        if state["running"] and not busy:
            self.msg_lbl.config(text="Already running", fg=MUTED)
            return
        run_async(worker_start)

    def refresh_port_ui(self):
        self.port_btn.text = "Settings"
        self.port_btn._draw()
        self.local_url_lbl.config(text=self.local_api_url())
        self.lan_url_lbl.config(text=f"{self.lan_api_url()}   ·   Bearer key")

    def open_settings(self):
        current = getattr(self, "settings_dialog", None)
        try:
            if current is not None and current.win.winfo_exists():
                current.win.lift()
                current.win.focus_force()
                return
        except Exception:
            pass
        self.settings_dialog = SettingsDialog(self)

    def save_context(self, ctx):
        """Persist --max-context in the selected model's run config and refresh the header."""
        if not state.get("config"):
            raise ValueError("No installed model config to update.")
        set_config_context(state["config"], ctx)
        state["ctx"] = int(ctx)
        self.update_ctx()

    def apply_port_change(self, new_port, update_firewall=True):
        old_ctx = configured_ctx(state["config"]) or 0
        self.apply_settings_change(new_port, old_ctx, old_ctx, update_firewall=update_firewall)

    def apply_settings_change(self, new_port, new_ctx, old_ctx, update_firewall=True):
        """Apply a saved port/context change, restarting and verifying a running engine."""
        old_port = PORT
        port_changed = int(new_port) != old_port
        ctx_changed = int(new_ctx) != int(old_ctx or 0)
        if port_changed:
            save_port(new_port)
            self.refresh_port_ui()
            if update_firewall:
                update_firewall_async(new_port)
        if state.get("running") and not busy:
            if ctx_changed:
                cfg_path = state.get("config")
                self.apply_status("STOPPING", "Restarting engine for new settings...")
                run_async(lambda: worker_context_reload(old_ctx, new_ctx, cfg_path))
            else:
                self.apply_status("STOPPING", f"Port changed to {new_port} · restarting...")
                run_async(worker_restart)
        elif state.get("loading") or busy:
            what = "Context" if ctx_changed and not port_changed else "Settings"
            self.msg_lbl.config(text=f"{what} saved · restart to apply", fg=AMBER)
        else:
            parts = []
            if port_changed:
                parts.append(f"Port changed to {new_port}")
            if ctx_changed:
                parts.append(f"Context set to {int(new_ctx):,} tokens")
            note = " · approve firewall prompt for LAN" if (port_changed and update_firewall) else ""
            self.msg_lbl.config(text=(" · ".join(parts) or "Saved") + note, fg=GREEN_H)

    def open_monitor(self):
        url = f"http://127.0.0.1:{PORT}/"
        key = self.api_key()
        if key and key.lower() != "none":
            url += "?key=" + urllib.parse.quote(key, safe="")
        webbrowser.open(url)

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
                    prev_status = state.get("status", "STOPPED")
                    state["status"] = st
                    state["status_msg"] = msg
                    state["loading"] = st in ("LOADING", "STOPPING")
                    if st == "RUNNING":
                        state["running"] = True
                    elif st == "STOPPED":
                        state["running"] = False
                    if st == "LOADING" and prev_status != "LOADING":
                        self._loading_since = time.time()
                        self._load_log_pos = state.get("log_start", 0)
                        self.log_lbl.config(text="› Initializing engine...")
                        if self._loading_tick_job is not None:
                            try:
                                self.root.after_cancel(self._loading_tick_job)
                            except Exception:
                                pass
                        self._loading_tick_job = self.root.after(350, self._loading_tick)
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
        current = getattr(self, "models_dialog", None)
        try:
            if current is not None and current.win.winfo_exists():
                current.win.lift()
                current.win.focus_force()
                return
        except Exception:
            pass
        self.models_dialog = ModelsDialog(self)

    def launch_setup(self, family, name):
        subprocess.Popen(["cmd.exe", "/c", "START-HERE.bat", "--setup", "--family", family],
                         cwd=str(BASE.parent), creationflags=NEW_CONSOLE)


def fmt_context_k(value):
    """Compact context label: 32768 -> 32K, 1048576 -> 1M."""
    value = int(value)
    if value >= 1048576 and value % 1048576 == 0:
        return f"{value // 1048576}M"
    if value >= 1024:
        k = value / 1024.0
        return f"{k:.0f}K" if abs(k - round(k)) < 0.05 else f"{k:.1f}K"
    return str(value)


class ContextRail(tk.Canvas):
    """Clickable log-scale context rail with preset stops, RoPE zone and a pulsing marker."""
    STOPS = ((8192, "8K"), (16384, "16K"), (32768, "32K"), (65536, "64K"),
             (131072, "128K"), (262144, "256K"), (524288, "512K"), (1048576, "1M"))
    MIN_LOG = 13.0
    MAX_LOG = 20.0

    def __init__(self, parent, value, on_select, width=480, height=94, outer_bg=CARD):
        super().__init__(parent, width=width, height=height, bg=outer_bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.on_select = on_select
        self.value = int(value)
        self._target_log = self._log(self.value)
        self._display_log = self._target_log
        self._from_log = self._target_log
        self._anim_start = 0.0
        self._animating = False
        self._pulse = 0
        self._alive = True
        self._pulse_job = None
        self._anim_job = None
        self._drag_value = None
        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_click)
        self.bind("<Destroy>", self._on_destroy)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()
        self._pulse_tick()

    def _log(self, value):
        import math
        return max(self.MIN_LOG, min(self.MAX_LOG, math.log2(max(8, int(value)))))

    def _on_destroy(self, _e=None):
        self._alive = False
        for attr in ("_pulse_job", "_anim_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)

    def _pulse_tick(self):
        if not self._alive:
            return
        self._pulse = (self._pulse + 1) % 1000
        self._draw()
        try:
            self.after(110, self._pulse_tick)
        except Exception:
            pass

    def set_value(self, value, animate=True):
        value = int(value)
        if value == self.value:
            return
        self.value = value
        target = self._log(value)
        if not animate:
            self._target_log = self._display_log = self._from_log = target
            self._draw()
            return
        self._from_log = self._display_log
        self._target_log = target
        self._anim_start = time.time()
        self._animating = True
        if self._anim_job:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
        self._anim_job = self.after(16, self._anim_step)

    def _anim_step(self):
        self._anim_job = None
        t = min(1.0, (time.time() - self._anim_start) / 0.22)
        ease = 1.0 - (1.0 - t) ** 3
        self._display_log = self._from_log + (self._target_log - self._from_log) * ease
        self._draw()
        if t < 1.0 and self._alive:
            self._anim_job = self.after(16, self._anim_step)
        else:
            self._animating = False
            self._display_log = self._target_log

    def _draw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(int(float(self["width"])), self.winfo_width() if self.winfo_width() > 1 else 0)
        w = w or 480
        h = max(int(float(self["height"])), self.winfo_height() if self.winfo_height() > 1 else 0)
        h = h or 94
        x0, x1 = 28, w - 28
        ty = 40

        def pos_log(lv):
            return x0 + (lv - self.MIN_LOG) / (self.MAX_LOG - self.MIN_LOG) * (x1 - x0)

        def pos_val(v):
            return pos_log(self._log(v))

        # rail base + RoPE zone
        self.create_line(x0, ty, x1, ty, fill=BORDER, width=4, capstyle="round")
        x_rope = pos_val(TRAINED_CONTEXT)
        self.create_line(x_rope, ty, x1, ty, fill="#6b4a12", width=4, capstyle="round")
        active_x = pos_log(self._display_log)
        if active_x > x0 + 1:
            self.create_line(x0, ty, active_x, ty, fill=GREEN_H, width=3, capstyle="round")
            # comet trail behind the marker
            for off, color in ((30, "#173323"), (21, "#1f6f33"), (13, "#2ea043"), (7, "#3fb950")):
                cx = max(x0, active_x - off)
                if cx < active_x - 2:
                    r = 2.6 if off > 10 else 1.8
                    self.create_oval(cx - r, ty - r, cx + r, ty + r, fill=color, outline="")
        # RoPE bracket
        self.create_line(x_rope, ty + 25, x1, ty + 25, fill=AMBER, width=1)
        self.create_line(x_rope, ty + 21, x_rope, ty + 29, fill=AMBER, width=1)
        self.create_line(x1, ty + 21, x1, ty + 29, fill=AMBER, width=1)
        self.create_text((x_rope + x1) / 2, ty + 41, text="RoPE scaling", fill=AMBER, font=("Segoe UI", 8, "bold"))

        font = ("Segoe UI", 9, "bold")
        f = tkfont.Font(font=font)
        target = self.value
        # stops
        for stop, name in self.STOPS:
            sx = pos_val(stop)
            passed = target >= stop
            if stop < TRAINED_CONTEXT:
                col = GREEN_H if passed else FAINT
                edge = GREEN_DARK if passed else BORDER
            else:
                col = AMBER
                edge = "#9e6a03"
            self.create_oval(sx - 4, ty - 4, sx + 4, ty + 4, fill=col, outline=edge, width=1)
            self.create_text(sx, 12, text=name, fill=MUTED, font=font)

        # active stop halo and marker
        pulse = 0.5 + 0.5 * __import__("math").sin(self._pulse * 0.45)
        acol = AMBER if target > TRAINED_CONTEXT else GREEN_H
        aedge = "#9e6a03" if target > TRAINED_CONTEXT else GREEN_DARK
        halo_r = 10.5 + 2.0 * pulse
        self.create_oval(active_x - halo_r, ty - halo_r, active_x + halo_r, ty + halo_r,
                         fill="", outline=aedge, width=1)
        self.create_oval(active_x - 8, ty - 8, active_x + 8, ty + 8,
                         fill=CARD, outline=acol, width=2)
        self.create_oval(active_x - 4, ty - 4, active_x + 4, ty + 4, fill=acol, outline="")

        # active value pill above marker
        txt = fmt_context_k(target)
        pw = max(36, f.measure(txt) + 18)
        px = max(x0 + pw / 2 + 2, min(x1 - pw / 2 - 2, active_x))
        draw_round_rect(self, px - pw / 2, 0, px + pw / 2, 25, 8,
                        fill="#173323" if acol == GREEN_H else "#2b2413",
                        outline=acol, width=1)
        self.create_text(px, 12.5, text=txt, fill=acol, font=font)

    def _on_click(self, event):
        w = max(int(float(self["width"])), 1)
        x = max(28, min(w - 28, event.x))
        lv = self.MIN_LOG + (x - 28) / max(1, (w - 56)) * (self.MAX_LOG - self.MIN_LOG)
        stop = min(self.STOPS, key=lambda s: abs(self._log(s[0]) - lv))[0]
        if stop != self._drag_value:
            self._drag_value = stop
            if self.on_select:
                self.on_select(stop)


class MemoryMeter(tk.Canvas):
    """Animated VRAM budget bar: context cache vs expert headroom vs fixed runtime."""
    def __init__(self, parent, width=480, height=58, outer_bg=CARD):
        super().__init__(parent, width=width, height=height, bg=outer_bg, highlightthickness=0, bd=0)
        self._total = 8.0
        self._cur = {"context": 1.0, "experts": 4.4, "base": 2.6}
        self._tgt = dict(self._cur)
        self._from = dict(self._cur)
        self._anim_start = 0.0
        self._anim_job = None
        self._alive = True
        self.bind("<Destroy>", lambda _e: setattr(self, "_alive", False))
        self._draw()

    def set_context(self, ctx, total):
        total = float(total or 0.0)
        if total <= 0:
            total = 8.0
        ctx_gb = max(0.0, int(ctx) * CONTEXT_BYTES_PER_TOKEN / (1024 ** 3))
        base_gb = max(0.0, CONTEXT_BASE_VRAM_GB - DEFAULT_CONTEXT * CONTEXT_BYTES_PER_TOKEN / (1024 ** 3))
        avail = max(0.0, total - base_gb)
        ctx_vis = min(ctx_gb, avail)
        experts = max(0.0, avail - ctx_gb)
        self._total = total
        self._tgt = {"context": ctx_vis, "experts": experts, "base": base_gb, "ctx_real": ctx_gb}
        self._from = dict(self._cur)
        self._anim_start = time.time()
        if not self._anim_job:
            self._animate()

    def _animate(self):
        self._anim_job = None
        if not self._alive:
            return
        t = min(1.0, (time.time() - self._anim_start) / 0.22)
        ease = 1.0 - (1.0 - t) ** 3
        for k in ("context", "experts", "base"):
            self._cur[k] = self._from.get(k, 0.0) + (self._tgt.get(k, 0.0) - self._from.get(k, 0.0)) * ease
        self._draw()
        if t < 1.0:
            self._anim_job = self.after(16, self._animate)

    def _draw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(int(float(self["width"])), self.winfo_width() if self.winfo_width() > 1 else 480)
        h = 58
        fbold = ("Segoe UI", 9, "bold")
        self.create_text(0, 15, text=f"{self._total:.1f} GB VRAM", anchor="w", fill=FG, font=fbold)
        bx0, bx1 = 106, w - 2
        by0, by1 = 3, 25
        bw = max(1, bx1 - bx0)
        fracs = [("context", GREEN_H, "Context"), ("experts", BLUE, "Experts"), ("base", "#30363d", "Base")]
        total = max(0.01, self._total)
        x = bx0
        for key, color, name in fracs:
            val = max(0.0, self._cur.get(key, 0.0))
            seg = bw * min(1.0, val / total)
            if seg <= 0.5:
                continue
            x2 = min(bx1, x + seg)
            if x2 - x > 8:
                draw_round_rect(self, x, by0, x2, by1, 6, fill=color, outline=color, width=1)
            else:
                self.create_rectangle(x, by0, x2, by1, fill=color, outline="")
            if x2 - x > 46 and key != "base":
                pct = int(round(val / total * 100))
                self.create_text((x + x2) / 2, (by0 + by1) / 2, text=f"{pct}%",
                                 fill="#ffffff" if color == BLUE else BG, font=("Segoe UI", 8, "bold"))
            x = x2 + 2
        # legend with real numbers
        ctx_real = self._tgt.get("ctx_real", self._tgt.get("context", 0.0))
        experts = self._tgt.get("experts", 0.0)
        base = self._tgt.get("base", 0.0)
        lx = 0
        ly = 43
        for color, text in ((GREEN_H, f"Context {ctx_real:.1f} GB"), (BLUE, f"Experts {experts:.1f} GB"),
                            ("#484f58", f"Base {base:.1f} GB")):
            self.create_rectangle(lx, ly - 4, lx + 9, ly + 5, fill=color, outline="")
            self.create_text(lx + 15, ly, text=text, anchor="w", fill=MUTED, font=("Segoe UI", 8))
            lx += 24 + tkfont.Font(font=("Segoe UI", 8)).measure(text)


class FitBadge(tk.Canvas):
    """Rounded fit verdict pill with a softly pulsing status dot."""
    COLORS = {
        "ok": (GREEN_H, "#238636", "#12261a"),
        "warn": (AMBER, "#9e6a03", "#2b2413"),
        "error": (RED, "#7d2b2b", "#2d1416"),
    }
    def __init__(self, parent, outer_bg=CARD):
        super().__init__(parent, width=180, height=36, bg=outer_bg, highlightthickness=0, bd=0)
        self._level = "ok"
        self._text = "FITS"
        self._pulse = 0
        self._alive = True
        self.bind("<Destroy>", lambda _e: setattr(self, "_alive", False))
        self._tick()

    def set_fit(self, level, text):
        self._level = level if level in self.COLORS else "ok"
        self._text = text
        f = tkfont.Font(font=("Segoe UI", 9, "bold"))
        w = max(170, 42 + f.measure(text))
        self.configure(width=min(374, w))
        self._draw()

    def _tick(self):
        if not self._alive:
            return
        self._pulse = (self._pulse + 1) % 1000
        self._draw()
        try:
            self.after(140, self._tick)
        except Exception:
            pass

    def _draw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w = int(float(self["width"]))
        fg, border, bg = self.COLORS.get(self._level, self.COLORS["ok"])
        draw_round_rect(self, 1, 1, w - 1, 35, 9, fill=bg, outline=border, width=1)
        pulse = 0.5 + 0.5 * __import__("math").sin(self._pulse * 0.5)
        r = 5.0 + 2.0 * pulse
        self.create_oval(18 - r, 18 - r, 18 + r, 18 + r, outline=border, width=1)
        self.create_oval(14, 14, 22, 22, fill=fg, outline="")
        self.create_text(32, 18, text=self._text, anchor="w", fill=fg, font=("Segoe UI", 9, "bold"))


class SettingsDialog:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.withdraw()
        self.win.title("PolyStrata — Settings")
        self.win.configure(bg=BG)
        self.win.resizable(False, False)
        self.win.transient(app.root)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.bind("<Return>", lambda _e: self.save())

        body = tk.Frame(self.win, bg=BG)
        body.pack(fill="both", expand=True, padx=28, pady=(22, 20))

        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.icon = tk.Canvas(head, width=38, height=38, bg=BG, highlightthickness=0, bd=0)
        self.icon.pack(side="left")
        draw_round_rect(self.icon, 1, 1, 37, 37, 10, fill=CARD2, outline=BORDER, width=1)
        draw_icon(self.icon, "gear", 12, 19, GREEN_H)
        titles = tk.Frame(head, bg=BG)
        titles.pack(side="left", padx=(12, 0))
        label(titles, "Settings", 17, FG, BG, "bold").pack(anchor="w")
        label(titles, "API port, token context and firewall.", 9, MUTED, BG).pack(anchor="w", pady=(2, 0))

        card = RoundedCard(body, pad_x=22, pad_y=18, radius=14)
        card.pack(fill="x", pady=(18, 0))
        inner = card.inner

        row = tk.Frame(inner, bg=CARD)
        row.pack(fill="x")
        left = tk.Frame(row, bg=CARD)
        left.pack(side="left", anchor="w")
        label(left, "SERVER PORT", 8, MUTED, CARD, "bold").pack(anchor="w")
        label(left, "1024 – 65535", 9, FAINT, CARD).pack(anchor="w", pady=(3, 0))
        self.entry_wrap = tk.Frame(row, bg=CARD2, highlightthickness=1,
                                   highlightbackground=BORDER, highlightcolor=GREEN_H)
        self.entry_wrap.pack(side="right")
        self.entry = tk.Entry(self.entry_wrap, width=8, bg=CARD2, fg=FG, insertbackground=FG,
                              relief="flat", bd=0, justify="center", font=("Segoe UI", 14, "bold"))
        self.entry.pack(padx=12, pady=8)
        self.entry.insert(0, str(PORT))
        self.entry.bind("<KeyRelease>", lambda _e: self._update_preview())
        self.entry.bind("<FocusIn>", lambda _e: self.entry_wrap.configure(highlightbackground=GREEN_H))
        self.entry.bind("<FocusOut>", lambda _e: self.entry_wrap.configure(highlightbackground=BORDER))

        label(inner, "ENDPOINTS", 8, MUTED, CARD, "bold").pack(anchor="w", pady=(14, 4))
        self.local_lbl = label(inner, "", 9, FG_SOFT, CARD)
        self.local_lbl.pack(anchor="w")
        self.lan_lbl = label(inner, "", 9, FG_SOFT, CARD)
        self.lan_lbl.pack(anchor="w", pady=(3, 0))
        self._update_preview()

        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x", pady=(16, 14))

        ctx_row = tk.Frame(inner, bg=CARD)
        ctx_row.pack(fill="x")
        ctx_left = tk.Frame(ctx_row, bg=CARD)
        ctx_left.pack(side="left", anchor="w")
        label(ctx_left, "TOKEN CONTEXT", 8, MUTED, CARD, "bold").pack(anchor="w")
        label(ctx_left, f"{CONTEXT_MIN:,} – {CONTEXT_MAX:,} · prompt + reply", 9, FAINT, CARD).pack(anchor="w", pady=(3, 0))
        self.ctx_wrap = tk.Frame(ctx_row, bg=CARD2, highlightthickness=1,
                                 highlightbackground=BORDER, highlightcolor=GREEN_H)
        self.ctx_wrap.pack(side="right")
        self.ctx_entry = tk.Entry(self.ctx_wrap, width=10, bg=CARD2, fg=FG, insertbackground=FG,
                                  relief="flat", bd=0, justify="center", font=("Segoe UI", 14, "bold"))
        self.ctx_entry.pack(padx=12, pady=8)
        initial_ctx = configured_ctx(state["config"]) or DEFAULT_CONTEXT
        self.ctx_entry.insert(0, str(initial_ctx))
        self.ctx_entry.bind("<KeyRelease>", lambda _e: self._update_ctx_fit())
        self.ctx_entry.bind("<FocusIn>", lambda _e: self.ctx_wrap.configure(highlightbackground=GREEN_H))
        self.ctx_entry.bind("<FocusOut>", lambda _e: self.ctx_wrap.configure(highlightbackground=BORDER))

        self.rail = ContextRail(inner, initial_ctx, self._select_ctx, width=480, height=94, outer_bg=CARD)
        self.rail.pack(fill="x", pady=(4, 0))
        self.meter = MemoryMeter(inner, width=480, height=58, outer_bg=CARD)
        self.meter.pack(fill="x", pady=(4, 0))

        fit_row = tk.Frame(inner, bg=CARD)
        fit_row.pack(fill="x", pady=(6, 0))
        self.fit_badge = FitBadge(fit_row, outer_bg=CARD)
        self.fit_badge.pack(side="left")
        self.ctx_check = CanvasButton(fit_row, "Check fit", self._check_fit, bg=CARD2, hover=CARD_HOVER,
                                      fg=FG_SOFT, border=BORDER, hover_border=BORDER_HOVER,
                                      height=34, width=92, radius=9, font=("Segoe UI", 8, "bold"), outer_bg=CARD)
        self.ctx_check.pack(side="right")

        self.fw_var = tk.BooleanVar(value=True)
        self.fw_check = tk.Checkbutton(
            body, text="Update Windows Firewall for LAN access", variable=self.fw_var,
            bg=BG, fg=FG_SOFT, activebackground=BG, activeforeground=FG, selectcolor=CARD2,
            highlightthickness=0, bd=0, font=("Segoe UI", 9), anchor="w", padx=0)
        self.fw_check.pack(fill="x", pady=(14, 0))
        label(body, "A running engine reloads to apply changes. Above 262,144 tokens adds RoPE yarn scaling; longer context takes VRAM from the expert cache.",
              8, FAINT, BG, wraplength=520, justify="left").pack(anchor="w", pady=(6, 0))

        self.err_lbl = label(body, "", 9, RED, BG, wraplength=520, justify="left", height=2, anchor="nw")
        self.err_lbl.pack(fill="x", anchor="w", pady=(8, 0))

        foot = tk.Frame(body, bg=BG)
        foot.pack(fill="x", pady=(6, 0))
        foot_font = ("Segoe UI", 10, "bold")
        self.cancel_btn = CanvasButton(foot, "Cancel", self.close, bg=CARD2, hover=CARD_HOVER,
                                       fg=FG_SOFT, border=BORDER, hover_border=BORDER_HOVER,
                                       height=40, radius=10, font=("Segoe UI", 10), outer_bg=BG)
        self.save_btn = CanvasButton(foot, "Save & Apply", self.save, bg=GREEN, hover=GREEN_H,
                                     fg="#ffffff", border=GREEN, hover_border=GREEN_H,
                                     height=40, radius=10, font=foot_font, outer_bg=BG)
        self.cancel_btn.pack(side="right", ipadx=0)
        self.save_btn.pack(side="right", padx=(0, 8))
        self.cancel_btn.configure(width=92)
        self.save_btn.configure(width=132)

        self._update_ctx_fit(initial=True)
        self.win.update_idletasks()
        try:
            card.inner.update_idletasks()
            card._on_inner()
        except Exception:
            pass
        self.win.update_idletasks()
        width = 580
        height = max(600, body.winfo_reqheight() + 44)
        try:
            rx, ry = app.root.winfo_rootx(), app.root.winfo_rooty()
            rw, rh = app.root.winfo_width(), app.root.winfo_height()
            sw, sh = app.root.winfo_screenwidth(), app.root.winfo_screenheight()
            x = rx + (rw - width) // 2
            y = ry + (rh - height) // 2
            y = max(10, min(y, max(10, sh - height - 50)))
        except Exception:
            x, y = 200, 90
        self.win.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        self.win.deiconify()
        self.win.after(80, lambda: apply_dark_titlebar(self.win))
        self.win.after(120, self._focus)
        try:
            self.win.grab_set()
        except Exception:
            pass

    def _focus(self):
        try:
            self.entry.focus_force()
            self.entry.select_range(0, "end")
            self.entry.icursor("end")
        except Exception:
            pass

    def _update_preview(self):
        raw = self.entry.get().strip()
        port = raw if raw.isdigit() and len(raw) <= 5 else "…"
        self.local_lbl.config(text=f"Local   http://127.0.0.1:{port}/v1")
        self.lan_lbl.config(text=f"LAN     http://{HOST_IP}:{port}/v1")

    def _select_ctx(self, value):
        self.ctx_entry.delete(0, "end")
        self.ctx_entry.insert(0, str(value))
        self._update_ctx_fit()

    def _check_fit(self):
        self.err_lbl.config(text="")
        self._update_ctx_fit()

    def _update_ctx_fit(self, initial=False):
        raw = self.ctx_entry.get().strip()
        value = int(raw) if raw.isdigit() else None
        fit = context_fit(value)
        if value is not None and CONTEXT_MIN <= value <= CONTEXT_MAX:
            self.rail.set_value(value, animate=not initial)
            self.meter.set_context(value, fit.get("total", 8.0))
        self.fit_badge.set_fit(fit["level"], fit.get("short", fit["text"]))
        self._fit = fit
        return fit

    def save(self):
        raw = self.entry.get().strip()
        if not raw.isdigit() or not valid_port(int(raw)):
            self.err_lbl.config(text="Enter a port number between 1024 and 65535.")
            return
        new_port = int(raw)
        raw_ctx = self.ctx_entry.get().strip()
        if not raw_ctx.isdigit():
            self.err_lbl.config(text="Enter a whole number for token context.")
            return
        new_ctx = int(raw_ctx)
        fit = self._update_ctx_fit()
        if not fit["fits"]:
            self.err_lbl.config(text=fit["text"])
            return
        old_ctx = configured_ctx(state["config"]) or 0
        port_changed = new_port != PORT
        ctx_changed = new_ctx != old_ctx
        if not port_changed and not ctx_changed:
            self.close()
            return
        if port_changed and not port_available(new_port):
            self.err_lbl.config(text=f"Port {new_port} is already in use.")
            return
        if ctx_changed:
            try:
                self.app.save_context(new_ctx)
            except Exception as exc:
                self.err_lbl.config(text=f"Could not save context: {exc}")
                return
        fw = bool(self.fw_var.get())
        try:
            self.win.grab_release()
        except Exception:
            pass
        self.close()
        self.app.apply_settings_change(new_port, new_ctx, old_ctx, update_firewall=fw)

    def close(self):
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass


class ThinScrollbar(tk.Canvas):
    def __init__(self, parent, canvas, outer_bg=BG, width=10):
        super().__init__(parent, width=width, bg=outer_bg, highlightthickness=0, bd=0)
        self.canvas = canvas
        self.outer_bg = outer_bg
        self.first = 0.0
        self.last = 1.0
        self._thumb = None
        self._drag_start = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag_start", None))
        self.bind("<Enter>", lambda _e: self.configure(cursor="hand2"))
        self.bind("<Leave>", lambda _e: self.configure(cursor=""))

    def set(self, first, last):
        self.first = max(0.0, min(1.0, float(first)))
        self.last = max(self.first, min(1.0, float(last)))
        self._draw()

    def refresh(self):
        self._draw()

    def _draw(self):
        self.delete("all")
        self._thumb = None
        if self.first <= 1e-4 and self.last >= 0.9999:
            return
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 10:
            return
        span = max(0.02, self.last - self.first)
        thumb_h = max(26.0, min(h - 4.0, span * h))
        travel = max(1.0, h - thumb_h - 4.0)
        max_first = max(1e-6, 1.0 - span)
        frac = max(0.0, min(1.0, self.first / max_first))
        top = 2.0 + frac * travel
        self._thumb = (top, thumb_h)
        draw_round_rect(self, 2, top, w - 2, top + thumb_h, 4,
                        fill=BORDER_HOVER, outline="")

    def _press(self, event):
        if self._thumb is None:
            return
        top, thumb_h = self._thumb
        if top <= event.y <= top + thumb_h:
            self._drag_start = (event.y, self.first, self.last)
        else:
            h = self.winfo_height()
            travel = max(1.0, h - thumb_h)
            frac = max(0.0, min(1.0, (event.y - thumb_h / 2.0 - 2.0) / travel))
            span = self.last - self.first
            self.canvas.yview_moveto(frac * max(0.0, 1.0 - span))

    def _drag(self, event):
        if self._drag_start is None:
            return
        y0, first0, last0 = self._drag_start
        h = self.winfo_height()
        thumb_h = max(26.0, min(h - 4.0, (last0 - first0) * h))
        travel = max(1.0, h - thumb_h - 4.0)
        span = last0 - first0
        val = first0 + ((event.y - y0) / travel) * max(0.0, 1.0 - span)
        val = max(0.0, min(max(0.0, 1.0 - span), val))
        self.canvas.yview_moveto(val)


class ModelsDialog:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("PolyStrata — Models")
        self.win.configure(bg=BG)
        self.win.transient(app.root)
        self.win.minsize(720, 540)

        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        w = min(900, sw - 60)
        h = min(730, sh - 100)
        self.app.root.update_idletasks()
        x = self.app.root.winfo_rootx() + (self.app.root.winfo_width() - w) // 2
        y = self.app.root.winfo_rooty() + (self.app.root.winfo_height() - h) // 2
        x = max(10, min(x, sw - w - 10))
        y = max(10, min(y, sh - h - 50))
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.after(120, lambda: apply_dark_titlebar(self.win))

        self.filter = "all"
        self.query = ""
        self._placeholder = True
        self._status_after = None
        self.installed = []
        self.plans = {}

        self._build()
        self.refresh(initial=True)
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)

    # -- construction -------------------------------------------------------
    def _build(self):
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", padx=28, pady=(22, 4))
        left = tk.Frame(head, bg=BG)
        left.pack(side="left")
        label(left, "Model library", 18, FG, BG, "bold").pack(anchor="w")
        label(left, "Manage installed models and browse models for this PC.", 9, MUTED, BG).pack(
            anchor="w", pady=(4, 0))
        self.stats = tk.Frame(head, bg=BG)
        self.stats.pack(side="right", pady=(4, 0))

        toolbar = tk.Frame(self.win, bg=BG)
        toolbar.pack(fill="x", padx=28, pady=(16, 0))
        search_wrap = tk.Frame(toolbar, bg=CARD, highlightthickness=1,
                               highlightbackground=BORDER, highlightcolor=BORDER_HOVER)
        search_wrap.pack(side="left", fill="x", expand=True)
        search_icon = tk.Canvas(search_wrap, width=30, height=34, bg=CARD,
                                highlightthickness=0, bd=0)
        draw_icon(search_icon, "search", 9, 17, MUTED)
        search_icon.pack(side="left", padx=(6, 0))
        self.search_entry = tk.Entry(search_wrap, bg=CARD, fg=FAINT, insertbackground=FG,
                                     relief="flat", bd=0, highlightthickness=0,
                                     font=("Segoe UI", 10))
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(2, 10), pady=9)
        self.search_entry.insert(0, "Search models…")
        self.search_entry.bind("<FocusIn>", self._search_focus_in)
        self.search_entry.bind("<FocusOut>", self._search_focus_out)
        self.search_entry.bind("<KeyRelease>", self._search_key)

        chip_row = tk.Frame(toolbar, bg=BG)
        chip_row.pack(side="left", padx=(12, 0))
        self.chips = {}
        for key, text in (("all", "All"), ("installed", "Installed"), ("fits", "Fits")):
            chip = FilterChip(chip_row, text, command=lambda k=key: self.set_filter(k))
            chip.pack(side="left", padx=(0, 6))
            self.chips[key] = chip
            if key == self.filter:
                chip.set_active(True)

        self.status_lbl = label(self.win, "", 9, GREEN_H, BG)
        self.status_lbl.pack(anchor="w", padx=30, pady=(8, 0))

        foot = tk.Frame(self.win, bg=BG)
        foot.pack(side="bottom", fill="x", padx=28, pady=(12, 16))
        label(foot, f"Data: {DATA_ROOT}", 8, FAINT, BG).pack(side="left")
        foot_btns = tk.Frame(foot, bg=BG)
        foot_btns.pack(side="right")
        foot_btn = dict(bg="#141a22", hover=CARD_HOVER, fg=FG, border=BORDER,
                        hover_border=BORDER_HOVER, height=34, radius=9,
                        font=("Segoe UI", 9, "bold"))
        CanvasButton(foot_btns, "Close", command=self.close, width=86, **foot_btn).pack(
            side="right")
        CanvasButton(foot_btns, "Refresh", command=self.on_refresh, icon="refresh",
                     width=98, **foot_btn).pack(side="right", padx=(0, 8))

        sep = tk.Frame(self.win, bg=BORDER, height=1)
        sep.pack(side="bottom", fill="x", padx=28)

        body_wrap = tk.Frame(self.win, bg=BG)
        body_wrap.pack(fill="both", expand=True, padx=(28, 18), pady=(8, 4))
        self.canvas = tk.Canvas(body_wrap, bg=BG, highlightthickness=0, bd=0)
        self.scrollbar = ThinScrollbar(body_wrap, self.canvas, outer_bg=BG)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y", padx=(8, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BG)
        self.body_id = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.body_id, width=e.width))
        self.win.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _search_focus_in(self, _event=None):
        if self._placeholder:
            self.search_entry.delete(0, "end")
            self.search_entry.config(fg=FG)
            self._placeholder = False

    def _search_focus_out(self, _event=None):
        if not self.search_entry.get().strip():
            self.search_entry.insert(0, "Search models…")
            self.search_entry.config(fg=FAINT)
            self._placeholder = True
            if self.query:
                self.query = ""
                self.render_body()

    def _search_key(self, _event=None):
        if self._placeholder:
            return
        q = self.search_entry.get().strip().lower()
        if q != self.query:
            self.query = q
            self.render_body()

    # -- state / refresh ----------------------------------------------------
    def close(self):
        try:
            self.win.destroy()
        except Exception:
            pass

    def set_filter(self, key):
        self.filter = key
        for k, chip in self.chips.items():
            chip.set_active(k == key)
        self.canvas.yview_moveto(0.0)
        self.render_body()

    def set_status(self, text, error=False, timeout=5000):
        if self._status_after is not None:
            try:
                self.win.after_cancel(self._status_after)
            except Exception:
                pass
            self._status_after = None
        if not self.win.winfo_exists():
            return
        self.status_lbl.config(text=text, fg=RED if error else GREEN_H)
        if text:
            def clear():
                self._status_after = None
                try:
                    if self.win.winfo_exists():
                        self.status_lbl.config(text="")
                except Exception:
                    pass
            self._status_after = self.win.after(timeout, clear)

    def on_refresh(self):
        self.app.reload_configs()
        self.refresh()
        self.set_status("Model list refreshed")

    def refresh(self, initial=False):
        self.installed = scan_configs()
        self.plans = {}
        for path, _name in self.installed:
            try:
                key = os.path.normcase(str(path.resolve()))
            except OSError:
                key = os.path.normcase(str(path))
            try:
                self.plans[key] = build_delete_plan(path)
            except Exception:
                self.plans[key] = None
        self._render_stats()
        self.render_body()

    def _render_stats(self):
        for child in self.stats.winfo_children():
            child.destroy()
        n_installed = len(self.installed)
        n_fits = sum(1 for _fam, _name, _size, fit, _note in MODELS if fit == "FITS")
        Badge(self.stats, f"{n_installed} installed",
              fg=GREEN_H if n_installed else MUTED,
              bg=PILL_BG if n_installed else CARD2,
              outline=GREEN_DARK if n_installed else BORDER,
              outer_bg=BG).pack(side="left", padx=(0, 6))
        Badge(self.stats, f"{n_fits} fit this PC", fg=FG_SOFT, bg=CARD2,
              outline=BORDER, outer_bg=BG).pack(side="left")

    def _section_header(self, title, count, top=0):
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(top, 8))
        tk.Label(row, text=title, font=("Segoe UI", 9, "bold"), bg=BG, fg=MUTED).pack(side="left")
        Badge(row, str(count), fg=FG_SOFT, bg=CARD2, outline=BORDER, outer_bg=BG,
              font=("Segoe UI", 8, "bold")).pack(side="left", padx=(8, 0))

    # -- body rendering -----------------------------------------------------
    def render_body(self):
        if not self.win.winfo_exists():
            return
        for child in self.body.winfo_children():
            child.destroy()

        q = self.query.strip().lower()
        installed_cards = []
        for path, fallback in self.installed:
            cfg = read_cfg(path)
            display = cfg.get("display_name") or fallback
            if q and q not in display.lower() and q not in path.name.lower():
                continue
            try:
                key = os.path.normcase(str(path.resolve()))
            except OSError:
                key = os.path.normcase(str(path))
            installed_cards.append((path, display, self.plans.get(key)))

        installed_families = {family_of_config(p) for p, _n in self.installed}
        installed_families.discard(None)
        catalog = []
        for fam, name, size, fit, note in MODELS:
            if self.filter == "fits" and fit != "FITS":
                continue
            hay = f"{name} {note} {size} {fit}".lower()
            if q and q not in hay:
                continue
            catalog.append((fam, name, size, fit, note))

        show_installed = self.filter in ("all", "installed")
        show_catalog = self.filter in ("all", "fits")
        rendered = False

        if show_installed:
            if installed_cards or self.filter == "installed" or not q:
                self._section_header("INSTALLED", len(installed_cards), top=2)
                rendered = True
                if not installed_cards:
                    empty = RoundedCard(self.body, pad_x=16, pad_y=14, radius=12)
                    empty.pack(fill="x", pady=(0, 10))
                    label(empty.inner, "No models installed yet", 11, FG, CARD, "bold").pack(anchor="w")
                    label(empty.inner, "Pick a supported model below and press Install.", 9, MUTED, CARD).pack(
                        anchor="w", pady=(3, 0))
                else:
                    for path, display, plan in installed_cards:
                        self._render_installed_card(path, display, plan)

        if show_catalog:
            if catalog or self.filter == "fits" or not q:
                self._section_header("SUPPORTED MODELS", len(catalog),
                                     top=14 if rendered else 2)
                rendered = True
                if not catalog:
                    msg = "No models match your search." if q else "No models in this filter."
                    label(self.body, msg, 10, MUTED, BG).pack(anchor="w", pady=(4, 12))
                else:
                    self._render_catalog_grid(catalog, installed_families)

        if not rendered:
            label(self.body, f"No models match “{self.query}”.", 10, MUTED, BG).pack(
                anchor="w", pady=(12, 12))

        self.body.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.yview_moveto(0.0)
        self.scrollbar.refresh()

    def _render_installed_card(self, path, display, plan):
        card = RoundedCard(self.body, pad_x=16, pad_y=12, radius=12)
        card.pack(fill="x", pady=(0, 8))
        row = card.inner
        left = tk.Frame(row, bg=CARD)
        left.pack(side="left", fill="x", expand=True)
        label(left, display, 11, FG, CARD, "bold").pack(anchor="w")
        size = plan["total_bytes"] if plan else 0
        meta = f"{path.name}   ·   {fmt_bytes(size)} on disk"
        if plan and plan.get("shared"):
            meta += "   ·   shared files kept"
        label(left, meta, 9, MUTED, CARD).pack(anchor="w", pady=(3, 0))
        actions = tk.Frame(row, bg=CARD)
        actions.pack(side="right")
        CanvasButton(actions, "Delete", command=lambda p=path: self.request_delete(p), icon="trash",
                     bg="#1a1215", hover="#291519", fg="#ff7b72", border="#6e2a2f",
                     hover_border=RED, height=32, width=92, radius=8,
                     font=("Segoe UI", 9, "bold"), outer_bg=CARD).pack(side="right")
        Badge(actions, "INSTALLED", fg=GREEN_H, bg=PILL_BG, outline=GREEN_DARK,
              outer_bg=CARD).pack(side="right", padx=(0, 10), pady=6)

    def _render_catalog_grid(self, catalog, installed_families):
        grid = tk.Frame(self.body, bg=BG)
        grid.pack(fill="x")
        grid.grid_columnconfigure(0, weight=1, uniform="modelcol")
        grid.grid_columnconfigure(1, weight=1, uniform="modelcol")
        for idx, (fam, name, size, fit, note) in enumerate(catalog):
            col = idx % 2
            card = RoundedCard(grid, pad_x=14, pad_y=12, radius=12)
            card.grid(row=idx // 2, column=col, sticky="nsew",
                      padx=(0, 6) if col == 0 else (6, 0), pady=(0, 10))
            inner = card.inner
            top = tk.Frame(inner, bg=CARD)
            top.pack(fill="x")
            label(top, name, 11, FG, CARD, "bold").pack(side="left")
            installed = fam in installed_families
            badge_key = "INSTALLED" if installed else fit
            Badge(top, badge_key, fg=FIT_COLOR.get(badge_key, MUTED),
                  bg=FIT_BG.get(badge_key, CARD2),
                  outline=FIT_BORDER.get(badge_key, BORDER), outer_bg=CARD).pack(
                side="right", padx=(8, 0))
            note_lbl = label(inner, note, 9, MUTED, CARD)
            note_lbl.pack(anchor="w", pady=(4, 0))
            inner.bind("<Configure>",
                       lambda e, lbl=note_lbl: lbl.configure(wraplength=max(120, e.width - 2)),
                       add="+")
            bottom = tk.Frame(inner, bg=CARD)
            bottom.pack(fill="x", pady=(8, 0))
            sub = f"Download {size}" + ("   ·   In library" if installed else "")
            label(bottom, sub, 9, FAINT, CARD).pack(side="left")
            if not installed:
                CanvasButton(bottom, "Install",
                             command=lambda f=fam, n=name: self.app.launch_setup(f, n),
                             icon="download", bg=CARD2, hover=CARD_HOVER, fg=FG,
                             border=BORDER, hover_border=BORDER_HOVER, height=30, width=84,
                             radius=8, font=("Segoe UI", 9, "bold"), outer_bg=CARD).pack(side="right")

    # -- deletion -----------------------------------------------------------
    def request_delete(self, path):
        if self.app.is_running_config(path):
            self.set_status("Stop the running model before deleting it.", error=True, timeout=6000)
            return
        try:
            key = os.path.normcase(str(Path(path).resolve()))
        except OSError:
            key = os.path.normcase(str(path))
        plan = self.plans.get(key)
        if plan is None:
            plan = build_delete_plan(path)
        if plan is None:
            self.set_status("Could not read that model's config.", error=True)
            return
        self._open_confirm(plan)

    def _open_confirm(self, plan):
        dlg = tk.Toplevel(self.win)
        dlg.title("Delete model")
        dlg.configure(bg=BG)
        dlg.transient(self.win)
        dlg.resizable(False, False)
        dlg.after(100, lambda: apply_dark_titlebar(dlg))
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        outer = tk.Frame(dlg, bg=BG, padx=24, pady=20)
        outer.pack(fill="both", expand=True)
        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        icon = tk.Canvas(header, width=42, height=42, bg=BG, highlightthickness=0, bd=0)
        icon.create_oval(1, 1, 41, 41, fill="#2d1416", outline="#6e2a2f", width=1)
        draw_icon(icon, "trash", 15, 21, RED)
        icon.pack(side="left")
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", padx=(12, 0))
        label(title_box, "Delete model?", 15, FG, BG, "bold").pack(anchor="w")
        label(title_box, plan["display_name"], 10, FG_SOFT, BG).pack(anchor="w", pady=(2, 0))

        card = RoundedCard(outer, pad_x=16, pad_y=14, radius=12)
        card.pack(fill="x", pady=(14, 0))
        inner = card.inner
        label(inner, "THIS WILL PERMANENTLY REMOVE", 8, MUTED, CARD, "bold").pack(anchor="w", pady=(0, 8))
        for item in plan["items"]:
            if item["role"] == "asset":
                try:
                    detail = str(Path(item["path"]).relative_to(DATA_ROOT))
                except ValueError:
                    detail = str(item["path"])
                primary = item["label"]
            elif item["role"] == "config":
                primary, detail = "Run config", item["path"].name
            else:
                primary, detail = "Log file", item["path"].name
            row = tk.Frame(inner, bg=CARD)
            row.pack(fill="x", pady=(0, 7))
            label(row, "•", 10, MUTED, CARD).pack(side="left", anchor="n")
            txt = tk.Frame(row, bg=CARD)
            txt.pack(side="left", fill="x", expand=True, padx=(8, 8))
            label(txt, primary, 10, FG_SOFT, CARD).pack(anchor="w")
            label(txt, detail, 8, FAINT, CARD, wraplength=410, justify="left").pack(anchor="w")
            label(row, fmt_bytes(item["size"]), 9, MUTED, CARD).pack(side="right", anchor="n")
        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x", pady=(3, 8))
        total_row = tk.Frame(inner, bg=CARD)
        total_row.pack(fill="x")
        label(total_row, "Disk space freed", 10, MUTED, CARD).pack(side="left")
        label(total_row, fmt_bytes(plan["total_bytes"]), 11, GREEN_H, CARD, "bold").pack(side="right")
        if plan.get("shared"):
            kept = ", ".join(p.name for p in plan["shared"])
            label(inner, f"Shared files kept: {kept}", 8, AMBER, CARD).pack(anchor="w", pady=(8, 0))

        label(outer, "This cannot be undone. The model will need to be downloaded again to use it.",
              9, AMBER, BG, wraplength=520, justify="left").pack(anchor="w", pady=(12, 0))
        err_lbl = label(outer, "", 9, RED, BG, wraplength=520, justify="left")
        err_lbl.pack(anchor="w", pady=(4, 0))

        btns = tk.Frame(outer, bg=BG)
        btns.pack(fill="x", pady=(12, 0))
        delete_btn = CanvasButton(btns, "Delete model", icon="trash", bg="#da3633", hover="#f85149",
                                  fg="#ffffff", border="#da3633", hover_border="#f85149",
                                  height=38, width=148, radius=9,
                                  font=("Segoe UI", 10, "bold"))
        cancel_btn = CanvasButton(btns, "Cancel", bg=CARD2, hover=CARD_HOVER, fg=FG,
                                  border=BORDER, hover_border=BORDER_HOVER, height=38, width=92,
                                  radius=9, font=("Segoe UI", 10))
        delete_btn.pack(side="right")
        cancel_btn.pack(side="right", padx=(0, 8))
        cancel_btn.command = lambda: self._close_confirm(dlg)

        def do_delete():
            delete_btn.set_enabled(False)
            cancel_btn.set_enabled(False)
            err_lbl.config(text="Deleting model files…", fg=MUTED)

            def worker():
                err = None
                try:
                    delete_model_plan(plan)
                except Exception as exc:
                    err = exc

                def done():
                    try:
                        if not dlg.winfo_exists():
                            return
                    except Exception:
                        return
                    if err is not None:
                        err_lbl.config(text=f"Delete failed: {err}", fg=RED)
                        delete_btn.set_enabled(True)
                        cancel_btn.set_enabled(True)
                        dlg.update_idletasks()
                        dlg.geometry(f"580x{max(300, dlg.winfo_reqheight())}")
                    else:
                        self._close_confirm(dlg)
                        self._after_delete(plan)
                try:
                    self.win.after(0, done)
                except Exception:
                    pass

            threading.Thread(target=worker, daemon=True).start()

        delete_btn.command = do_delete

        w = 580
        card.inner.update_idletasks()
        card._on_inner()
        dlg.update_idletasks()
        h = max(360, dlg.winfo_reqheight())
        x = self.win.winfo_rootx() + (self.win.winfo_width() - w) // 2
        y = self.win.winfo_rooty() + (self.win.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{x}+{y}")
        dlg.transient(self.win)
        dlg.grab_set()
        dlg.focus_force()

    def _close_confirm(self, dlg):
        try:
            dlg.grab_release()
        except Exception:
            pass
        try:
            dlg.destroy()
        except Exception:
            pass

    def _after_delete(self, plan):
        self.app.reload_configs()
        freed = fmt_bytes(plan["total_bytes"])
        self.refresh()
        self.set_status(f"Deleted {plan['display_name']} · freed {freed}", timeout=8000)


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


if __name__ == "__main__":
    root = tk.Tk()
    setup_styles()
    App(root)
    root.mainloop()
