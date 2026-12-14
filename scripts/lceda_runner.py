#!/usr/bin/env python3
"""
SunY JLCEDA Pro — Unified Cross-Platform CLI Orchestrator.

Automatically detects the installed JLCEDA Pro / EasyEDA Pro executable, manages
headless sessions cleanly (always destroying self-created sessions in finally),
and executes end-to-end schematic & PCB workflows:

Subcommands:
  detect             Locate installed LCEDA-Pro / easyeda-pro binary & run doctor
  create-project     Create a new project (cloud or local .eprj3) with linked Board/Sch/PCB
  draw-sch           Draw schematic page(s) from declarative JSON using sch_hybrid_engine.js
                     (supports --verify-persistence round-trip check across fresh session!)
  export-verify      Export ERC, Protel2 Netlist, BOM (CSV/XLSX), and per-page PNGs,
                     then enforce verify_netlist_erc.py gate (0 errors / 0 1-pin nets)
  apply-pcb          Validate layout.json with pcb_prelayout_viewer.py (0-collision gate),
                     then apply outline, holes, fiducials, keepouts & placements to PCB
"""

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def detect_cli(explicit_cli=None):
    if explicit_cli and os.path.exists(explicit_cli):
        return explicit_cli
    for name in ('lceda-pro', 'easyeda-pro', 'LCEDA-Pro'):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        '/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro',
        '/Applications/EasyEDA Pro.app/Contents/MacOS/easyeda-pro',
        'C:/Program Files/lceda-pro/lceda-pro.exe',
        'C:/Program Files/easyeda-pro/easyeda-pro.exe',
        '/opt/lceda-pro/lceda-pro',
        '/opt/easyeda-pro/easyeda-pro',
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    raise RuntimeError('JLCEDA Pro / EasyEDA Pro CLI binary not found. Pass --cli <path>.')


def run_cli(cli, args, timeout=120):
    proc = subprocess.run([cli] + args, capture_output=True, text=True, timeout=timeout)
    out = proc.stdout.strip()
    try:
        data = json.loads(out)
    except Exception:
        raise RuntimeError(f'CLI non-JSON output (rc={proc.returncode}): {out[:400]} | err={proc.stderr[:400]}')
    if not data.get('ok'):
        raise RuntimeError(f'CLI error: {data.get("error")}')
    return data['value']


def open_headless(cli, project_path=None):
    cmd = ['open', '--headless', 'true']
    if project_path:
        cmd += ['--path', project_path]
    val = run_cli(cli, cmd, timeout=30)
    return val['sessionId']


def close_headless(cli, session_id):
    if not session_id:
        return
    try:
        run_cli(cli, ['session', 'close', '--session', session_id, '--destroy'], timeout=15)
    except Exception as e:
        print(f'[WARN] failed to close session {session_id}: {e}', file=sys.stderr)


def open_cloud_project(cli, session_id, project_id):
    code = (
        f"const pid = {json.dumps(project_id)};"
        "await eda.dmt_Project.openProject(pid);"
        "await new Promise(r => setTimeout(r, 2500));"
        "await eda.dmt_Project.waitForReady(pid, 60000).catch(() => false);"
        "for (let i = 0; i < 15; i++) {"
        "  const cur = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);"
        "  const schs = await eda.dmt_Schematic.getAllSchematicsInfo().catch(() => []);"
        "  if (cur && cur.uuid === pid && schs && schs.length > 0) return { opened: true, schCount: schs.length };"
        "  await new Promise(r => setTimeout(r, 800));"
        "}"
        "return { opened: true, schCount: 0 };"
    )
    run_cli(cli, ['invoke', '--session', session_id, '--code', code, '--timeout', '60000'], timeout=70)


def cmd_detect(a):
    cli = detect_cli(a.cli)
    doc = run_cli(cli, ['doctor'], timeout=15)
    mode = run_cli(cli, ['mode', 'query'], timeout=15)
    print(json.dumps({'executable': cli, 'doctor': doc, 'mode': mode}, ensure_ascii=False, indent=2))


