# PolyStrata Control

Dark desktop control panel for the local PolyStrata / Inkling 2 Mini LLM engine.

![PolyStrata Control UI](docs/screenshots/polystrata_ui_current.png)

## What it does

- Start / Stop / Restart the local engine on port `8080`, with a loading-aware status card
- Windows 11 dark title bar, custom rounded cards, prism logo and app icon
- Segmented GPU VRAM bar, free system RAM readout, run status pill
- Model dropdown populated from installed `E:\AI\PolyStrata\terminal\strata-*.json` configs
- Model picker switches models and restarts the engine if it is already running
- Endpoints card (local API, LAN API, masked API key) with a copy button on every row
- Open Monitor, Copy API Key, Copy All and Models footer actions; Copy All copies both API URLs, the API key and the monitor URL
- Model library dialog: installed models with disk usage and Delete buttons, searchable/filterable
  two-column catalog of supported families with fit badges and Install buttons
- Safe Delete flow: confirmation dialog lists the run config, log, model files and tokenizer packs
  to remove, frees the stated disk space, keeps files shared with another installed model, and blocks
  deleting a running model until it is stopped

![Model library](docs/screenshots/models.png)

## Layout

```
src/polystrata_gui.pyw   Tkinter application source
assets/polystrata.ico    Application icon
scripts/build.ps1        Build dist/PolyStrata.exe with PyInstaller
scripts/shot_gui.py      Dev helper: capture the running window with PrintWindow
docs/mockup.png          UI design mockup
docs/screenshots/        Current app and Model library screenshots
dist/PolyStrata.exe      Prebuilt one-file executable (committed for convenience)
```

## Run

Double-click the Desktop or Start Menu shortcut **PolyStrata Control**, or run:

```
E:\AI\PolyStrata-Control\dist\PolyStrata.exe
```

The app talks to the engine installed at `E:\AI\PolyStrata\terminal` (its `.venv`,
`serve\server.py`, and `strata-*.json` configs). If the engine path or LAN IP changes,
update the constants at the top of `src/polystrata_gui.pyw` and rebuild.

## Rebuild

Requires Python with Tk (`3.15` + Tk 9.0 used here):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

The script creates a temporary `.venv-build`, installs PyInstaller, and writes
`dist\PolyStrata.exe`. Pass `-Python C:\path\to\python.exe` to choose an interpreter.

## Dev notes

- Test UI changes with `pythonw src\polystrata_gui.pyw` (or run the built exe).
- Capture the running window:

```powershell
E:\AI\PolyStrata\terminal\.venv\Scripts\python.exe scripts\shot_gui.py PolyStrata docs\screenshots\polystrata_ui_current.png
```

- CLI controls (`poly-start.cmd`, `poly-stop.cmd`, `poly-status.cmd`, `polyctl.ps1`)
  remain in `C:\Users\gabif\bin` for PATH/SSH access.
