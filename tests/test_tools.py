#!/usr/bin/env python3
"""
Automated Normal + Fault-Injection Test Suite for SunY JLCEDA Pro Scripts.

Covers ACCEPTANCE.md targets G2 and negative/fault cases E-01 through E-04:
  - hw_calc.py: trace, via, gate (FAIL on 0603 10R/100mW -> PASS on 1206 5.1R/250mW),
                buck, ntc-hys (exact KCL trip/release + ADC R_pu shift), divider, rc, led
  - verify_netlist_erc.py: PASS on 0-error/0-single-pin netlist; FAIL (rc=2) on
                           injected SHOWDANDLING + 1-pin net
  - split_inventory_bom.py: deterministic BOM split by LCSC C-code
  - pcb_prelayout_viewer.py: PASS (rc=0) on clean layout; FAIL (rc=2) with [EDGE],
                             [OVERLAP], [HOLE], [KEEPOUT] on injected bad layout

Run:
    python3 tests/test_tools.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')


def run_py(script_name, args):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script_name)] + args,
        capture_output=True,
        text=True,
    )


class TestHardwareCalc(unittest.TestCase):
    def test_e01_gate_overstress_and_fix(self):
        # Fault E-01: 0603 10R 100mW @ 100kHz 105nC -> FAIL (>70% OVERSTRESSED)
        bad = run_py('hw_calc.py', [
            'gate', '--qg-nc', '105', '--vdd', '12', '--fsw-khz', '100',
            '--r-ext', '10', '--r-rated-w', '0.1'
        ])
        self.assertEqual(bad.returncode, 0)
        self.assertIn('FAIL (>70% OVERSTRESSED!)', bad.stdout)

        # Fix: 1206 5.1R 250mW -> PASS (<=50% derating)
        good = run_py('hw_calc.py', [
            'gate', '--qg-nc', '105', '--vdd', '12', '--fsw-khz', '100',
            '--r-ext', '5.1', '--r-rated-w', '0.25', '--vbus', '24', '--iload', '10', '--qgd-nc', '18'
        ])
        self.assertEqual(good.returncode, 0)
        self.assertIn('PASS (<=50% derating)', good.stdout)
        self.assertIn('32.7%', good.stdout)

    def test_e02_ntc_hysteresis_and_adc_offset(self):
        res = run_py('hw_calc.py', [
            'ntc-hys', '--r-ref-top', '20000', '--r-ref-bot', '4700',
            '--r-ser', '4700', '--r-hys', '196000'
        ])
        self.assertEqual(res.returncode, 0)
        self.assertIn('66.51 C', res.stdout)
        self.assertIn('60.70 C', res.stdout)
        self.assertIn('9.5469 kOhm', res.stdout)

    def test_trace_via_buck_rc_led(self):
        self.assertEqual(run_py('hw_calc.py', ['trace', '--current', '10', '--temp-rise', '10', '--oz', '1']).returncode, 0)
        self.assertEqual(run_py('hw_calc.py', ['via', '--current', '10', '--drill-mm', '0.3']).returncode, 0)
        b = run_py('hw_calc.py', ['buck', '--vin', '24', '--vout', '12', '--iout', '10', '--l-uh', '10', '--fsw-khz', '100'])
        self.assertEqual(b.returncode, 0)
        self.assertIn('6.00 A_pp', b.stdout)
        rc = run_py('hw_calc.py', ['rc', '--r-ohm', '10000', '--c-uf', '1.0'])
        self.assertIn('15.92 Hz', rc.stdout)
        led = run_py('hw_calc.py', ['led', '--vcc', '3.3', '--vf', '2.8', '--r-ohm', '470'])
        self.assertIn('1.06 mA', led.stdout)

    def test_ipc2221_creepage_calculator(self):
        # 20V USB-PD
        r20 = run_py('hw_calc.py', ['creepage', '--voltage', '20'])
        self.assertEqual(r20.returncode, 0)
        self.assertIn('0.100 mm', r20.stdout)
        # 325V peak (230VAC mains) -> triggers IEC 62368-1 safety note
        r325 = run_py('hw_calc.py', ['creepage', '--voltage', '325'])
        self.assertEqual(r325.returncode, 0)
        self.assertIn('2.500 mm', r325.stdout)
        self.assertIn('IEC 62368-1', r325.stdout)
        # >500V linear extrapolation
        r600 = run_py('hw_calc.py', ['creepage', '--voltage', '600'])
        self.assertEqual(r600.returncode, 0)
        self.assertIn('3.000 mm', r600.stdout)


class TestErcAndNetlistGate(unittest.TestCase):
    def test_e03_fault_detection_and_pass(self):
        with tempfile.TemporaryDirectory() as td:
            bad_path = os.path.join(td, 'bad_erc.json')
            good_path = os.path.join(td, 'good_erc.json')

            bad_payload = {
                'ok': True,
                'value': {
                    'drcViolations': [
                        {'type': 'warn', 'rule': 'SHOWDANDLING', 'primitives': [{'name': '$1N99'}]}
                    ],
                    'netlistProtel2': '(\nGND\nU1-1\nC1-2\n)\n(\nFLOATING_NET\nU1-5\n)\n'
                }
            }
            good_payload = {
                'ok': True,
                'value': {
                    'drcViolations': [],
                    'netlistProtel2': '(\nGND\nU1-1\nC1-2\n)\n(\n+3.3V\nU1-2\nC1-1\n)\n'
                }
            }
            with open(bad_path, 'w', encoding='utf-8') as f:
                json.dump(bad_payload, f)
            with open(good_path, 'w', encoding='utf-8') as f:
                json.dump(good_payload, f)

            bad_res = run_py('verify_netlist_erc.py', [bad_path])
            self.assertEqual(bad_res.returncode, 2)
            self.assertIn('SHOWDANDLING', bad_res.stdout)
            self.assertIn('SINGLE-PIN: FLOATING_NET', bad_res.stdout)

            good_res = run_py('verify_netlist_erc.py', [good_path, '--check-nets', '+3.3V,GND'])
            self.assertEqual(good_res.returncode, 0)
            self.assertIn('PASS: 0 fatal/error, 0 electrical warnings, 0 single-pin nets.', good_res.stdout)


class TestSplitInventoryBom(unittest.TestCase):
    def test_inventory_vs_buy_split(self):
        with tempfile.TemporaryDirectory() as td:
            bom_p = os.path.join(td, 'bom.csv')
            inv_p = os.path.join(td, 'inv.txt')
            out_p = os.path.join(td, 'split.md')

            with open(bom_p, 'w', encoding='utf-8') as f:
                f.write(
                    'No.,Quantity,Designator,Footprint,Value,Manufacturer Part,Supplier Part\n'
                    '1,2,"R1,R2",R0603,10k,0603WAF1002T5E,C25804\n'
                    '2,1,U1,SSOP-20,,MAX31865AAP+,C89608\n'
                )
            with open(inv_p, 'w', encoding='utf-8') as f:
                f.write('Stock resistor: C25804 10k 0603\n')

            res = run_py('split_inventory_bom.py', ['--bom', bom_p, '--inventory', inv_p, '--out', out_p, '--title', 'UnitTest'])
            self.assertEqual(res.returncode, 0)
            with open(out_p, encoding='utf-8') as f:
                md = f.read()
            self.assertIn('`C25804`', md)
            self.assertIn('`C89608`', md)
            self.assertIn('1 种 / 2 颗', md)
            self.assertIn('1 种 / 1 颗', md)


class TestPcbPrelayoutViewer(unittest.TestCase):
    def test_e04_collision_injection_and_clean_pass(self):
        with tempfile.TemporaryDirectory() as td:
            bad_json = os.path.join(td, 'bad_layout.json')
            good_json = os.path.join(td, 'good_layout.json')
            bad_html = os.path.join(td, 'bad.html')
            good_html = os.path.join(td, 'good.html')

            bad_spec = {
                'title': 'Fault Injection Layout',
                'width_mm': 50, 'height_mm': 35, 'edge_clearance_mm': 1.0,
                'mounting_holes': [{'name': 'H1', 'x': 3.5, 'y': 3.5, 'drill': 3.2, 'keepout': 6.5}],
                'keepouts': [{'name': 'ISO_SLOT', 'x': 20, 'y': 10, 'w': 4, 'h': 15}],
                'components': [
                    {'ref': 'C_EDGE',  'x': 0.5,  'y': 17.0, 'w': 2.0, 'h': 2.0},  # [EDGE]
                    {'ref': 'C_HOLE',  'x': 4.0,  'y': 4.0,  'w': 2.0, 'h': 2.0},  # [HOLE]
                    {'ref': 'U_KEEP',  'x': 22.0, 'y': 15.0, 'w': 4.0, 'h': 4.0},  # [KEEPOUT]
                    {'ref': 'R_OV1',   'x': 35.0, 'y': 15.0, 'w': 4.0, 'h': 4.0},  # [OVERLAP]
                    {'ref': 'R_OV2',   'x': 36.0, 'y': 15.0, 'w': 4.0, 'h': 4.0},  # [OVERLAP]
                ]
            }
            good_spec = {
                'title': 'Clean Layout',
                'width_mm': 50, 'height_mm': 35, 'edge_clearance_mm': 1.0,
                'mounting_holes': [{'name': 'H1', 'x': 3.5, 'y': 3.5, 'drill': 3.2, 'keepout': 6.5}],
                'keepouts': [{'name': 'ISO_SLOT', 'x': 20, 'y': 10, 'w': 4, 'h': 15}],
                'components': [
                    {'ref': 'U1', 'x': 12.0, 'y': 18.0, 'w': 5.0, 'h': 5.0},
                    {'ref': 'U2', 'x': 35.0, 'y': 18.0, 'w': 5.0, 'h': 5.0},
                ]
            }
            with open(bad_json, 'w', encoding='utf-8') as f:
                json.dump(bad_spec, f)
            with open(good_json, 'w', encoding='utf-8') as f:
                json.dump(good_spec, f)

            bad_res = run_py('pcb_prelayout_viewer.py', ['--spec', bad_json, '--out', bad_html])
            self.assertEqual(bad_res.returncode, 2)
            for tag in ('[EDGE]', '[HOLE]', '[KEEPOUT]', '[OVERLAP]'):
                self.assertIn(tag, bad_res.stdout)
            self.assertTrue(os.path.exists(bad_html))

            good_res = run_py('pcb_prelayout_viewer.py', ['--spec', good_json, '--out', good_html])
            self.assertEqual(good_res.returncode, 0)
            self.assertIn('0 issues', good_res.stdout)
            with open(good_html, encoding='utf-8') as f:
                self.assertIn('PASS: 0 Collisions', f.read())

            # Verify lceda_runner.py apply-pcb enforces 0-collision gate before invoking LCEDA-Pro
            out_dir = os.path.join(td, 'blocked_out')
            runner_gate = run_py('lceda_runner.py', [
                'apply-pcb', '--project-id', 'dummy-id', '--spec', bad_json, '--out-dir', out_dir
            ])
            self.assertEqual(runner_gate.returncode, 2)
            self.assertIn('BLOCKED: Pre-layout collision check failed!', runner_gate.stderr)


class TestExamplesEndToEnd(unittest.TestCase):
    def test_case1_offline_verification(self):
        c1 = os.path.join(ROOT, 'examples', 'case1_typec_3v3_miniboard')
        erc = run_py('verify_netlist_erc.py', [
            os.path.join(c1, 'expected', 'erc_netlist.json'),
            '--check-nets', 'USB_VBUS,+3.3V,GND,USB_DP,USB_DN'
        ])
        self.assertEqual(erc.returncode, 0, erc.stdout + erc.stderr)
        self.assertIn('PASS: 0 fatal/error, 0 electrical warnings, 0 single-pin nets.', erc.stdout)

        with tempfile.TemporaryDirectory() as td:
            html_out = os.path.join(td, 'case1_preview.html')
            pcb = run_py('pcb_prelayout_viewer.py', [
                '--spec', os.path.join(c1, 'pcb_layout.json'),
                '--out', html_out
            ])
            self.assertEqual(pcb.returncode, 0, pcb.stdout + pcb.stderr)
            self.assertIn('12 components, 0 issues', pcb.stdout)

    def test_case2_fault_injection_suite(self):
        script = os.path.join(ROOT, 'examples', 'case2_fault_injection_suite', 'run_fault_suite.py')
        res = subprocess.run([sys.executable, script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn('ALL 5/5 FAULT-INJECTION SCENARIOS VERIFIED', res.stdout)

    def test_case3_industrial_reference_board(self):
        script = os.path.join(ROOT, 'examples', 'case3_industrial_24v_thermal_ctrl', 'run_case3_verify.py')
        with tempfile.TemporaryDirectory() as td:
            res = subprocess.run([sys.executable, script, '--out-dir', td], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn('OVERALL CASE 3 RESULT: ALL 3 STAGES PASSED', res.stdout)
            self.assertTrue(os.path.exists(os.path.join(td, 'bom_split_report.md')))
            self.assertTrue(os.path.exists(os.path.join(td, 'pcb_4layer_prelayout.html')))


class TestPcbAutomationHelpers(unittest.TestCase):
    def test_utf16le_tsv_and_gerber_zip_inspector(self):
        sys.path.insert(0, SCRIPTS)
        import zipfile
        import lceda_runner as lr

        tsv_text = 'Designator\tFootprint\tLayer\nU1\tLQFP-64\tTopLayer\nR1\tR0603\tTopLayer\n'
        raw_utf16 = tsv_text.encode('utf-16')
        rows = lr.decode_lceda_utf16_tsv(raw_utf16)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], ['Designator', 'Footprint', 'Layer'])
        self.assertEqual(rows[1][0], 'U1')

        with tempfile.TemporaryDirectory() as td:
            zp = os.path.join(td, 'sample_gerber.zip')
            with zipfile.ZipFile(zp, 'w') as zf:
                for name in (
                    'Gerber_TopLayer.GTL', 'Gerber_InnerLayer1.G1',
                    'Gerber_InnerLayer2.G2', 'Gerber_BottomLayer.GBL',
                    'Gerber_BoardOutlineLayer.GKO', 'Drill_PTH_Through.DRL'
                ):
                    zf.writestr(name, 'G04 test*')
            info = lr.inspect_gerber_zip(zp)
            self.assertEqual(info['fileCount'], 6)
            for k, v in info['checks'].items():
                self.assertTrue(v, f'Expected {k} to be True')

    def test_new_pcb_subcommands_cli_and_js_assets(self):
        for sub in ('setup-pcb', 'polish-silkscreen', 'export-mfg'):
            res = run_py('lceda_runner.py', [sub, '--help'])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn('--reuse-gui', res.stdout)

        for js_name in ('pcb_setup_4layer_rules.js', 'pcb_polish_silkscreen.js', 'pcb_export_mfg.js'):
            js_path = os.path.join(SCRIPTS, js_name)
            self.assertTrue(os.path.exists(js_path), f'Missing {js_name}')
            with open(js_path, encoding='utf-8') as f:
                src = f.read()
            self.assertIn('eda.', src)
            self.assertNotIn('/Users/', src)

    def test_universal_4layer_presets_valid_json(self):
        presets_dir = os.path.join(SCRIPTS, 'presets')
        for fname in ('4l_sig_gnd_pwr_sig.json', '4l_low_emi_dual_gnd.json'):
            p = os.path.join(presets_dir, fname)
            self.assertTrue(os.path.exists(p), f'Missing preset {fname}')
            with open(p, encoding='utf-8') as f:
                data = json.load(f)
            self.assertEqual(data.get('copperLayers'), 4)
            self.assertGreaterEqual(len(data.get('pours', [])), 2)
            self.assertIn('viaMm', data)


class TestExistingBoardAuditors(unittest.TestCase):
    def test_sch_audit_topology_faults_and_clean(self):
        with tempfile.TemporaryDirectory() as td:
            bad_nl = os.path.join(td, 'bad.net')
            bad_bom = os.path.join(td, 'bad_bom.csv')
            bad_md = os.path.join(td, 'bad.md')
            with open(bad_nl, 'w', encoding='utf-8') as f:
                f.write(
                    '(\n+3.3V\nU1-1 STM32-VDD\nU2-1 SOIC-8-VCC\n)\n'
                    '(\nGND\nU1-2 STM32-VSS\nU2-2 SOIC-8-GND\nJ1-1 USB-C-GND\n)\n'
                    '(\nI2C1_SCL\nU1-3 STM32-PB6\nU2-3 SOIC-8-SCL\n)\n'
                    '(\nUSB_CC1\nJ1-2 USB-C-CC1\nU1-4 STM32-PA0\n)\n'
                    '(\nFLOATING_SIG\nU1-5 STM32-PA1\n)\n'
                )
            with open(bad_bom, 'w', encoding='utf-8') as f:
                f.write(
                    'No.,Quantity,Designator,Footprint,Value,Supplier Part\n'
                    '1,1,U1,LQFP-64,STM32,C10001\n'
                    '2,1,U2,SOIC-8,IC,\n'
                    '3,1,J1,USB-C,USB,C10003\n'
                    '4,1,R1,R0603,10k,C25804\n'
                    '5,1,R2,R0603,10k,C25804\n'
                )
            r_bad = run_py('sch_audit_topology.py', [bad_nl, '--bom', bad_bom, '--md-out', bad_md])
            self.assertEqual(r_bad.returncode, 2)
            out = json.loads(r_bad.stdout)
            self.assertTrue(any('USB-C line USB_CC1' in x for x in out['findings']['P0']))
            self.assertTrue(any('single-pin' in x for x in out['findings']['P0']))
            self.assertTrue(any('0 decoupling capacitors' in x for x in out['findings']['P1']))
            self.assertTrue(any('I2C line I2C1_SCL' in x for x in out['findings']['P1']))
            self.assertTrue(any('duplicate passive' in x for x in out['findings']['P2']))
            self.assertTrue(os.path.exists(bad_md))

            good_nl = os.path.join(td, 'good.net')
            with open(good_nl, 'w', encoding='utf-8') as f:
                f.write(
                    '(\n+3.3V\nU1-1 STM32-VDD\nU2-1 IC-VCC\nC1-1 100nF\nR1-1 4.7k\n)\n'
                    '(\nGND\nU1-2 STM32-VSS\nU2-2 IC-GND\nC1-2 100nF\nR2-2 5.1k\nJ1-1 USB-C\n)\n'
                    '(\nI2C1_SCL\nU1-3 STM32-SCL\nU2-3 IC-SCL\nR1-2 4.7k\n)\n'
                    '(\nUSB_CC1\nJ1-2 USB-C\nR2-1 5.1k\n)\n'
                )
            r_good = run_py('sch_audit_topology.py', [good_nl])
            self.assertEqual(r_good.returncode, 0, r_good.stdout + r_good.stderr)
            self.assertEqual(json.loads(r_good.stdout)['score'], 100)

    def test_audit_mfg_package_faults_and_clean(self):
        import zipfile
        with tempfile.TemporaryDirectory() as td:
            bad_zip = os.path.join(td, 'bad.zip')
            with zipfile.ZipFile(bad_zip, 'w') as zf:
                zf.writestr('Gerber_TopLayer.GTL', 'G04 top*')
                zf.writestr('Gerber_BottomLayer.GBL', '')
            bad_bom = os.path.join(td, 'bom.csv')
            bad_cpl = os.path.join(td, 'cpl.csv')
            with open(bad_bom, 'w', encoding='utf-8') as f:
                f.write('No.,Quantity,Designator,Supplier Part\n1,2,"R1,R2",C25804\n2,1,R3,\n')
            with open(bad_cpl, 'w', encoding='utf-8') as f:
                f.write('Designator,Mid X,Mid Y,Layer\nR1,10.0mm,10.0mm,TopLayer\nR2,10.05mm,10.0mm,TopLayer\nR4,20.0mm,20.0mm,BottomLayer\n')
            r_bad = run_py('audit_mfg_package.py', ['--gerber', bad_zip, '--bom', bad_bom, '--cpl', bad_cpl])
            self.assertEqual(r_bad.returncode, 2)
            out = json.loads(r_bad.stdout)
            self.assertTrue(any('Board Outline' in x for x in out['findings']['P0']))
            self.assertTrue(any('coordinate collision' in x for x in out['findings']['P0']))
            self.assertTrue(any('Bottom-side part' in x for x in out['findings']['P2']))

            good_zip = os.path.join(td, 'good.zip')
            with zipfile.ZipFile(good_zip, 'w') as zf:
                for fn in (
                    'Gerber_TopLayer.GTL', 'Gerber_BottomLayer.GBL',
                    'Gerber_InnerLayer1.G1', 'Gerber_InnerLayer2.G2',
                    'Gerber_TopSolderMaskLayer.GTS', 'Gerber_BottomSolderMaskLayer.GBS',
                    'Gerber_TopSilkscreenLayer.GTO', 'Gerber_BoardOutlineLayer.GKO',
                    'Drill_PTH_Through.DRL'
                ):
                    zf.writestr(fn, 'G04 ok*')
            good_bom = os.path.join(td, 'gbom.csv')
            good_cpl = os.path.join(td, 'gcpl.csv')
            with open(good_bom, 'w', encoding='utf-8') as f:
                f.write('No.,Quantity,Designator,Supplier Part\n1,2,"R1,R2",C25804\n')
            with open(good_cpl, 'w', encoding='utf-8') as f:
                f.write('Designator,Mid X,Mid Y,Layer\nR1,10.0mm,10.0mm,TopLayer\nR2,20.0mm,10.0mm,TopLayer\n')
            r_good = run_py('audit_mfg_package.py', ['--gerber', good_zip, '--bom', good_bom, '--cpl', good_cpl])
            self.assertEqual(r_good.returncode, 0, r_good.stdout + r_good.stderr)
            self.assertEqual(json.loads(r_good.stdout)['score'], 100)

    def test_audit_subcommands_cli_and_readonly_guard(self):
        for sub in ('audit-pcb', 'audit-sch', 'audit-mfg'):
            res = run_py('lceda_runner.py', [sub, '--help'])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn('--style', res.stdout)
        with open(os.path.join(SCRIPTS, 'pcb_audit_board.js'), encoding='utf-8') as f:
            src = f.read()
        for forbidden in ('.create(', '.modify(', '.delete(', '.save(', 'rebuildAllCopperRegions'):
            self.assertNotIn(forbidden, src, f'Read-only pcb_audit_board.js must not call {forbidden}')

    def test_friendly_and_concise_audit_reports(self):
        sys.path.insert(0, SCRIPTS)
        import audit_report_friendly as arf

        pcb_fault_rep = {
            'score': 73,
            'board': {'widthMm': 102, 'heightMm': 99, 'economy100x100': False},
            'components': {'total': 50, 'top': 48, 'bottom': 2},
            'routing': {'tracksTotal': 600, 'tracksByLayer': {'1': 350, '2': 200, '15': 50}, 'minTrackMil': 6, 'viasTotal': 90, 'microViasCount': 3, 'smallAnnularVias': 0, 'tracksNearEdgeCount': 0, 'viasNearEdgeCount': 0},
            'pours': {'count': 4, 'deadCopperRiskPours': 1},
            'regionsCount': 1,
            'mlccNearEdgeCount': 2,
            'silkscreen': {'topCount': 60, 'fontFamilies': {'Arial': 60}, 'overlapsCount': 1, 'viaHitsCount': 0, 'thinSilkCount': 0, 'medianEdgeDistMm': 0.85, 'over2_5mmCount': 1, 'over4_0mmCount': 0},
            'drc': {'errorCategories': 1, 'ratlinesTotal': 0},
            'findings': {
                'P0': ['Native DRC reported 1 error category(s): Clearance'],
                'P1': ['1 copper pour(s) have preserveSilos=true (dead copper island risk)', '2 MLCC capacitor(s) within 3.0mm of board edge (V-Cut flex-crack risk if panelized)'],
                'P2': ['Board size 102x99mm exceeds JLCPCB <=100x100mm economy tier'],
            },
        }
        md_friendly = arf.render_pcb_report(pcb_fault_rep, title='测试白话PCB报告', style='friendly')
        self.assertIn('🔴 必须先改', md_friendly)
        self.assertIn('通俗解释', md_friendly)
        self.assertIn('不改会怎样', md_friendly)
        self.assertIn('建议怎么改', md_friendly)
        self.assertIn('打样省钱', md_friendly)
        self.assertIn('Arial(60处)', md_friendly)

        md_concise = arf.render_pcb_report(pcb_fault_rep, title='Concise Test', style='concise')
        self.assertIn('## 1. Findings (P0 / P1 / P2)', md_concise)

        mfg_clean = {
            'score': 100,
            'gerber': {'fileCount': 17, 'detectedCopperLayers': 4, 'hasPasteTop': True, 'hasPasteBottom': False, 'emptyFiles': []},
            'bom': {'lineItems': 40, 'totalRefs': 120, 'missingLcscCount': 0},
            'cpl': {'totalRefs': 120, 'topCount': 120, 'bottomCount': 0, 'coordCollisions': []},
            'sync': {'inBomOnly': [], 'inCplOnly': []},
            'findings': {'P0': [], 'P1': [], 'P2': []},
        }
        md_mfg = arf.render_mfg_report(mfg_clean, style='friendly')
        self.assertIn('完美过关', md_mfg)
        self.assertIn('嘉立创下单核对小抄', md_mfg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