def cmd_create_project(a):
    cli = detect_cli(a.cli)
    sid = open_headless(cli)
    try:
        code = (
            f"const pUuid = await eda.dmt_Project.createProject({json.dumps(a.name)}, {json.dumps(a.slug)}, {json.dumps(a.team_uuid)}, undefined, {json.dumps(a.desc)}, undefined, 'eprj3');"
            "if (!pUuid) throw new Error('CREATE_PROJECT_FAILED');"
            "await new Promise(r => setTimeout(r, 2500));"
            "await eda.dmt_Project.openProject(pUuid);"
            "await new Promise(r => setTimeout(r, 2500));"
            "await eda.dmt_Project.waitForReady(pUuid, 60000).catch(() => false);"
            "let schs = await eda.dmt_Schematic.getAllSchematicsInfo();"
            "if (!schs || !schs.length) { await eda.dmt_Board.createBoard(); await new Promise(r => setTimeout(r, 1500)); await eda.dmt_Project.waitForReady(pUuid, 60000).catch(() => false); schs = await eda.dmt_Schematic.getAllSchematicsInfo(); }"
            f"const pageName = {json.dumps(a.page_name)};"
            "if (pageName && schs && schs.length && schs[0].page && schs[0].page.length) {"
            "  await eda.dmt_Schematic.modifySchematicPageName(schs[0].page[0].uuid, pageName);"
            "  await new Promise(r => setTimeout(r, 800));"
            "  schs = await eda.dmt_Schematic.getAllSchematicsInfo();"
            "}"
            "const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();"
            "return { projectId: pUuid, schematic: schs[0]?.name, pages: (schs[0]?.page || []).map(p => p.name), pcbs: (pcbs || []).map(p => p.name) };"
        )
        res = run_cli(cli, ['invoke', '--session', sid, '--code', code, '--timeout', '90000'], timeout=100)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    finally:
        close_headless(cli, sid)


def cmd_draw_sch(a):
    cli = detect_cli(a.cli)
    spec = json.load(open(a.spec, encoding='utf-8'))
    pages = spec['pages'] if isinstance(spec, dict) and 'pages' in spec else [spec]
    project_id = a.project_id or spec.get('projectId')
    project_path = a.project_path or spec.get('projectPath')

    created_session = None
    sid = a.session
    try:
        if not sid:
            sid = open_headless(cli, project_path)
            created_session = sid
            if project_id and not project_path:
                open_cloud_project(cli, sid, project_id)

        engine_js = os.path.join(SCRIPT_DIR, 'sch_hybrid_engine.js')
        results = []
        for page_spec in pages:
            merged = dict(page_spec)
            if project_id and 'projectId' not in merged:
                merged['projectId'] = project_id
            res = run_cli(cli, [
                'invoke', '--session', sid,
                '--code-file', engine_js,
                '--args', json.dumps(merged, ensure_ascii=False),
                '--timeout', '120000'
            ], timeout=130)
            results.append(res)
            print(f"[DRAW] page={res['pageName']} comps={res['componentsCount']} wires={res['wireCalls']} wireErrors={len(res['wireErrors'])}")
            if not res.get('ok'):
                raise RuntimeError(f"Wire errors on {res['pageName']}: {res['wireErrors']}")
    finally:
        if created_session:
            close_headless(cli, created_session)

    # Optional cloud/disk persistence round-trip verification in a brand-new session!
    if a.verify_persistence:
        sid2 = open_headless(cli, project_path)
        try:
            if project_id and not project_path:
                open_cloud_project(cli, sid2, project_id)
            verify_code = (
                "const sch=(await eda.dmt_Schematic.getAllSchematicsInfo())[0];"
                "const out=[];"
                "for(const p of sch.page){"
                "  const t=await eda.dmt_EditorControl.openDocument(p.uuid);"
                "  if(t) await eda.dmt_EditorControl.waitForDocumentReady(t,30000);"
                "  const w=(await eda.sch_PrimitiveWire.getAll()).length;"
                "  const r=(await eda.sch_PrimitiveRectangle.getAll()).length;"
                "  const tx=(await eda.sch_PrimitiveText.getAll()).length;"
                "  const c=(await eda.sch_PrimitiveComponent.getAll()).length;"
                "  out.push({page:p.name, components:c, wires:w, rects:r, texts:tx});"
                "}"
                "return out;"
            )
            persisted = run_cli(cli, ['invoke', '--session', sid2, '--code', verify_code, '--timeout', '60000'], timeout=70)
            print('[PERSISTENCE VERIFIED IN FRESH SESSION]')
            for item in persisted:
                print(' ', item)
                if item['components'] > 0 and item['wires'] == 0:
                    raise RuntimeError(f"PERSISTENCE_FAIL: page {item['page']} lost wires after reopening!")
        finally:
            close_headless(cli, sid2)


