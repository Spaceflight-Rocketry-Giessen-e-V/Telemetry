# -*- coding: utf-8 -*-
"""Guard: the single source of truth cannot silently drift.

Two authoritative sources:
  * config.py           - the LOCKED design inputs (geometry, substrate, mounting).
  * fab/results.json    - the VALIDATED sim outputs (metrics), written by an openEMS run.

Everything else (board, gerbers, enclosure, silk, datasheet) derives from these. This test
fails if they disagree, or if the datasheet stops quoting the locked numbers - so a change
in one place that is not propagated is caught HERE instead of shipping a mismatched board.

    python tests/test_no_drift.py     # standalone PASS/FAIL (exit 1 on drift)
    pytest tests/test_no_drift.py     # or under pytest
"""
import _bootstrap  # noqa: F401  - project root on sys.path (no openEMS solve needed)
import json
import os
import re
import sys

import config

_HERE    = os.path.dirname(os.path.abspath(__file__))
_ROOT    = os.path.dirname(_HERE)
_RESULTS = os.path.join(_ROOT, 'fab', 'results.json')


def _results():
    with open(_RESULTS, encoding='utf-8') as f:
        return json.load(f)


# config.py (source of truth)  <->  results.json key  (validated record)
_GEOM = [
    ('W',         config.W_CP_INIT,           'W_mm'),
    ('trunc',     config.TRUNC_INIT,          'trunc_mm'),
    ('inset',     config.INSET_Y,             'inset_y_mm'),
    ('sub_hw',    config.SUB_HW_DEFAULT,      'sub_hw_mm'),
    ('epsR',      config.substrate_epsR,      'substrate_epsR'),
    ('thickness', config.substrate_thickness, 'substrate_h_mm'),
    ('f_MHz',     config.f_target / 1e6,      'f_target_MHz'),
]


def test_config_matches_results_json():
    """The board/enclosure geometry (config) must equal what was simulated (results.json)."""
    r = _results()
    bad = []
    for name, cfg, key in _GEOM:
        if key not in r:
            bad.append(f'{name}: results.json has no "{key}"')
        elif abs(float(cfg) - float(r[key])) > 1e-3:
            bad.append(f'{name}: config={cfg} != results.json={r[key]}')
    assert not bad, 'config.py <-> results.json DRIFT (re-run the sim or refreeze config):\n  ' \
                    + '\n  '.join(bad)


def test_datasheet_quotes_locked_numbers():
    """docs/research.md (the datasheet) must quote the current locked dimensions/substrate."""
    tokens = [f'{config.W_CP_INIT:g}', f'{config.TRUNC_INIT:g}', f'{config.INSET_Y:g}',
              f'{2 * config.SUB_HW_DEFAULT:g}', f'{config.substrate_epsR:g}',
              f'{config.f_target / 1e6:g}', config.substrate_material]
    txt = open(os.path.join(_ROOT, 'docs', 'research.md'), encoding='utf-8').read()
    missing = [t for t in tokens if t not in txt]
    assert not missing, 'docs/research.md no longer quotes the locked design: ' + ', '.join(missing)


_BOARD = os.path.join(_ROOT, 'fab', 'patch_antenna.kicad_pcb')


def _board():
    with open(_BOARD, encoding='utf-8') as f:
        return f.read()


def test_board_declares_the_stackup():
    """The board's stackup names the laminate (config.py's NP-140F, eps_r, tan d, 1.6 mm) and a
    surface finish, so the Gerber job file does not fall back to KiCad's FR4 / finish None."""
    txt = _board()
    core = re.search(r'\(layer "dielectric 1"[^\n]*', txt)
    assert core, 'fab/patch_antenna.kicad_pcb declares no stackup (re-run src/kicad_export.py)'
    core = core.group(0)
    bad = []
    if config.substrate_material not in (re.search(r'\(material "([^"]*)"', core) or [None, ''])[1]:
        bad.append(f'material is not {config.substrate_material}')
    for key, want in (('epsilon_r', config.substrate_epsR), ('loss_tangent', config.substrate_tanD)):
        got = re.search(r'\(%s ([\d.]+)\)' % key, core)
        if not got or abs(float(got.group(1)) - want) > 1e-6:
            bad.append(f'{key} is {got and got.group(1)}, config.py says {want}')
    total = sum(float(t) for t in re.findall(r'\(layer "[^"]+" \(type "[^"]+"\) \(thickness ([\d.]+)\)', txt))
    if abs(total - config.substrate_thickness) > 1e-3:
        bad.append(f'stackup adds up to {total:g} mm, config.py says {config.substrate_thickness}')
    finish = re.search(r'\(copper_finish "([^"]*)"\)', txt)
    if not finish or finish.group(1) in ('', 'None'):
        bad.append('no copper finish declared')
    assert not bad, 'board stackup disagrees with config.py: ' + '; '.join(bad)


def test_silk_meets_fab_minimums():
    """JLCPCB silkscreen minimums: every silk text >= 1.0 mm high with a stroke >= 0.15 mm, every
    silk line >= 0.15 mm (src/kicad_export.py SILK_TEXT_MIN / SILK_PEN_MIN)."""
    txt = _board()
    bad = []
    for m in re.finditer(r'\(gr_text "([^"]*)"\s*\(at [^)]*\) \(layer "[FB]\.SilkS"\)\s*'
                         r'\(effects \(font \(size ([\d.]+) [\d.]+\) \(thickness ([\d.]+)\)\)', txt):
        if float(m.group(2)) < 1.0 - 1e-9 or float(m.group(3)) < 0.15 - 1e-9:
            bad.append(f'text "{m.group(1)[:30]}" size {m.group(2)} thickness {m.group(3)}')
    for m in re.finditer(r'\(gr_line \(start [^)]*\) \(end [^)]*\) \(layer "[FB]\.SilkS"\) '
                         r'\(width ([\d.]+)\)', txt):
        if float(m.group(1)) < 0.15 - 1e-9:
            bad.append(f'silk line width {m.group(1)}')
    assert not bad, 'silk below the fab minimum: ' + '; '.join(bad[:6])


if __name__ == '__main__':
    fails = 0
    for fn in (test_config_matches_results_json, test_datasheet_quotes_locked_numbers,
               test_board_declares_the_stackup, test_silk_meets_fab_minimums):
        try:
            fn()
            print(f'PASS  {fn.__name__}')
        except AssertionError as e:
            fails += 1
            print(f'FAIL  {fn.__name__}\n  {e}')
    print('\nno-drift:', 'OK' if not fails else f'{fails} FAILURE(S)')
    sys.exit(1 if fails else 0)
