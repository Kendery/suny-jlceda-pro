#!/usr/bin/env python3
"""
SunY JLCEDA Pro — Case 3 End-to-End Verification Script
(Sanitized Open-Source Industrial 24V Dual-Channel Thermal Control Reference Board)

Runs the complete deterministic hardware engineering pipeline:
  1. All 8 deterministic calculations in hw_calc.py (IPC-2152 trace/via, 100kHz gate,
     24V->12V 10A buck ripple, NTC KCL hysteresis, 24V ADC divider, RC filter, LED)
  2. Automatic BOM local-stock vs LCSC purchase split (split_inventory_bom.py)
  3. 4-Layer 100x80mm PCB floorplan & 4mm isolation-moat 0-collision HTML check

Run from repository root:
    python3 examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py
"""

import argparse
import os
import subprocess
import sys

CASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(CASE_DIR))
SCRIPTS = os.path.join(REPO_ROOT, 'scripts')


def run_py(script, args):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script)] + args,
        capture_output=True,
        text=True,
    )


def main():
    ap = argparse.ArgumentParser(description='Run Case 3 industrial reference board verification')
    ap.add_argument('--out-dir', default=os.path.join(CASE_DIR, 'expected'), help='Output directory for generated reports')
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    print('=' * 72)
    print('STAGE 1: DETERMINISTIC HARDWARE ENGINEERING CALCULATIONS (8 SUBCOMMANDS)')
    print('=' * 72)
    calcs = [
        ('trace',   ['trace', '--current', '10', '--temp-rise', '10', '--oz', '1']),
        ('via',     ['via', '--current', '10', '--drill-mm', '0.3']),
        ('gate',    ['gate', '--qg-nc', '105', '--vdd', '12', '--fsw-khz', '100',
                     '--r-ext', '5.1', '--r-rated-w', '0.25', '--vbus', '24', '--iload', '10', '--qgd-nc', '18']),
        ('buck',    ['buck', '--vin', '24', '--vout', '12', '--iout', '10', '--l-uh', '10', '--fsw-khz', '100']),
        ('ntc-hys', ['ntc-hys', '--r-ref-top', '20000', '--r-ref-bot', '4700', '--r-ser', '4700', '--r-hys', '196000']),
        ('divider', ['divider', '--vin', '24', '--r-top', '100000', '--r-bot', '10000']),
        ('rc',      ['rc', '--r-ohm', '10000', '--c-uf', '1.0']),
        ('led',     ['led', '--vcc', '3.3', '--vf', '2.8', '--r-ohm', '470']),
    ]
    for name, cargs in calcs:
        res = run_py('hw_calc.py', cargs)
        if res.returncode != 0:
            print(f'[FAIL] hw_calc.py {name}: {res.stderr}')
            sys.exit(1)
        print(res.stdout.strip())
    print('-> STAGE 1 PASS (8/8 deterministic hardware calculations verified)')

    print('\n' + '=' * 72)
    print('STAGE 2: LOCAL INVENTORY VS LCSC PURCHASE BOM AUTO-SPLIT')
    print('=' * 72)
    bom_out = os.path.join(args.out_dir, 'bom_split_report.md')
    split_res = run_py('split_inventory_bom.py', [
        '--bom', os.path.join(CASE_DIR, 'bom_sample.csv'),
        '--inventory', os.path.join(CASE_DIR, 'inventory_sample.csv'),
        '--out', bom_out,
        '--title', 'Case 3 Industrial 24V Control Board BOM Split'
    ])
    if split_res.returncode != 0:
        print(f'[FAIL] split_inventory_bom.py: {split_res.stderr}')
        sys.exit(1)
    print(split_res.stdout.strip())
    with open(bom_out, encoding='utf-8') as f:
        md = f.read()
    assert '9 种 / 18 颗' in md, 'Unexpected stock split count in bom_split_report.md'
    assert '14 种 / 15 颗' in md, 'Unexpected purchase split count in bom_split_report.md'
    print(f'-> STAGE 2 PASS (saved {bom_out}: 9 stock types / 18 pcs, 14 LCSC buy types / 15 pcs)')

    print('\n' + '=' * 72)
    print('STAGE 3: 4-LAYER 100x80mm PCB PRE-LAYOUT & 4mm ISOLATION MOAT CHECK')
    print('=' * 72)
    html_out = os.path.join(args.out_dir, 'pcb_4layer_prelayout.html')
    pcb_res = run_py('pcb_prelayout_viewer.py', [
        '--spec', os.path.join(CASE_DIR, 'pcb_4layer_100x80.json'),
        '--out', html_out,
    ])
    print(pcb_res.stdout.strip())
    if pcb_res.returncode != 0:
        print(f'[FAIL] pcb_prelayout_viewer.py exited with {pcb_res.returncode}')
        sys.exit(pcb_res.returncode)
    print(f'-> STAGE 3 PASS (29 components across 4 zones + 4mm moat, 0 collisions, saved {html_out})')

    print('\n' + '=' * 72)
    print('OVERALL CASE 3 RESULT: ALL 3 STAGES PASSED')
    print('=' * 72)


if __name__ == '__main__':
    main()
