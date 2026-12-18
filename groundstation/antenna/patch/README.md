# Patch antenna: 869.525 MHz RHCP ground-station antenna

A flat, wide-beam, right-hand circularly polarised (RHCP) patch antenna for the 869.525 MHz
telemetry link (EU 868 MHz band, high-power sub-band). One 2-layer PCB, 160 x 160 mm, carries
the patch and its single microstrip feed; an edge-launch SMA connector takes the coax.
A printable weather-sealed tray and an acrylic window turn it into a ground-station unit.

The design is simulated with the openEMS FDTD solver. The figures in
[docs/research.md](docs/research.md) are simulation results (`fab/results.json`).

## Licence

The whole Telemetry repository, including this folder, is licensed under CERN-OHL-S-2.0:
see [LICENSE](../../../LICENSE) at the repository root. A separate licence for the Python
tools and for the documentation has not been chosen yet.

## What is source and what is generated

| Part | Source (edit this) | Generated from it |
|---|---|---|
| Board | `config.py` (parameters) and `src/` (geometry, `kicad_export.py`) | `fab/patch_antenna.kicad_pcb`, written by `run.py` or by `python -m src.kicad_export` (there is no schematic: the board is copper geometry and an SMA land pattern, no placed components) |
| Gerbers and drill | `fab/patch_antenna.kicad_pcb` | `fab/gerbers/` (tracked plot, see `fab/export_gerbers.ps1`) and the packages written by `fab.py` |
| Enclosure tray | `casing/enclosure.py` | `casing/enclosure.scad` (OpenSCAD), `casing/radome_window.dxf` |
| Simulation | `run.py`, `config.py`, `src/` | `fab/results.json` (result of the last final run) |

The generated board file is tracked on purpose: it is the file a manufacturer or a KiCad user
opens.

## Folder map

| Path | What it is |
|---|---|
| `config.py`, `run.py`, `src/` | Parameters, simulation driver, geometry, optimiser, KiCad export |
| `tests/` | Simulation stages and tools (`stage*.py`, `tool_*.py`, `board_sweep.py`) and the one real test, `test_no_drift.py` |
| `fab/` | The KiCad board, the tracked Gerber plot, the re-plot script and the pre-commit hook |
| `fab.py` | The check before an order: design rule check, solder-mask check, fresh Gerber and drill package |
| `casing/` | Enclosure generator, its OpenSCAD output and the radome window outline |
| `docs/` | [fab_order.md](docs/fab_order.md) (how to order the board), [research.md](docs/research.md) (design rationale), [bom.csv](docs/bom.csv) (bill of materials), [sourcing_worksheet.csv](docs/sourcing_worksheet.csv) (prices and alternatives) |
| `archive/` | Artwork that `src/kicad_export.py` draws on the board silkscreen |
| `SETUP.md` | Toolchain setup (openEMS and Python 3.14) |

## Ordering the board

Read [docs/fab_order.md](docs/fab_order.md). The laminate (Nan Ya NP-140F, relative
permittivity 4.15) decides the resonance, so it has to be stated on the order. Before an
order, run the fab check from the repository root:

```
python groundstation/antenna/patch/fab.py
```

## Rebuilding

The toolchain is Windows-oriented (paths and install locations are searched for on Windows;
other systems need the environment variables named in `SETUP.md`). It needs Python 3.14 (the
openEMS bindings are `cp314` wheels), a native openEMS install, KiCad 8 or newer for the fab
check, and OpenSCAD for the enclosure. [SETUP.md](SETUP.md) has the steps. The fab check
itself needs only Python 3 and KiCad (`python groundstation/antenna/patch/fab.py --selftest`
needs no KiCad).

## Parts outside this design

These are not part of the open design files; they are bought or made elsewhere. Their
datasheets belong to their makers and are not stored in this repository.

- Laminate: Nan Ya NP-140F, 1.6 mm, ordered with the board
- SMA end-launch connector (the board's land pattern is drawn for the Wuerth 60312202114514)
- Cast acrylic window, nylon M3 screws, gasket cord, ePTFE breather patch (see
  [docs/bom.csv](docs/bom.csv))

## Version

No release has been tagged yet. The hardware needs a version number or release date, on the
board and here, before it is registered anywhere.
