#!/usr/bin/env python3
"""
SunY JLCEDA Pro — Standardized Multi-Model Benchmark Evidence Recorder

Runs the full deterministic regression suite (`tests/test_tools.py`, Case 1 offline,
Case 2 E-01..E-05 fault-injection suite, Case 3 4-layer industrial reference board)
on the current Git commit and writes a privacy-scrubbed JSON evidence record under
`benchmarks/runs/` for objective cross-vendor LLM comparison.

Usage:
    python3 benchmarks/run_baseline_capture.py \
      --vendor "Google" \
      --model "Gemini (Antigravity)" \
      --host "Google Antigravity" \
      --t4-live-status "PASS (LCEDA-Pro V4.1.128)" \
      --notes "Baseline full-loop run" \
      --out benchmarks/runs/google_gemini_antigravity.json
"""

import argparse
import datetime
import json
import os
import platform
import subprocess
import sys
import tempfile
import time

BENCH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BENCH_DIR)


def git_commit():
    p = subprocess.run(
        ['git', '-C', REPO_ROOT, 'rev-parse', '--short', 'HEAD'],
        capture_output=True, text=True
    )
    return p.stdout.strip() if p.returncode == 0 else 'unknown'


def run_step(label, cmd, temp_dir=None):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    dt = round(time.time() - t0, 3)
    tail = '\n'.join((p.stdout + '\n' + p.stderr).strip().splitlines()[-8:])
    # Scrub local/temp paths from captured logs for clean cross-machine sharing
    home = os.path.expanduser('~')
    tail = tail.replace(REPO_ROOT, '<REPO_ROOT>').replace(home, '<HOME>')
    if temp_dir:
        tail = tail.replace(temp_dir, '<TEMP_DIR>')
    return {
        'label': label,
        'exitCode': p.returncode,
        'passed': p.returncode == 0,
        'durationSec': dt,
        'outputTail': tail,
    }


def main():
    ap = argparse.ArgumentParser(description='Capture standardized benchmark evidence JSON')
    ap.add_argument('--vendor', required=True, help='LLM vendor name (e.g., Google, DeepSeek, Anthropic, OpenAI, Alibaba)')
    ap.add_argument('--model', required=True, help='Exact model name and version')
    ap.add_argument('--host', required=True, help='Host Agent / IDE platform (e.g., Google Antigravity, Claude Code, Cursor)')
    ap.add_argument('--t4-live-status', default='NOT_RUN', help='Live JLCEDA Pro T4 verification status')
    ap.add_argument('--notes', default='', help='Observed strengths, edge cases, or differences')
    ap.add_argument('--out', required=True, help='Output JSON path (e.g., benchmarks/runs/vendor_model.json)')
    args = ap.parse_args()

    steps = []
    with tempfile.TemporaryDirectory() as td:
        steps.append(run_step(
            'Unit & Examples Full Regression (tests/test_tools.py)',
            [sys.executable, 'tests/test_tools.py', '-v']
        ))
        steps.append(run_step(
            'T1+T2: Case 2 Fault-Injection Suite (E-01..E-05)',
            [sys.executable, 'examples/case2_fault_injection_suite/run_fault_suite.py']
        ))
        steps.append(run_step(
            'T3: Case 3 Industrial 4L Reference Board (8 Calcs + BOM Split + 4L Prelayout)',
            [sys.executable, 'examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py', '--out-dir', os.path.join(td, 'case3')],
            temp_dir=td
        ))
        steps.append(run_step(
            'T4-Offline: Case 1 Real V4.1.128 ERC & Protel2 Gate',
            [
                sys.executable, 'scripts/verify_netlist_erc.py',
                'examples/case1_typec_3v3_miniboard/expected/erc_netlist.json',
                '--check-nets', 'USB_VBUS,+3.3V,GND,USB_DP,USB_DN'
            ]
        ))

    record = {
        'schemaVersion': '1.0',
        'recordedAtUtc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'repoCommit': git_commit(),
        'vendor': args.vendor,
        'model': args.model,
        'hostPlatform': args.host,
        'environment': {
            'os': platform.system(),
            'arch': platform.machine(),
            'python': platform.python_version(),
        },
        't4LiveEdaStatus': args.t4_live_status,
        'allAutomatedPassed': all(s['passed'] for s in steps),
        'steps': steps,
        'notes': args.notes,
    }

    out_path = args.out if os.path.isabs(args.out) else os.path.join(REPO_ROOT, args.out)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    print(f'Saved benchmark record to {out_path}')
    print(f"Commit: {record['repoCommit']} | All Automated Passed: {record['allAutomatedPassed']}")
    for s in steps:
        print(f"  [{'PASS' if s['passed'] else 'FAIL'}] {s['label']} ({s['durationSec']}s)")
    sys.exit(0 if record['allAutomatedPassed'] else 1)


if __name__ == '__main__':
    main()
