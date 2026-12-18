# Setup — RHCP Patch Antenna Optimizer

This project drives the [openEMS](https://www.openems.de/) FDTD solver through its
Python bindings. Those bindings (`CSXCAD`, `openEMS`) are **not on PyPI or conda**,
so `pip install -r requirements.txt` alone is **not** enough — `python run.py` will
otherwise fail with `ModuleNotFoundError: No module named 'CSXCAD'`.

There are three things that must all be in place; `run.py` checks for them on launch
and prints an actionable message if any is missing.

| # | Requirement | Why |
|---|-------------|-----|
| 1 | A native **openEMS** install (`CSXCAD.dll`, `openEMS.dll`, VTK/Qt5/boost DLLs) | The Python wheels are thin Cython wrappers; the actual solver lives in these DLLs. |
| 2 | **`OPENEMS_INSTALL_PATH`** pointing at that folder | The bindings call `os.add_dll_directory(os.environ['OPENEMS_INSTALL_PATH'])` at import to find the DLLs. `run.py` auto-detects `C:\Program Files\openEMS` if the variable is unset. |
| 3 | The `csxcad` + `openems` **wheels matching your Python minor** (`cp314` ⇄ Python 3.14) | A compiled-extension wheel only loads on the exact CPython minor it was built for. |

## Prerequisites

- **Python 3.14** (see [`.python-version`](.python-version)). The bundled bindings are
  `cp314` wheels; a 3.12/3.13 venv will reject them with *"not a supported wheel on
  this platform"*.
- A native **openEMS** install. The bindings are version-locked to it.

## Install (Windows)

```powershell
# 1. Native openEMS — install it so CSXCAD.dll / openEMS.dll exist on disk,
#    e.g. at C:\Program Files\openEMS, and (optionally) set the env var:
#       setx OPENEMS_INSTALL_PATH "C:\Program Files\openEMS"
#    run.py auto-detects C:\Program Files\openEMS, so the env var is optional
#    only when openEMS lives there.

# 2. Create the venv with Python 3.14 and install the PyPI deps:
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 3. Install the openEMS bindings from the wheels bundled in your openEMS
#    install (adjust the path; the cp tag must match your Python — cp314 here):
python -m pip install `
    "C:\Program Files\openEMS\python\csxcad-*-cp314-*.whl" `
    "C:\Program Files\openEMS\python\openems-*-cp314-*.whl"

# 4. Verify and run (run from this folder — run.py uses `import config` / `src.*`):
python -c "import CSXCAD, openEMS; print('bindings OK')"
python run.py
```

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `ModuleNotFoundError: No module named 'CSXCAD'` | Step 3 not done — bindings not in this venv. | Install the wheels (step 3) into the venv you launch with. |
| `ImportError: DLL load failed while importing CSXCAD` | DLLs not found: no native openEMS, or `OPENEMS_INSTALL_PATH` wrong/unset and openEMS isn't at `C:\Program Files\openEMS`. | Install native openEMS (step 1) and set `OPENEMS_INSTALL_PATH` to its folder. |
| `... is not a supported wheel on this platform` | Python minor ≠ the wheel's `cp` tag (e.g. `cp310` wheel into a 3.14 venv). | Use a Python whose version matches the wheels, or get wheels built for your Python. |

## Fab package (Gerbers + drill)

`fab.py` makes the fab package from `fab/patch_antenna.kicad_pcb` in one command. It
needs only Python 3 and KiCad 8 or newer, not the openEMS setup above: it finds
`kicad-cli` by itself (`--cli PATH`, then `KICAD_CLI`, then PATH, then the standard KiCad
install, newest version first).

```powershell
python groundstation/antenna/patch/fab.py
```

(Run from the repository root. The script finds the board next to itself, wherever it is run
from, so any path to it works.)

How it fits with the other fab files: `fab/export_gerbers.ps1` re-plots the tracked set
`fab/gerbers/` and zips it as `fab/patch_antenna_gerbers.zip`, the set JLCPCB processed in
August 2026; `fab/hooks/pre-commit` refuses a commit that changes the board without that
re-plot; [docs/fab_order.md](docs/fab_order.md) is the order form. `fab.py` is the check
before an order. It plots a fresh set of its own and sets `fab/gerbers/` against it; when
the two differ in a fab layer, the holes or the outline, the report says the tracked plot is
stale and names `export_gerbers.ps1`. It never writes into `fab/gerbers/` or the zip.

What it does:

- runs kicad-cli's design rule check first and reports every finding. The five this board
  has on purpose (the SMA lands and the ground plane reach the board edge; the back-silk
  sunburst is cut by an M3 hole) are listed in `fab.ACCEPTED` with their reasons. Any other
  error, or an accepted entry that no longer occurs, stops the run;
- plots F.Cu, B.Cu, F.Mask, B.Mask, F.SilkS, B.SilkS and Edge.Cuts, plus the drill as
  Excellon with plated and non-plated holes in separate files (NPTH is empty: the four M3
  holes are circles on Edge.Cuts). The drill maps are kept out of the archive;
- checks, from the plotted gerbers, that the whole top copper is free of solder mask (the
  simulation models bare copper);
- writes everything into a new, git-ignored folder `fab/GRBR/<date>/`:
  `patch_antenna_gerbers_<date>.zip`, `drc.json`, `fab-report.txt` and `drill-map/`. It never
  overwrites the board file or an existing archive (a second run on the same day gets
  `<date>_2`). `--out` puts that folder elsewhere, on any drive;
- sets the new archive against `fab/gerbers/` (layers, holes, outline, geometry per layer).
  The new set leaves out `F.Fab` and splits the drill into PTH and NPTH, on purpose; neither
  counts as a difference;
- reads gerbers only as leading-zero, absolute coordinates (what KiCad writes) and refuses the
  rest by name (for example trailing-zero `FST` files); the mask check also needs the mask
  file to state a negative polarity. A fab's own CAM archive (JLCPCB's extension-less
  `tl`, `bl`, `ts`, `bs`, `to`, `bo`, `ko` and `drl` files) is recognised by those names, so
  `--compare` can set it against the new package. Its geometry differs by design (the fab
  reworks the data), but its layers, holes and outline are comparable;