def cmd_export_verify(a):
    cli = detect_cli(a.cli)
    os.makedirs(a.out_dir, exist_ok=True)
    created_session = None
    sid = a.session
    try:
        if not sid:
            sid = open_headless(cli, a.project_path)
            created_session = sid
            if a.project_id and not a.project_path:
                open_cloud_project(cli, sid, a.project_id)

        erc_js = os.path.join(SCRIPT_DIR, 'sch_export_erc_bom.js')
        png_js = os.path.join(SCRIPT_DIR, 'sch_export_png.js')
        val = run_cli(cli, [
            'invoke', '--session', sid,
            '--code-file', erc_js,
            '--args', json.dumps({'prefix': a.prefix}, ensure_ascii=False),
            '--timeout', '120000'
        ], timeout=130)

        erc_json_path = os.path.join(a.out_dir, f'{a.prefix}_erc_netlist.json')
        json.dump({'ok': True, 'value': val}, open(erc_json_path, 'w', encoding='utf-8'), ensure_ascii=False)

        nl_path = os.path.join(a.out_dir, f'{a.prefix}_Netlist_Protel2.net')
        open(nl_path, 'w', encoding='utf-8').write(val['netlistProtel2'])
        print(f'Saved {nl_path}')

        if val.get('bomCsv') and val['bomCsv'].get('b64'):
            p = os.path.join(a.out_dir, f'{a.prefix}_BOM.csv')
            open(p, 'wb').write(base64.b64decode(val['bomCsv']['b64']))
            print(f'Saved {p}')
        if val.get('bomXlsx') and val['bomXlsx'].get('b64'):
            p = os.path.join(a.out_dir, f'{a.prefix}_BOM.xlsx')
            open(p, 'wb').write(base64.b64decode(val['bomXlsx']['b64']))
            print(f'Saved {p}')

        if not a.skip_png:
            for idx, page in enumerate(val.get('pages', [])):
                pv = run_cli(cli, [
                    'invoke', '--session', sid,
                    '--code-file', png_js,
                    '--args', json.dumps({'pageIndex': idx}),
                    '--timeout', '60000'
                ], timeout=70)
                if pv.get('b64'):
                    out_png = os.path.join(a.out_dir, f"{pv['pageName']}.png")
                    open(out_png, 'wb').write(base64.b64decode(pv['b64']))
                    print(f"Saved {out_png} ({pv['size']:,} bytes)")
    finally:
        if created_session:
            close_headless(cli, created_session)

    verify_cmd = [sys.executable, os.path.join(SCRIPT_DIR, 'verify_netlist_erc.py'), erc_json_path]
    if a.check_nets:
        verify_cmd += ['--check-nets', a.check_nets]
    rc = subprocess.run(verify_cmd).returncode
    if rc != 0:
        sys.exit(rc)


