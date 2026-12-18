# PolyStrata Control

A small dark Windows panel for running PolyStrata / Inkling 2 Mini on my old desktop PC, without living in a terminal. I drive the same local server from the Windows box and from my Mac.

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

PolyStrata's engine works. Running it every day from PowerShell got old.

The model lives on my old Windows desktop PC (i7-8700K, RTX 2070 SUPER, 8 GB VRAM, 32 GB RAM). There, a local Inkling 2 Mini install is a 13 GB GGUF, tokenizer files and a Python server. Cold loads take a minute or two. Switching models meant stopping the right process, picking another config and waiting again. Changing the port meant editing launch commands and remembering the firewall rule. Deleting a model meant working out which folders belonged to which config before touching anything.

So I wrapped that routine in a Tkinter panel: start, stop and restart the engine, watch the load as it happens, switch installed models, copy the API details, change the port and delete old weights without guessing. The panel is for the old desktop; the Mac reaches the same server over the LAN using the LAN URL and Bearer key. It is built around my PolyStrata install path, not as a universal installer.

## What it does

- Start, stop and restart the local server, with buttons that lock while a request is in flight.
- Switch models from installed `terminal\strata-*.json` run configs; a running engine restarts on the new model.
- Show loading progress with a pulsing dot, moving segment bar, elapsed timer and one live line from `strata-gui-server.log`, then switch back to VRAM and free-RAM readouts.
- Copy Local API, LAN API and masked API key from the endpoints card, or hit **Copy All** for both URLs, the key and the monitor URL in one go.
- Open the built-in Monitor already signed in: the button hands the configured key to PolyStrata's page once, which keeps it in that browser and strips it from the address bar.
- Change the API port from Settings, with endpoint preview, busy-port check, optional firewall update and an engine restart.
- Edit the token context (1,024–1,048,576) on an animated rail with a VRAM budget estimate, live FIT/TIGHT/TOO BIG checker, RoPE scaling above 262,144 and automatic rollback if a reload fails.
- Browse a 16-family model library with fit estimates for this 8 GB card and install shortcuts that open PolyStrata's setup console.
- Delete installed models safely: the plan shows every path and how much space it frees, keeps units shared with other configs and blocks the running or loading model.

## Screens

| Loading state | Model library |
| --- | --- |
| <img src="docs/screenshots/loading.png" alt="Loading screen with live log tail and elapsed timer" width="380"> | <img src="docs/screenshots/models.png" alt="Model library with installed models and safe delete buttons" width="430"> |

The Settings capture is in `docs/screenshots/settings.png`; the original and context-redesign mockups are in `docs/mockup.png` and `docs/mockup_context.png`.

## Quick start

1. Install PolyStrata under `E:\AI\PolyStrata` with its `.venv`, `serve\server.py` and `terminal\strata-*.json` configs. Models live in the sibling `E:\AI\PolyStrata-data`, under `models\<name>` and `packs\<name>`.
2. Run `dist\PolyStrata.exe` or the **PolyStrata Control** desktop shortcut.
3. Hit **Start**. The loading card shows elapsed time and the latest engine log line while it warms up.
4. Once the pill turns green, the API is at `http://127.0.0.1:8080/v1`, the monitor is at `http://127.0.0.1:8080/`, and the LAN URL sits in the endpoints card for the Mac or other devices.

## How it works

```mermaid
flowchart LR
    GUI["PolyStrata Control\nTkinter GUI"] -->|start / stop| Server["serve/server.py"]
    Server --> Engine["strata-poly.exe"]
    GUI -->|reads models and key| Config["terminal/strata-*.json"]
    GUI -->|tails while loading| Log["strata-gui-server.log"]
    GUI -->|reads and saves port| Settings["%APPDATA%\PolyStrata-Control\settings.json"]
```

The app starts the engine through `.venv\Scripts\python.exe serve\server.py --engine strata --config <config> --port <port>`. Installed models come from `terminal\strata-*.json`; context size comes from `--max-context`, and model folders are resolved from the same config. The chosen port lives in `settings.json`, which `cli\polyctl.ps1` reads too.

