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
  setup-pcb          Apply declarative 4L rules, net classes, diff pairs, moats & pours
  polish-silkscreen  Reposition all Designators + pin labels cleanly avoiding pads & vias
  export-mfg         Enforce 0-DRC / 0-ratline sign-off gate and export Gerber, BOM & CPL
  audit-pcb          Read-only deep PCB diagnostics (DFM/EMI/edge/dead-copper/silkscreen/sync)
  audit-sch          Read-only existing schematic topology, circuit rules & BOM audit
  audit-mfg          Offline Gerber ZIP + BOM + CPL manufacturing package audit
"""

import argparse
import base64
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile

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


def detect_active_user_session(cli):
    """Find an alive GUI user session (origin=='user') to reuse in HALF_OFFLINE/ONLINE mode."""
    try:
        sessions = run_cli(cli, ['session', 'list'], timeout=15)
        items = sessions if isinstance(sessions, list) else sessions.get('sessions', [])
        for s in items:
            if s.get('status') == 'alive' and s.get('origin') == 'user' and s.get('sessionId'):
                return s['sessionId']
    except Exception:
        pass
    return None


def resolve_session(cli, args):
    """Return (session_id, owned_by_script). Never destroys a user GUI session!"""
    sid = getattr(args, 'session', None)
    if sid:
        return sid, False
    if getattr(args, 'reuse_gui', False):
        gui_sid = detect_active_user_session(cli)
        if gui_sid:
            return gui_sid, False
    sid = open_headless(cli, getattr(args, 'project_path', None))
    pid = getattr(args, 'project_id', None)
    ppath = getattr(args, 'project_path', None)
    if pid and not ppath:
        open_cloud_project(cli, sid, pid)
    return sid, True


def decode_lceda_utf16_tsv(raw_bytes):
    """Decode JLCEDA Pro's UTF-16LE BOM TSV ('csv' export) into clean row lists."""
    try:
        text = raw_bytes.decode('utf-16')
    except Exception:
        text = raw_bytes.decode('utf-8', errors='replace')
    return [r for r in csv.reader(io.StringIO(text), delimiter='\t') if any(c.strip() for c in r)]


def inspect_gerber_zip(zip_path):
    """Inspect exported Gerber ZIP archive and verify core copper/mask/outline/drill layers."""
    entries = []
    with zipfile.ZipFile(zip_path, 'r') as zf:
        for zi in zf.infolist():
            entries.append({'name': zi.filename, 'bytes': zi.file_size})
    names_upper = [e['name'].upper() for e in entries]
    checks = {
        'has_top_copper': any(n.endswith('.GTL') for n in names_upper),
        'has_bottom_copper': any(n.endswith('.GBL') for n in names_upper),
        'has_outline': any(n.endswith('.GKO') for n in names_upper),
        'has_drill': any(n.endswith('.DRL') for n in names_upper),
        'has_inner_layers': any(n.endswith('.G1') for n in names_upper) and any(n.endswith('.G2') for n in names_upper),
    }
    return {'fileCount': len(entries), 'checks': checks, 'files': entries}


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


def cmd_setup_pcb(a):
    cli = detect_cli(a.cli)
    spec = json.load(open(a.spec, encoding='utf-8'))
    sid, owned = resolve_session(cli, a)
    try:
        js_path = os.path.join(SCRIPT_DIR, 'pcb_setup_4layer_rules.js')
        res = run_cli(cli, [
            'invoke', '--session', sid,
            '--code-file', js_path,
            '--args', json.dumps(spec, ensure_ascii=False),
            '--timeout', '120000'
        ], timeout=130)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    finally:
        if owned:
            close_headless(cli, sid)


def cmd_polish_silkscreen(a):
    cli = detect_cli(a.cli)
    spec = json.load(open(a.spec, encoding='utf-8')) if a.spec else {}
    sid, owned = resolve_session(cli, a)
    try:
        js_path = os.path.join(SCRIPT_DIR, 'pcb_polish_silkscreen.js')
        res = run_cli(cli, [
            'invoke', '--session', sid,
            '--code-file', js_path,
            '--args', json.dumps(spec, ensure_ascii=False),
            '--timeout', '120000'
        ], timeout=130)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    finally:
        if owned:
            close_headless(cli, sid)


