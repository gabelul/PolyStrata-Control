# PolyStrata Control

A small dark Windows desktop app for running a local PolyStrata / Inkling 2 Mini LLM without living in the terminal.

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white"></a>
  <img alt="Tkinter" src="https://img.shields.io/badge/UI-Tkinter-FF6F00">
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D4?logo=windows&logoColor=white">
  <img alt="PyInstaller one-file EXE" src="https://img.shields.io/badge/Build-PyInstaller-2B2D42">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-3fb950"></a>
  <a href="https://github.com/gabelul/PolyStrata-Control/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/gabelul/PolyStrata-Control"></a>
</p>

<p align="center">
  <img src="docs/screenshots/polystrata_ui_current.png" alt="PolyStrata Control running a local Inkling 2 Mini model" width="720">
</p>

## Why I built it

PolyStrata's engine works. The routine around it was the annoying part.

On this machine (RTX 2070 SUPER with 8 GB VRAM, 32 GB RAM, i7-8700K) a local Inkling 2 Mini install means a 13 GB GGUF, tokenizer files and a Python server. A cold load can sit at "still starting" for a minute or two. Switching models meant stopping the right process, picking another config and waiting again. Changing the port meant editing the launch command and remembering the firewall rule. Deleting a model meant working out which folders and tokenizer pack belonged to which run config before touching anything.

I did that from PowerShell for a while, then decided the desktop deserved a proper panel. PolyStrata Control is the tool I wanted within reach: start, stop and restart the engine, see what it is doing while it loads, switch installed models, copy the API details, change the port and remove old weights without guessing.

It is built for one machine's PolyStrata layout, not as a universal installer. The paths and LAN IP are constants at the top of the source (see [Local configuration](#local-configuration)), so adapting it to another box takes a couple of edits and a rebuild.

> [!NOTE]
> This repository contains the control panel only. PolyStrata, the engine binaries and model weights are separate and keep their own licenses.

## What it does

| Area | What it does |
| --- | --- |
| Engine control | Start, Stop and Restart the local server, with a live status pill and buttons that lock while a request is in flight. |
| Model switcher | Reads installed `terminal\strata-*.json` run configs and switches models from the header. If the engine is running, it restarts on the new model. |
| Loading screen | Pulsing amber dot, moving segment sweep, elapsed timer and a live tail of the engine log while the model warms up. The status card switches back to GPU and RAM numbers once it is ready. |
| GPU and memory readouts | Segmented VRAM bar from `nvidia-smi`, plus free system RAM from `GlobalMemoryStatusEx`. |
| Endpoints and clipboard | Local API, LAN API and masked API key rows with per-row copy buttons. **Copy All** puts both API URLs, the key and the monitor URL on the clipboard in one go. |
| Port settings | Change the API port, preview the new local and LAN URLs, catch invalid or busy ports, save the choice and restart a running engine. Optional Windows Firewall update for LAN access. |
| Model library | Search and filter a 16-family catalog with fit badges for this 8 GB card, plus install shortcuts that open PolyStrata's setup console. |
| Safe model deletion | Shows the exact files and directories to remove, how much space they free, keeps anything shared with another installed model and refuses to delete the model that is running or loading. |

## Screens

| Loading state | Model library |
| --- | --- |
| <img src="docs/screenshots/loading.png" alt="PolyStrata Control loading screen with live log tail and elapsed timer" width="380"> | <img src="docs/screenshots/models.png" alt="PolyStrata model library with installed models, fit badges and safe delete buttons" width="430"> |
| **Port settings** | **Design mockup** |
| <img src="docs/screenshots/settings.png" alt="PolyStrata port settings dialog with endpoint preview and firewall option" width="380"> | <img src="docs/mockup.png" alt="Original dark UI mockup for PolyStrata Control" width="430"> |

## Quick start

A prebuilt one-file executable is included at `dist\PolyStrata.exe`.

1. Install PolyStrata and a model under `E:\AI\PolyStrata`. The app expects the engine in
   `E:\AI\PolyStrata\terminal` with its `.venv`, `serve\server.py` and `strata-*.json` run configs.
   Model assets live in the sibling `E:\AI\PolyStrata-data` folder, split into `models\<name>` and
   `packs\<name>`.
2. Launch the **PolyStrata Control** desktop or Start Menu shortcut, or run `dist\PolyStrata.exe`.
3. Click **Start**. A cold load can take a minute or two; the loading card shows elapsed time and
   the latest line from `strata-gui-server.log`.
4. When the pill turns green, the local API is on `http://127.0.0.1:8080/v1` and the monitor is at
   `http://127.0.0.1:8080/`. The LAN address is shown in the endpoints card.

On this machine the loaded Inkling 2 Mini UD-Q3_K_XL model used about 5.9–6.0 GB of 8 GB VRAM and
left roughly 10 GB of RAM free. Cold loads and port-change restarts took between roughly 70 and
133 seconds in testing.

## How it fits together

```mermaid
flowchart LR
    GUI["PolyStrata Control\nTkinter GUI"] -->|starts and stops| Server["serve/server.py"]
    Server --> Engine["strata-poly.exe"]
    GUI -->|reads model list and API key| Config["terminal/strata-*.json"]
    GUI -->|tails while loading| Log["strata-gui-server.log"]
    GUI -->|reads and saves port| Settings["%APPDATA%\PolyStrata-Control\settings.json"]
    GUI -->|checks /v1/models and GPU| Server
```