Tkinter keeps the build at one ~12.6 MB exe with no browser runtime or extra packages. Cards, pills, icons, scrollbars and the segmented VRAM bar are drawn on Tk canvases; the title bar uses Windows 11 DWM dark attributes.

## Changing the port and context

Click **Settings** in the header. Settings accepts ports 1024–65535, rejects a port in use, previews the new local and LAN URLs, saves the choice and restarts a running engine. The optional firewall tick replaces the inbound `PolyStrata <port>` rule and asks for UAC approval once.

The same dialog edits token context from 1,024 to 1,048,576 tokens. A clickable log-scale rail with stops from 8K to 1M drives the value; above the trained 262,144 boundary it marks the RoPE yarn zone and writes the scaling flags automatically. The animated VRAM meter shows context cache, expert headroom and the fixed runtime base, while the fit badge estimates FITS, TIGHT or TOO BIG for this card. Saving while the engine runs reloads the model, verifies the new context through `/v1/models`, and rolls back to the previous value if the load fails. The value lives in `--max-context` inside the selected run config's `args`.

## Managing models

**Models…** lists installed models with their config, disk usage and a Delete button, then a searchable, filterable catalog of 16 families with FIT / TIGHT / TOO BIG estimates for this machine. Install opens PolyStrata's setup console.

Deletion builds a plan from the run config's arguments and path fields, so it covers GGUF or sharded weights, tokenizer pack, draft files, config and log. Confirmation lists each path and the total freed; assets go before the config so a failed delete leaves the model usable. Anything another installed config references is skipped.

## CLI and build

The companion CLI under `cli/` uses the same settings file:

```powershell
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 status
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 start
powershell -ExecutionPolicy Bypass -File cli\polyctl.ps1 stop
```

`poly-status.cmd`, `poly-start.cmd` and `poly-stop.cmd` are PATH-friendly wrappers. Copies also sit in `C:\Users\gabif\bin` on this machine for SSH.

Rebuild the exe with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

The script creates a temporary `.venv-build`, installs PyInstaller, stops any running `PolyStrata` process and writes `dist\PolyStrata.exe`. Tested on Python 3.15 with Tk 9.0; the source also runs on Python 3.12 with Tk 8.6.

## Notes

- Machine-specific constants sit at the top of `src/polystrata_gui.pyw`: `BASE`, `HOST_IP`, `DEFAULT_PORT`. `DATA_ROOT` is derived from `BASE` as `<parent>\<parent-name>-data`, so moving the engine moves the data folder with it. Edit and rebuild if your paths differ.
- The run config binds the engine to `0.0.0.0` and the optional firewall rule opens it to the LAN. The API still needs the Bearer key. Keep it on a trusted network, or leave the firewall box unticked.
- Deletion is permanent. Fit badges are estimates for 8 GB VRAM / 32 GB RAM, not guarantees.
- Open Monitor appends `?key=` to the URL. Stock PolyStrata web pages don't read that parameter; this install's `serve/web/app.js` and `monitor.js` take it once and keep the key in browser storage. Re-apply that small patch if you reinstall PolyStrata, or paste the key once under About > Settings.
- The GUI and EXE are Windows-only; a Mac client just uses the LAN API URL and key. Not affiliated with PolyStrata or the model authors. Code is MIT, see [LICENSE](LICENSE).

---

## Related

More Booplex tools for agents that care about quality:

- **[slopbuster](https://github.com/gabelul/slopbuster)** — AI text humanizer. 100+ patterns, two-pass audit, three-tier scoring. Makes AI-generated prose, code comments, and academic writing sound human.
- **[pixelslop](https://github.com/gabelul/pixelslop)** — Design-quality scanner. Opens real pages in Playwright, measures actual pixels, catches visual AI slop.
- **[pixeltamer](https://github.com/gabelul/pixeltamer-gpt-image-skill)** — Generate, edit, and compose images with gpt-image-2. Prompting doctrine, multiple backends, and recipes that work.
- **[stitch-kit](https://github.com/gabelul/stitch-kit)** — Design superpowers for coding agents. 35 skills for ideation, generation, and production conversion via Google Stitch MCP.

---

Built by Gabi @ [Booplex.com](https://booplex.com) — because a local model deserves a proper control panel, not another terminal tab. MIT.