def cmd_export_mfg(a):
    cli = detect_cli(a.cli)
    os.makedirs(a.out_dir, exist_ok=True)
    js_path = os.path.join(SCRIPT_DIR, 'pcb_export_mfg.js')
    sid, owned = resolve_session(cli, a)
    report = {'signOff': None, 'written': {}, 'errors': {}, 'tsvChecks': {}, 'gerberInspect': None}
    try:
        def call_mode(mode, timeout_s=60):
            return run_cli(cli, [
                'invoke', '--session', sid,
                '--code-file', js_path,
                '--args', json.dumps({'mode': mode, 'prefix': a.prefix}, ensure_ascii=False),
                '--timeout', str(timeout_s * 1000)
            ], timeout=timeout_s + 15)

        sign_off = call_mode('signoff', timeout_s=45)
        report['signOff'] = sign_off
        if (sign_off.get('drcErrorCategories', 0) > 0 or sign_off.get('ratlinesTotal', 0) > 0) and not a.allow_drc_errors:
            print('BLOCKED: PCB DRC sign-off failed (errors or unrouted ratlines > 0). Pass --allow-drc-errors to override.', file=sys.stderr)
            print(json.dumps(sign_off, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(2)

        def save_b64(item, fname):
            raw = base64.b64decode(item['b64'])
            p = os.path.join(a.out_dir, fname)
            with open(p, 'wb') as f:
                f.write(raw)
            return p, len(raw)

        # Gerber ZIP
        gv = call_mode('gerber', timeout_s=75)
        if gv and gv.get('b64'):
            gp, gb = save_b64(gv, f'{a.prefix}_Gerber.zip')
            report['written']['gerber_zip'] = {'file': os.path.basename(gp), 'bytes': gb}
            report['gerberInspect'] = inspect_gerber_zip(gp)

        # BOM (XLSX + UTF-16LE TSV -> UTF-8 CSV)
        bv = call_mode('bom', timeout_s=45)
        if bv and bv.get('xlsx') and bv['xlsx'].get('b64'):
            p, b = save_b64(bv['xlsx'], f'{a.prefix}_BOM.xlsx')
            report['written']['bom_xlsx'] = {'file': os.path.basename(p), 'bytes': b}
        if bv and bv.get('csv') and bv['csv'].get('b64'):
            raw_tsv = base64.b64decode(bv['csv']['b64'])
            rows = decode_lceda_utf16_tsv(raw_tsv)
            csv_p = os.path.join(a.out_dir, f'{a.prefix}_BOM_UTF8.csv')
            with open(csv_p, 'w', encoding='utf-8-sig', newline='') as f:
                csv.writer(f).writerows(rows)
            report['written']['bom_utf8_csv'] = {'file': os.path.basename(csv_p), 'rows': len(rows)}
            report['tsvChecks']['bom'] = {'dataRows': max(0, len(rows) - 1)}

        # CPL (XLSX + UTF-16LE TSV -> UTF-8 CSV)
        cv = call_mode('cpl', timeout_s=45)
        if cv and cv.get('xlsx') and cv['xlsx'].get('b64'):
            p, b = save_b64(cv['xlsx'], f'{a.prefix}_CPL.xlsx')
            report['written']['cpl_xlsx'] = {'file': os.path.basename(p), 'bytes': b}
        if cv and cv.get('csv') and cv['csv'].get('b64'):
            raw_tsv = base64.b64decode(cv['csv']['b64'])
            rows = decode_lceda_utf16_tsv(raw_tsv)
            csv_p = os.path.join(a.out_dir, f'{a.prefix}_CPL_UTF8.csv')
            with open(csv_p, 'w', encoding='utf-8-sig', newline='') as f:
                csv.writer(f).writerows(rows)
            report['written']['cpl_utf8_csv'] = {'file': os.path.basename(csv_p), 'rows': len(rows)}
            report['tsvChecks']['cpl'] = {'dataRows': max(0, len(rows) - 1)}

        if a.with_ibom:
            try:
                iv = call_mode('ibom', timeout_s=45)
                if iv and iv.get('b64'):
                    p, b = save_b64(iv, f'{a.prefix}_iBOM.html')
                    report['written']['ibom_html'] = {'file': os.path.basename(p), 'bytes': b}
            except Exception as e:
                report['errors']['ibom'] = str(e)

        if a.with_pdf:
            try:
                pv = call_mode('pdf', timeout_s=45)
                if pv and pv.get('b64'):
                    p, b = save_b64(pv, f'{a.prefix}_PCB.pdf')
                    report['written']['pcb_pdf'] = {'file': os.path.basename(p), 'bytes': b}
            except Exception as e:
                report['errors']['pdf'] = str(e)

        with open(os.path.join(a.out_dir, f'{a.prefix}_DRC_SignOff.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        if owned:
            close_headless(cli, sid)


def render_pcb_audit_md(rep, title='Existing PCB Read-Only Deep Audit'):
    b = rep.get('board', {})
    c = rep.get('components', {})
    r = rep.get('routing', {})
    sk = rep.get('silkscreen', {})
    d = rep.get('drc', {})
    lines = [
        f'# {title}',
        '',
        f'> **Health Score**: `{rep.get("score", 0)} / 100` | **Size**: `{b.get("widthMm")} × {b.get("heightMm")} mm` | **DRC Cats**: `{d.get("errorCategories")}` | **Unrouted**: `{d.get("ratlinesTotal")}` | **Read-Only**: `true`',
        '',
        '## 1. Findings (P0 / P1 / P2)',
    ]
    for sev in ('P0', 'P1', 'P2'):
        items = rep.get('findings', {}).get(sev, [])
        lines.append(f'### {sev} ({len(items)})')
        if not items:
            lines.append('- None (PASS)')
        else:
            for it in items:
                lines.append(f'- {it}')
    lines += [
        '',
        '## 2. Key Board Metrics',
        f'- **Components**: `{c.get("total")}` (`Top: {c.get("top")}` / `Bottom: {c.get("bottom")}`), Fiducials detected: `{c.get("fiducialsDetected")}`',
        f'- **Routing**: `{r.get("tracksTotal")}` tracks (`byLayer={r.get("tracksByLayer")}`), min width `{r.get("minTrackMil")} mil`, vias `{r.get("viasTotal")}` (micro-vias `<0.3mm`: `{r.get("microViasCount")}`)',
        f'- **Pours**: `{rep.get("pours", {}).get("count")}` (dead-copper risk `preserveSilos=true`: `{rep.get("pours", {}).get("deadCopperRiskPours")}`)',
        f'- **Silkscreen (Top)**: `{sk.get("topCount")}` items — overlaps `{sk.get("overlapsCount")}`, via hits `{sk.get("viaHitsCount")}`, thin `<5mil` `{sk.get("thinSilkCount")}`, median dist `{sk.get("medianEdgeDistMm")} mm` (`>2.5mm`: `{sk.get("over2_5mmCount")}`, `>4mm`: `{sk.get("over4_0mmCount")}`)',
        f'- **Edge Stress**: MLCC `<3mm` from edge `{rep.get("mlccNearEdgeCount")}`, copper `<0.45mm` from edge `tracks={r.get("tracksNearEdgeCount")}, vias={r.get("viasNearEdgeCount")}`',
    ]
    return '\n'.join(lines) + '\n'


def cmd_audit_pcb(a):
    cli = detect_cli(a.cli)
    js_args = {}
    if a.netlist:
        sys.path.insert(0, SCRIPT_DIR)
        import sch_audit_topology as sat
        nl_text, _ = sat.load_netlist_text(a.netlist)
        _, refs = sat.parse_protel2_netlist(nl_text)
        js_args['schDesignators'] = sorted(refs)

    sid, owned = resolve_session(cli, a)
    try:
        js_path = os.path.join(SCRIPT_DIR, 'pcb_audit_board.js')
        res = run_cli(cli, [
            'invoke', '--session', sid,
            '--code-file', js_path,
            '--args', json.dumps(js_args, ensure_ascii=False),
            '--timeout', '90000'
        ], timeout=100)
        if a.json_out:
            os.makedirs(os.path.dirname(os.path.abspath(a.json_out)), exist_ok=True)
            with open(a.json_out, 'w', encoding='utf-8') as f:
                json.dump(res, f, ensure_ascii=False, indent=2)
        if a.md_out:
            os.makedirs(os.path.dirname(os.path.abspath(a.md_out)), exist_ok=True)
            with open(a.md_out, 'w', encoding='utf-8') as f:
                f.write(render_pcb_audit_md(res, a.title))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if res.get('findings', {}).get('P0') and not a.no_fail:
            sys.exit(2)
    finally:
        if owned:
            close_headless(cli, sid)


def cmd_audit_sch(a):
    cmd = [sys.executable, os.path.join(SCRIPT_DIR, 'sch_audit_topology.py'), a.netlist, '--title', a.title]
    if a.bom:
        cmd += ['--bom', a.bom]
    if a.json_out:
        cmd += ['--json-out', a.json_out]
    if a.md_out:
        cmd += ['--md-out', a.md_out]
    if a.no_fail:
        cmd += ['--no-fail']
    sys.exit(subprocess.run(cmd).returncode)


def cmd_audit_mfg(a):
    cmd = [sys.executable, os.path.join(SCRIPT_DIR, 'audit_mfg_package.py'), '--title', a.title]
    if a.gerber:
        cmd += ['--gerber', a.gerber]
    if a.bom:
        cmd += ['--bom', a.bom]
    if a.cpl:
        cmd += ['--cpl', a.cpl]
    if a.json_out:
        cmd += ['--json-out', a.json_out]
    if a.md_out:
        cmd += ['--md-out', a.md_out]
    if a.no_fail:
        cmd += ['--no-fail']
    sys.exit(subprocess.run(cmd).returncode)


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

    p4 = sub.add_parser('setup-pcb', help='Apply declarative 4L stackup, rules, net classes, moats & pours')
    p4.add_argument('--spec', required=True, help='Declarative 4L rules/pours JSON spec')
    p4.add_argument('--project-id', default=None)
    p4.add_argument('--project-path', default=None)
    p4.add_argument('--session', default=None)
    p4.add_argument('--reuse-gui', action='store_true', help='Reuse alive user GUI session without closing it')
    p4.set_defaults(func=cmd_setup_pcb)

    psk = sub.add_parser('polish-silkscreen', help='V3 tight component-hugging Designators & pin silkscreen (0 overlaps/via hits)')
    psk.add_argument('--spec', default=None, help='Optional pin/board silkscreen & body-override JSON spec (omit to auto-detect live PCB)')
    psk.add_argument('--project-id', default=None)
    psk.add_argument('--project-path', default=None)
    psk.add_argument('--session', default=None)
    psk.add_argument('--reuse-gui', action='store_true', help='Reuse alive user GUI session without closing it')
    psk.set_defaults(func=cmd_polish_silkscreen)

    pm = sub.add_parser('export-mfg', help='Enforce 0-DRC sign-off gate and export Gerber ZIP, BOM & CPL')
    pm.add_argument('--out-dir', required=True)
    pm.add_argument('--prefix', default='Board')
    pm.add_argument('--project-id', default=None)
    pm.add_argument('--project-path', default=None)
    pm.add_argument('--session', default=None)
    pm.add_argument('--reuse-gui', action='store_true', help='Reuse alive user GUI session without closing it')
    pm.add_argument('--allow-drc-errors', action='store_true')
    pm.add_argument('--with-ibom', action='store_true')
    pm.add_argument('--with-pdf', action='store_true')
    pm.set_defaults(func=cmd_export_mfg)

    pap = sub.add_parser('audit-pcb', help='Read-only deep PCB diagnostics (DFM/EMI/edge/silkscreen/sync)')
    pap.add_argument('--project-id', default=None)
    pap.add_argument('--project-path', default=None)
    pap.add_argument('--session', default=None)
    pap.add_argument('--reuse-gui', action='store_true', help='Reuse alive user GUI session without closing it')
    pap.add_argument('--netlist', default=None, help='Optional schematic Protel2 .net or erc_netlist.json for 1:1 sync check')
    pap.add_argument('--json-out', default=None)
    pap.add_argument('--md-out', default=None)
    pap.add_argument('--title', default='Existing PCB Read-Only Deep Audit')
    pap.add_argument('--no-fail', action='store_true')
    pap.set_defaults(func=cmd_audit_pcb)

    pas = sub.add_parser('audit-sch', help='Read-only existing schematic topology, circuit rules & BOM audit')
    pas.add_argument('--netlist', required=True, help='Protel2 .net or erc_netlist.json')
    pas.add_argument('--bom', default=None, help='Optional BOM .csv/.tsv')
    pas.add_argument('--json-out', default=None)
    pas.add_argument('--md-out', default=None)
    pas.add_argument('--title', default='Existing Schematic Read-Only Audit')
    pas.add_argument('--no-fail', action='store_true')
    pas.set_defaults(func=cmd_audit_sch)

    pam = sub.add_parser('audit-mfg', help='Offline Gerber ZIP + BOM + CPL manufacturing package audit')
    pam.add_argument('--gerber', default=None)
    pam.add_argument('--bom', default=None)
    pam.add_argument('--cpl', default=None)
    pam.add_argument('--json-out', default=None)
    pam.add_argument('--md-out', default=None)
    pam.add_argument('--title', default='Offline Manufacturing Package Audit')
    pam.add_argument('--no-fail', action='store_true')
    pam.set_defaults(func=cmd_audit_mfg)

    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