- if kicad-cli fails in the middle of a run, the report is still saved and the SAFETY check
  still runs.

To set it against an older archive as well (repeatable; a zip or a folder, on any drive):

```powershell
python groundstation/antenna/patch/fab.py --compare groundstation/antenna/patch/fab/patch_antenna_gerbers.zip
```

To test the checks themselves (no KiCad needed):

```powershell
python groundstation/antenna/patch/fab.py --selftest
```

The order must state the laminate (NP-140F, εr 4.15) and a surface finish for the bare top
copper. The board declares that stackup (`src/kicad_export.py`, values from `config.py`: Nan Ya
NP-140F, 2 layers, 1.6 mm, εr 4.15, lead-free HASL), so the job file in the archive names it
instead of KiCad's default FR4 and no finish, and `fab.py` prints it under "STACKUP". The order
form and the Remarks still say it too (see "Laminate" in [docs/fab_order.md](docs/fab_order.md)
and the pre-fab gates in [docs/research.md](docs/research.md) §9): JLCPCB takes the order form,
not the job file.

## A note on reproducibility

The bindings are **not redistributable from any public index**, and the openEMS build
currently in use here is a **local/custom build** (its `cp313`/`cp314` wheels were built
in Oct 2025; the only public release, `v0.0.36`, is from Oct 2023 and ships `cp310`
wheels). That means a teammate **cannot** reproduce this exact setup from an upstream
download — they need the same openEMS build and matching wheels.

How to distribute that build to teammates (self-host your wheels + native runtime, or
standardize on a Python version that has an official openEMS release) is an **open
decision** — this document and `run.py`'s preflight check are the interim safety net so
launches fail with clear guidance rather than a stack trace.