The GUI launches the engine through PolyStrata's virtualenv Python:

```text
.venv\Scripts\python.exe serve\server.py --engine strata --config <run-config> --port <port>
```

It discovers installed models by scanning `terminal\strata-*.json` and reads the context size from
`--max-context` in the selected config. Model paths are resolved from the same config, collapsed to
the `models\<name>` and `packs\<name>` units under `PolyStrata-data`, and checked against every other
installed config before anything is deleted.

There are no runtime dependencies beyond the Python standard library and Tk. PyInstaller packages
the whole thing into the one-file `PolyStrata.exe`.

### Why Tkinter?

Because the alternative was shipping a browser for a button panel. Tkinter keeps the binary around
12.6 MB, starts quickly and needs nothing installed on the target machine. The rounded cards, pills,
segmented bar, icons and thin scrollbar are drawn on Tk canvases; the title bar uses Windows 11 DWM
attributes to match the dark UI.

## Changing the port

Click the **Port 8080** chip next to the status pill. The settings dialog:

- accepts ports from `1024` to `65535` and rejects a port that is already in use;
- previews the local and LAN endpoint URLs as you type;
- writes the choice to `%APPDATA%\PolyStrata-Control\settings.json`;
- restarts a running engine on the new port;
- optionally replaces the `PolyStrata <port>` inbound Windows Firewall rule. Windows asks for UAC
  approval once.

The settings file is shared with the CLI, so `polyctl.ps1` and its wrappers pick up the same port.

## Managing models safely

Open **Models…** from the footer to see what is installed and what else PolyStrata can run on this
machine.

The installed section lists each model with its run config, on-disk size and a red Delete button.
The size comes from a deletion plan that walks the config's arguments and path fields, so it covers
the GGUF or sharded weights, tokenizer pack, draft files, run config and log rather than guessing
from folder names.

The catalog below covers 16 families, from Inkling 2 Mini, Qwen3.6 and Gemma 4 to LFM2.5, Flint,
Clover, Ornith, Tiel, MiniCPM-V, Groot, Kolibri and Qwen4, plus heavier models marked as too big for
this box. Fit badges are estimates for the 8 GB VRAM / 32 GB RAM target, not guarantees. Search
filters both sections, and the All / Installed / Fits chips narrow the view.

Deleting opens a confirmation dialog that lists every path and size, the total space to free, and
any files skipped because another installed config still references them. Assets are removed before
the run config and log, so a failed deletion leaves the config in place and the model usable. A
model that is currently running or loading is blocked until you stop it.

## Companion CLI

The same PowerShell controller is included under `cli/` for terminal and SSH use:

```powershell
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 status
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 start
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 stop
```

`poly-start.cmd`, `poly-stop.cmd` and `poly-status.cmd` are thin PATH-friendly wrappers around it.
Copies of the CLI files also live in `C:\Users\gabif\bin` on this machine for SSH sessions.

## Build from source

Requires Windows and Python with Tkinter. Tested with Python 3.15 and Tk 9.0; the source also runs
under Python 3.12 with Tk 8.6.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build script creates a temporary `.venv-build`, installs PyInstaller, stops any running
`PolyStrata` process and writes `dist\PolyStrata.exe` (one file, no console window, icon embedded).
Pass `-Python C:\path\to\python.exe` to pick an interpreter.

Run from source while working on the UI:

```powershell
pythonw src\polystrata_gui.pyw
```

Capture a running window for the docs:

```powershell
python scripts\shot_gui.py PolyStrata docs\screenshots\polystrata_ui_current.png
```

## Repository layout

```text
src/polystrata_gui.pyw   Tkinter application source (single file)
assets/polystrata.ico    Multi-size application icon
scripts/build.ps1        Rebuild dist/PolyStrata.exe with PyInstaller
scripts/shot_gui.py      Dev helper: capture a window with PrintWindow
cli/                     PowerShell controller and thin wrappers
docs/mockup.png          Original UI design mockup
docs/screenshots/        App, loading, model library and Settings captures
dist/PolyStrata.exe      Prebuilt one-file executable
LICENSE                  MIT
```

## Local configuration

The machine-specific constants sit at the top of `src/polystrata_gui.pyw`:

```python
BASE = Path(r"E:\AI\PolyStrata\terminal")
HOST_IP = "192.168.18.209"
DEFAULT_PORT = 8080
```

`DATA_ROOT` is derived from `BASE` as `<BASE.parent>\<BASE.parent.name>-data` (for example
`E:\AI\PolyStrata-data`), so changing the engine path moves the data folder with it. Update
`HOST_IP` if the LAN address changes, then rebuild the exe. The chosen port is not compiled in; it
lives in `%APPDATA%\PolyStrata-Control\settings.json`.

## Notes and caveats

- **LAN exposure:** the run config binds the engine to `0.0.0.0` and the app can open an inbound
  firewall rule so other devices can reach it. The API still requires the Bearer key from the run
  config. Keep it on a trusted network, or untick the firewall update in Settings for local-only use.
- **Deletion is permanent:** the confirmation dialog is there for a reason. The code only removes
  paths under the derived `PolyStrata-data` root and skips units shared with other installed configs,
  but it cannot undo a confirmed delete.
- **Fit badges are estimates:** they reflect the 8 GB VRAM / 32 GB RAM machine this was built on.
  Quantization, context size and other workloads can shift the result.
- The app is not affiliated with PolyStrata or the model authors.

## License

[MIT](LICENSE)
