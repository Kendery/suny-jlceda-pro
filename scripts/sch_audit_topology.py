#!/usr/bin/env python3
"""
SunY JLCEDA Pro — Read-Only Existing Schematic Topology, Circuit Rules & BOM Auditor.

Analyzes ANY existing Protel2 netlist (.net or export-verify erc_netlist.json) + optional BOM CSV/TSV
without touching the source project:
  1. Power Tree & Rail Discovery (GND/Power rails, IC fanout, decoupling capacitor presence)
  2. Automatic Circuit-Rule Sweeps:
     - Single-pin floating nets (P0)
     - Power rails with >=2 ICs missing decoupling capacitors (P1)
     - I2C SCL/SDA lines missing pull-up resistors (P1)
     - USB Type-C CC1/CC2 lines missing pull-down resistors (P0)
     - MCU NRST / BOOT0 floating or unprotected check (P1)
     - MOSFET Gate nets missing pull-down/series resistor check (P1)
  3. BOM Health & Cost Optimization (when --bom provided):
     - Netlist vs BOM 1:1 designator sync diff (P0)
     - Missing LCSC C-code supplier parts (P1)
     - Duplicate (Value, Footprint) rows that can be merged to save SMT feeder fees (P2)

Zero external dependencies (Python 3 stdlib only).
"""
import argparse
import csv
import io
import json
import os
import re
import sys
from collections import defaultdict


