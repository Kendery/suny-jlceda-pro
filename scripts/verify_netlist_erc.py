#!/usr/bin/env python3
"""
Verify EasyEDA Pro CLI ERC + Protel2 Netlist export JSON.

Usage:
    python3 verify_netlist_erc.py <step5a_result.json> [--check-nets NET1,NET2,...]

Exit code 0 if:
  - Top-level JSON ok == True
  - Zero fatal / error DRC items
  - Zero electrical warning DRC rules (SHOWFLOATING, SHOWDANDLING, CHECKFLOATPIN,
    ONENETNAME, NETOBJECTONGRID)
  - Zero single-pin nets in Protel2 netlist
"""

import argparse
import collections
import json
import sys

ELECTRICAL_WARN_RULES = {
    'SHOWFLOATING',
    'SHOWDANDLING',
    'CHECKFLOATPIN',
    'ONENETNAME',
    'NETOBJECTONGRID',
}


def parse_protel2_nets(netlist_text: str):
    nets = {}
    in_net = False
    cur = None
    for raw in netlist_text.splitlines():
        s = raw.strip()
        if s == '(':
            in_net = True
            cur = None
        elif s == ')':
            in_net = False
            cur = None
        elif in_net:
            if cur is None:
                cur = s
                nets[cur] = []
            else:
                nets[cur].append(s)
    return nets


def main():
    ap = argparse.ArgumentParser(description='Verify JLCEDA Pro ERC and Protel2 Netlist')
    ap.add_argument('result_json', help='Path to CLI invoke JSON output containing drcViolations and netlistProtel2')
    ap.add_argument('--check-nets', default='', help='Comma-separated key net names to inspect')
    args = ap.parse_args()

    data = json.load(open(args.result_json, encoding='utf-8'))
    if not data.get('ok'):
        print('FAIL: CLI invoke returned ok=false:', data.get('error'))
        sys.exit(1)

    val = data['value']
    drc = val.get('drcViolations', [])
    if not isinstance(drc, list):
        print('FAIL: Unexpected drcViolations format:', drc)
        sys.exit(1)

    counts = collections.Counter((x.get('type'), x.get('rule')) for x in drc)
    print(f'DRC total entries: {len(drc)}')
    for (dtype, rule), cnt in sorted(counts.items()):
        print(f'  [{dtype}] {rule}: {cnt}')

    fatal_or_err = [x for x in drc if x.get('type') in ('fatal', 'error')]
    elec_warns = [x for x in drc if x.get('rule') in ELECTRICAL_WARN_RULES]

    nl = val.get('netlistProtel2', '')
    nets = parse_protel2_nets(nl)
    single_pin = {k: v for k, v in nets.items() if len(v) < 2}

    print(f'Total Protel2 nets: {len(nets)}')
    print(f'Single-pin nets: {len(single_pin)}')
    for k, v in sorted(single_pin.items()):
        print(f'  SINGLE-PIN: {k} -> {v}')

    if args.check_nets:
        print('\nRequested key nets:')
        for kn in [x.strip() for x in args.check_nets.split(',') if x.strip()]:
            pins = nets.get(kn)
            if not pins:
                print(f'  {kn:18s}: MISSING!')
            else:
                preview = pins if len(pins) <= 10 else pins[:6] + ['...']
                print(f'  {kn:18s} ({len(pins):3d}): {preview}')

    failed = False
    if fatal_or_err:
        print(f'\nFAIL: Found {len(fatal_or_err)} fatal/error DRC violations.')
        failed = True
    if elec_warns:
        print(f'\nFAIL: Found {len(elec_warns)} electrical DRC warnings ({set(x.get("rule") for x in elec_warns)}).')
        failed = True
    if single_pin:
        print(f'\nFAIL: Found {len(single_pin)} single-pin nets.')
        failed = True

    if failed:
        sys.exit(2)

    print('\nPASS: 0 fatal/error, 0 electrical warnings, 0 single-pin nets.')


if __name__ == '__main__':
    main()
