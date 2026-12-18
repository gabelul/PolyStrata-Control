# PolyStrata Control

**A dark, native-feeling Windows desktop controller for a local PolyStrata / Inkling 2 Mini LLM engine.**

Start and stop the engine, switch models, watch loading progress with a live server-log tail, change the API port, copy endpoints, and manage installed models — all from one small window.

<p align="center">
  <img src="docs/screenshots/polystrata_ui_current.png" alt="PolyStrata Control running" width="720">
</p>

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white"></a>
  <img alt="Tkinter" src="https://img.shields.io/badge/UI-Tkinter-FF6F00">
  <img alt="Windows 10 | 11" src="https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D4?logo=windows&logoColor=white">
  <img alt="PyInstaller one-file exe" src="https://img.shields.io/badge/Build-PyInstaller-2B2D42">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-3fb950"></a>
  <a href="https://github.com/gabelul/PolyStrata-Control/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/gabelul/PolyStrata-Control"></a>
</p>

> [!NOTE]
> This is a local control panel for an existing PolyStrata installation. The engine, model weights and
> PolyStrata itself are **not** included in this repository. The default paths and LAN IP target a
> specific machine; see [Local configuration](#local-configuration) to adapt them.

## Features

| Area | What it does |
| --- | --- |
| **Engine control** | Start, Stop and Restart the local engine; status pill and buttons update live. |
| **Model selector** | Lists installed run configs (`terminal/strata-*.json`); switching while running restarts the engine on the new model. |
| **Loading feedback** | Pulsing amber status dot, animated segment sweep, elapsed timer and a live tail of the server log; controls are disabled until ready. |
| **Port settings** | Change the API/monitor port with validation and live URL preview; restarts a running engine and optionally updates the Windows Firewall rule. |
| **Endpoints & clipboard** | Copy Local API, LAN API, API key individually, or use **Copy All** for every endpoint plus the monitor URL. |
| **Model library** | Installed models with on-disk size and Delete actions; searchable, filterable catalog of supported model families with fit badges and Install buttons. |
| **Safe deletion** | Confirmation lists every file/directory to remove, frees the stated space, keeps assets shared by another model, and blocks deleting a running/loading model. |
| **UI** | Windows 11 dark title bar, custom rounded cards, vector-drawn icons, segmented GPU VRAM bar, free RAM readout and prism app icon. |

## Screens

| Loading state | Model library |
| --- | --- |
| <img src="docs/screenshots/loading.png" alt="Loading state with animation and live log tail" width="380"> | <img src="docs/screenshots/models.png" alt="Model library dialog" width="430"> |
| **Port settings** | **Design mockup** |
| <img src="docs/screenshots/settings.png" alt="Port settings dialog" width="380"> | <img src="docs/mockup.png" alt="Original design mockup" width="430"> |

## Quick start

The prebuilt one-file executable is included at `dist\PolyStrata.exe`.

1. Install PolyStrata and the desired model under `E:\AI\PolyStrata` (the GUI expects the engine in
   `E:\AI\PolyStrata\terminal` with its `.venv`, `serve\server.py` and `strata-*.json` configs).
2. Run the app:
   - Double-click the **PolyStrata Control** desktop or Start Menu shortcut, or
   - launch `dist\PolyStrata.exe` directly.
3. Click **Start**. The first model load takes a minute or two on a modest GPU; the loading log tail
   shows progress, and the status switches to **Running** when the API answers.

The target machine used to build and test this is an RTX 2070 SUPER (8 GB VRAM) with 32 GB RAM;
the UI reads VRAM with `nvidia-smi` and system RAM with `GlobalMemoryStatusEx`.

## How it works

```mermaid
flowchart LR
    GUI["PolyStrata Control\ntkinter GUI"] -->|starts / stops| Server["serve/server.py"]
    Server --> Engine["strata-poly.exe"]
    GUI -->|reads model list & API key| Config["terminal/strata-*.json"]
    GUI -->|tails during loading| Log["strata-gui-server.log"]
    GUI -->|reads / saves port| Settings["%APPDATA%\\PolyStrata-Control\\settings.json"]
    GUI -->|HTTP /v1/models| Server
```

- The GUI starts the engine with the PolyStrata virtualenv Python:
  `.venv\Scripts\python.exe serve\server.py --engine strata --config <run-config> --port <port>`.
- Discovery scans `terminal\strata-*.json`; context length comes from `--max-context` in the run config.
- Installed model assets live under the sibling `PolyStrata-data` directory (automatically derived
  from the engine base path), split into `models\<name>` and `packs\<name>`.
- Only the Python standard library and Tk are needed at runtime; PyInstaller packages the app into
  one `.exe`.

### Local configuration

The machine-specific constants are at the top of `src/polystrata_gui.pyw`:

```python
BASE = Path(r"E:\AI\PolyStrata\terminal")
HOST_IP = "192.168.18.209"
DEFAULT_PORT = 8080
```

If your engine path, data folder or LAN IP differs, update those values and rebuild. The data root
is derived from `BASE` as `<BASE.parent>\<BASE.parent.name>-data`
(for example `E:\AI\PolyStrata-data`). Port settings are stored separately in
`%APPDATA%\PolyStrata-Control\settings.json`.

## Changing the port

Click the **Port 8080** chip next to the status pill (it changes to the active port). The Settings
dialog:

- validates ports in the range `1024–65535` and rejects a port already in use;
- previews the Local (`http://127.0.0.1:<port>/v1`) and LAN (`http://<HOST_IP>:<port>/v1`) URLs as you type;
- saves the port to `%APPDATA%\PolyStrata-Control\settings.json`;
- restarts a running engine on the new port immediately;
- optionally updates the `PolyStrata <port>` inbound Windows Firewall rule for LAN access (Windows
  shows a one-time UAC prompt).

The companion CLI reads the same settings file, so `polyctl.ps1` and the wrappers follow the port
automatically.

## Model library and safe deletion

Open **Models…** from the footer:

- The **Installed** section shows each installed run config, the planned on-disk size (model,
  tokenizer pack, run config and log), and a red **Delete** button.
- The catalog below the installed section lists supported families with notes, download sizes,
  fit badges (**FIT**, **TIGHT**, **TOO BIG**, **INSTALLED**) and **Install** buttons that launch
  PolyStrata's setup console (`START-HERE.bat --setup --family <family>`).
- Search filters both installed and catalog entries; **All / Installed / Fits** filter chips narrow
  the view.
- Deletion opens a confirmation dialog listing every asset path, its size, the total space freed,
  and any files skipped because another installed config still references them. Deletion is
  permanent; the run config is removed last so a failed asset removal leaves the model usable.
- A model that is currently running or loading cannot be deleted until it is stopped.

## Companion CLI

The PowerShell controller and thin wrappers are included under `cli/`:

```powershell
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 status
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 start
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 stop
```

`poly-start.cmd`, `poly-stop.cmd` and `poly-status.cmd` are PATH-friendly wrappers. Copies in
`C:\Users\gabif\bin` remain installed locally for SSH and PATH use.

## Repository layout

```text
src/polystrata_gui.pyw   Tkinter application source (single file)
assets/polystrata.ico    Multi-size application icon
scripts/build.ps1        Rebuild dist/PolyStrata.exe with PyInstaller
scripts/shot_gui.py      Dev helper: capture a running window via PrintWindow
cli/                     Companion PowerShell controller and wrappers
docs/mockup.png          Original UI design mockup
docs/screenshots/        Current app, loading, Model library and Settings captures
dist/PolyStrata.exe      Prebuilt one-file executable (committed for convenience)
LICENSE                  MIT
```

## Build from source

Requires Windows and Python with Tkinter (tested with Python 3.15 + Tk 9.0; source also runs on 3.12):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

The script creates a temporary `.venv-build`, installs PyInstaller, stops any running `PolyStrata`
process, and writes `dist\PolyStrata.exe` (one-file, no console window, icon embedded). Pass
`-Python C:\path\to\python.exe` to choose an interpreter.

Run from source during development:

```powershell
pythonw src\polystrata_gui.pyw
```

Capture a running window for the docs:

```powershell
python scripts\shot_gui.py PolyStrata docs\screenshots\polystrata_ui_current.png
```

## Notes and caveats

- **LAN exposure:** the run config binds the engine to `0.0.0.0` and the app creates an inbound
  firewall rule so other devices (such as a Mac) can reach the LAN endpoint. The API requires the
  run config's Bearer key, but only expose it on a trusted network; untick the firewall update in
  Settings for local-only use.
- **Model file safety:** deletion only removes paths inside the derived `PolyStrata-data` root,
  never the root itself, and skips any model/pack unit referenced by another installed config.
  Always check the confirmation dialog before deleting.
- **Not affiliated** with PolyStrata or its authors. PolyStrata and model weights keep their own
  licenses and terms.

## License

[MIT](LICENSE)