def load_netlist_text(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        raw = f.read()
    if path.endswith('.json') or raw.lstrip().startswith('{'):
        data = json.loads(raw)
        val = data.get('value', data)
        return val.get('netlistProtel2', ''), val.get('drcViolations', [])
    return raw, []


def parse_protel2_netlist(text):
    """Line-based Protel2 parser (immune to parentheses inside part comments like '10uF(0805)')."""
    nets = {}
    all_refs = set()
    in_comp = False
    in_net = False
    cur_net = None
    cur_pins = []

    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if ln == '[':
            in_comp = True
            continue
        if ln == ']':
            in_comp = False
            continue
        if in_comp:
            continue
        if ln == '(':
            in_net = True
            cur_net = None
            cur_pins = []
            continue
        if ln == ')':
            if in_net and cur_net and cur_pins:
                nets[cur_net] = cur_pins
            in_net = False
            cur_net = None
            cur_pins = []
            continue
        if in_net:
            if cur_net is None:
                cur_net = ln
            else:
                tok = ln.split()[0]
                if '-' in tok:
                    ref, pin = tok.split('-', 1)
                    ref, pin = ref.strip(), pin.strip()
                    if ref:
                        cur_pins.append((ref, pin))
                        all_refs.add(ref)
    return nets, all_refs


def load_bom_rows(path):
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8-sig')
    except Exception:
        text = raw.decode('utf-8', errors='replace')
    delim = '\t' if '\t' in text.splitlines()[0] else ','
    return list(csv.DictReader(io.StringIO(text), delimiter=delim))


def is_power_rail(name):
    u = name.upper()
    if any(k in u for k in ('GND', 'VSS', 'AGND', 'DGND', 'PGND', 'RGND')):
        return 'GND'
    if re.match(r'^(\+|-)?\d+(\.\d+)?V', u) or any(u.startswith(p) for p in ('VCC', 'VDD', 'VBUS', 'VBAT', 'VIN', 'VOUT', 'AVDD', 'DVDD', '3V3', '5V', '12V', '24V')):
        return 'PWR'
    return None


def analyze_schematic(netlist_path, bom_path=None):
    nl_text, drc_viols = load_netlist_text(netlist_path)
    nets, all_refs = parse_protel2_netlist(nl_text)

    findings = {'P0': [], 'P1': [], 'P2': []}

    # 0. ERC violations if loaded from erc_netlist.json
    erc_errors = [v for v in drc_viols if str(v.get('type', '')).lower() in ('fatal', 'error')]
    if erc_errors:
        findings['P0'].append(f'Schematic ERC has {len(erc_errors)} fatal/error violation(s)')

    # 1. Single-pin nets
    single_pins = sorted([n for n, ps in nets.items() if len(ps) == 1 and not re.match(r'^(TP|NC)', n, re.I)])
    if single_pins:
        findings['P0'].append(f'{len(single_pins)} single-pin floating net(s): {", ".join(single_pins[:10])}')

    # 2. Power tree & Decoupling check
    power_rails = []
    gnd_rails = []
    for n, ps in sorted(nets.items()):
        kind = is_power_rail(n)
        if not kind:
            continue
        refs = sorted({r for r, _ in ps})
        ics = [r for r in refs if re.match(r'^U\d+', r, re.I)]
        caps = [r for r in refs if re.match(r'^(C|EC)\d+', r, re.I)]
        entry = {'net': n, 'pins': len(ps), 'icCount': len(ics), 'capCount': len(caps), 'ics': ics[:12]}
        if kind == 'GND':
            gnd_rails.append(entry)
        else:
            power_rails.append(entry)
            if len(ics) >= 2 and len(caps) == 0:
                findings['P1'].append(f'Power rail {n} feeds {len(ics)} ICs ({",".join(ics[:5])}) but has 0 decoupling capacitors')

    # 3. I2C Pull-Up check
    i2c_nets = [n for n in nets if re.search(r'(^|_)(I2C\d*_|OLED_)?(SCL|SDA)($|_)', n, re.I)]
    for n in sorted(i2c_nets):
        refs = {r for r, _ in nets[n]}
        has_r = any(re.match(r'^R\d+', r, re.I) for r in refs)
        if not has_r:
            findings['P1'].append(f'I2C line {n} has no resistor (R*) attached — verify pull-up resistor')

    # 4. USB Type-C CC1 / CC2 check
    cc_nets = [n for n in nets if re.search(r'(^|_)CC[12]($|_)', n, re.I)]
    for n in sorted(cc_nets):
        refs = {r for r, _ in nets[n]}
        has_r = any(re.match(r'^R\d+', r, re.I) for r in refs)
        if not has_r:
            findings['P0'].append(f'USB-C line {n} has no pull-down resistor (expect 5.1k to GND for UFP)')

    # 5. MCU NRST / BOOT0 check
    for n, ps in nets.items():
        refs = {r for r, _ in ps}
        if re.search(r'(^|_)(MCU_)?N?RST($|_)', n, re.I):
            has_c = any(re.match(r'^C\d+', r, re.I) for r in refs)
            has_r = any(re.match(r'^R\d+', r, re.I) for r in refs)
            if not has_r and not has_c:
                findings['P1'].append(f'Reset net {n} has neither pull-up R nor filter C (EMI false-reset risk)')
        if re.search(r'(^|_)(MCU_)?BOOT0($|_)', n, re.I):
            if len(ps) < 2:
                findings['P0'].append(f'MCU boot pin net {n} is floating (must be pulled down/up)')

    # 6. MOSFET Gate resistor check
    gate_nets = [n for n in nets if re.search(r'GATE', n, re.I)]
    for n in sorted(gate_nets):
        refs = {r for r, _ in nets[n]}
        has_q = any(re.match(r'^Q\d+', r, re.I) for r in refs)
        has_r = any(re.match(r'^R\d+', r, re.I) for r in refs)
        if has_q and not has_r:
            findings['P1'].append(f'MOSFET gate net {n} has no gate/pull-down resistor (R*) attached')

    # 7. BOM Sync & Cost Audit
    bom_report = None
    if bom_path and os.path.exists(bom_path):
        rows = load_bom_rows(bom_path)
        bom_refs = set()
        missing_lcsc = []
        val_fp_lines = defaultdict(list)
        for idx, row in enumerate(rows, 1):
            des_str = row.get('Designator') or row.get('位号') or ''
            refs = [x.strip() for x in re.split(r'[,\s]+', des_str) if x.strip()]
            for r in refs:
                bom_refs.add(r)
            lcsc = (row.get('Supplier Part') or row.get('LCSC') or row.get('立创编号') or '').strip()
            if refs and not re.match(r'^C\d+$', lcsc):
                missing_lcsc.append({'line': idx, 'designators': refs[:5], 'supplierPart': lcsc or '(empty)'})
            val = (row.get('Value') or row.get('Comment') or '').strip().lower()
            fp = (row.get('Footprint') or '').strip().lower()
            if val and fp and refs and re.match(r'^[RC]\d+', refs[0], re.I):
                val_fp_lines[(val, fp)].append(des_str)

        in_nl_only = sorted(r for r in all_refs - bom_refs if not re.match(r'^(TP|FID|H|M)', r, re.I))
        in_bom_only = sorted(r for r in bom_refs - all_refs if not re.match(r'^(TP|FID|H|M)', r, re.I))
        dup_passives = [{'value': k[0], 'footprint': k[1], 'groups': v} for k, v in val_fp_lines.items() if len(v) > 1]

        if in_nl_only or in_bom_only:
            findings['P0'].append(f'Netlist vs BOM mismatch: inNetlistOnly={len(in_nl_only)}, inBomOnly={len(in_bom_only)}')
        if missing_lcsc:
            findings['P1'].append(f'{len(missing_lcsc)} BOM line(s) missing valid LCSC C-code')
        if dup_passives:
            findings['P2'].append(f'{len(dup_passives)} duplicate passive (Value, Footprint) group(s) can be merged to save SMT feeder fees')

        bom_report = {
            'bomLineItems': len(rows),
            'bomComponentCount': len(bom_refs),
            'inNetlistOnly': in_nl_only,
            'inBomOnly': in_bom_only,
            'missingLcscCount': len(missing_lcsc),
            'missingLcscSamples': missing_lcsc[:10],
            'duplicatePassiveGroups': dup_passives[:10],
        }

    score = max(0, min(100, 100 - len(findings['P0']) * 20 - len(findings['P1']) * 5 - len(findings['P2']) * 2))
    return {
        'readOnly': True,
        'score': score,
        'summary': {
            'totalNets': len(nets),
            'totalComponentsInNetlist': len(all_refs),
            'singlePinNets': len(single_pins),
            'powerRailsCount': len(power_rails),
            'gndRailsCount': len(gnd_rails),
            'i2cNetsChecked': len(i2c_nets),
            'usbCcNetsChecked': len(cc_nets),
            'mosGateNetsChecked': len(gate_nets),
        },
        'powerRails': power_rails,
        'gndRails': gnd_rails,
        'bomAudit': bom_report,
        'findings': findings,
        'designators': sorted(all_refs),
    }


def render_markdown(rep, title='Existing Schematic Read-Only Audit'):
    lines = [
        f'# {title}',
        '',
        f'> **Health Score**: `{rep["score"]} / 100` | **Nets**: `{rep["summary"]["totalNets"]}` | **Components**: `{rep["summary"]["totalComponentsInNetlist"]}` | **Read-Only**: `true`',
        '',
        '## 1. Findings (P0 / P1 / P2)',
    ]
    for sev in ('P0', 'P1', 'P2'):
        items = rep['findings'][sev]
        lines.append(f'### {sev} ({len(items)})')
        if not items:
            lines.append('- None (PASS)')
        else:
            for it in items:
                lines.append(f'- {it}')
    lines += ['', '## 2. Discovered Power & Ground Rails', '| Rail | Pins | ICs | Caps |', '| :--- | :---: | :---: | :---: |']
    for r in rep['powerRails'] + rep['gndRails']:
        lines.append(f'| `{r["net"]}` | {r["pins"]} | {r["icCount"]} | {r["capCount"]} |')
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-Only Schematic Topology & BOM Auditor')
    p.add_argument('netlist', help='Path to Protel2 .net file or erc_netlist.json')
    p.add_argument('--bom', default=None, help='Optional BOM CSV/TSV file for 1:1 sync & cost audit')
    p.add_argument('--json-out', default=None, help='Optional JSON report output path')
    p.add_argument('--md-out', default=None, help='Optional Markdown report output path')
    p.add_argument('--title', default='Existing Schematic Read-Only Audit')
    p.add_argument('--no-fail', action='store_true', help='Always exit 0 even when P0 findings exist')
    a = p.parse_args()

    rep = analyze_schematic(a.netlist, a.bom)
    if a.json_out:
        with open(a.json_out, 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
    if a.md_out:
        with open(a.md_out, 'w', encoding='utf-8') as f:
            f.write(render_markdown(rep, a.title))
    print(json.dumps({k: v for k, v in rep.items() if k != 'designators'}, ensure_ascii=False, indent=2))
    if rep['findings']['P0'] and not a.no_fail:
        sys.exit(2)


if __name__ == '__main__':
    main()