def cmd_apply_pcb(a):
    # Gate 1: Run HTML pre-layout & collision checker FIRST!
    os.makedirs(a.out_dir, exist_ok=True)
    html_out = os.path.join(a.out_dir, 'pcb_prelayout_preview.html')
    viewer_cmd = [sys.executable, os.path.join(SCRIPT_DIR, 'pcb_prelayout_viewer.py'), '--spec', a.spec, '--out', html_out]
    rc = subprocess.run(viewer_cmd).returncode
    if rc != 0 and not a.force_ignore_collisions:
        print('BLOCKED: Pre-layout collision check failed! Fix layout.json before writing to JLCEDA PCB.', file=sys.stderr)
        sys.exit(rc)

    cli = detect_cli(a.cli)
    spec = json.load(open(a.spec, encoding='utf-8'))
    if a.import_changes:
        spec['importChanges'] = True
    if a.clear_outline:
        spec['clearOutline'] = True
    if a.clear_regions:
        spec['clearRegions'] = True

    created_session = None
    sid = a.session
    try:
        if not sid:
            sid = open_headless(cli, a.project_path)
            created_session = sid
            if a.project_id and not a.project_path:
                open_cloud_project(cli, sid, a.project_id)

        pcb_js = os.path.join(SCRIPT_DIR, 'pcb_apply_prelayout.js')
        res = run_cli(cli, [
            'invoke', '--session', sid,
            '--code-file', pcb_js,
            '--args', json.dumps(spec, ensure_ascii=False),
            '--timeout', '120000'
        ], timeout=130)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    finally:
        if created_session:
            close_headless(cli, created_session)


def main():
    p = argparse.ArgumentParser(description='SunY JLCEDA Pro Unified CLI Runner')
    p.add_argument('--cli', default=None, help='Explicit path to LCEDA-Pro / easyeda-pro binary')
    sub = p.add_subparsers(dest='cmd', required=True)

    pd = sub.add_parser('detect', help='Detect JLCEDA Pro binary, bridge status and run mode')
    pd.set_defaults(func=cmd_detect)

    pc = sub.add_parser('create-project', help='Create new project with Board, Schematic and PCB')
    pc.add_argument('--name', required=True, help='Friendly project name')
    pc.add_argument('--slug', default=None, help='Optional ASCII slug (a-zA-Z0-9-)')
    pc.add_argument('--team-uuid', default=None)
    pc.add_argument('--desc', default='Created by SunY JLCEDA Pro')
    pc.add_argument('--page-name', default='01_Main')
    pc.set_defaults(func=cmd_create_project)

    ps = sub.add_parser('draw-sch', help='Draw schematic via hybrid Source+Canvas engine')
    ps.add_argument('--spec', required=True, help='Declarative JSON schematic spec')
    ps.add_argument('--project-id', default=None)
    ps.add_argument('--project-path', default=None)
    ps.add_argument('--session', default=None)
    ps.add_argument('--verify-persistence', action='store_true', help='Reopen fresh session to prove cloud/disk persistence')
    ps.set_defaults(func=cmd_draw_sch)

    pe = sub.add_parser('export-verify', help='Export ERC/Netlist/BOM/PNGs and run verification gate')
    pe.add_argument('--out-dir', required=True)
    pe.add_argument('--prefix', default='Project')
    pe.add_argument('--project-id', default=None)
    pe.add_argument('--project-path', default=None)
    pe.add_argument('--session', default=None)
    pe.add_argument('--check-nets', default='')
    pe.add_argument('--skip-png', action='store_true')
    pe.set_defaults(func=cmd_export_verify)

    pp = sub.add_parser('apply-pcb', help='Validate layout.json collisions and write to JLCEDA Pro PCB')
    pp.add_argument('--spec', required=True, help='Board pre-layout JSON spec')
    pp.add_argument('--out-dir', required=True, help='Directory to save HTML pre-layout preview')
    pp.add_argument('--project-id', default=None)
    pp.add_argument('--project-path', default=None)
    pp.add_argument('--session', default=None)
    pp.add_argument('--import-changes', action='store_true')
    pp.add_argument('--clear-outline', action='store_true')
    pp.add_argument('--clear-regions', action='store_true')
    pp.add_argument('--force-ignore-collisions', action='store_true')
    pp.set_defaults(func=cmd_apply_pcb)

    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
