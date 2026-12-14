#!/usr/bin/env python3
"""
Split an EasyEDA Pro exported BOM CSV into:
  1. In-stock items (matched by LCSC C-code against a local inventory file)
  2. Items to purchase from LCSC

Usage:
    python3 split_inventory_bom.py --bom <BOM.csv> --inventory <inventory.txt|json|xlsx> --out <output.md> --title "项目名 V1.0"
"""

import argparse
import csv
import io
import re


def load_inventory_codes(path: str):
    if path.lower().endswith('.xlsx'):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        chunks = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for cell in row:
                    if cell is not None:
                        chunks.append(str(cell))
        text = '\n'.join(chunks)
    else:
        text = open(path, encoding='utf-8', errors='ignore').read()
    return set(re.findall(r'\bC\d{4,}\b', text))


def decode_bom_csv(path: str):
    raw = open(path, 'rb').read()
    for enc in ('utf-16', 'utf-8-sig', 'utf-8', 'gbk'):
        try:
            text = raw.decode(enc)
            if 'Designator' in text or '位号' in text:
                return text
        except Exception:
            continue
    raise RuntimeError(f'Unable to decode BOM CSV: {path}')


def get_col(row, candidates):
    for c in candidates:
        for k in row.keys():
            if k and c.lower() in k.lower():
                return (row[k] or '').strip()
    return ''


def main():
    ap = argparse.ArgumentParser(description='Split EasyEDA BOM into inventory vs LCSC purchase list')
    ap.add_argument('--bom', required=True, help='EasyEDA exported BOM CSV file')
    ap.add_argument('--inventory', required=True, help='Local inventory file (.xlsx, .txt, or .json containing LCSC C-codes)')
    ap.add_argument('--out', required=True, help='Output Markdown file path')
    ap.add_argument('--title', default='控制板 BOM 拆分清单', help='Document title')
    args = ap.parse_args()

    inv_codes = load_inventory_codes(args.inventory)
    csv_text = decode_bom_csv(args.bom)
    delim = '\t' if '\t' in csv_text.splitlines()[0] else ','
    rows = list(csv.DictReader(io.StringIO(csv_text), delimiter=delim))

    in_stock = []
    to_buy = []
    total_pcs = 0

    for r in rows:
        qty_s = get_col(r, ['Quantity', '数量'])
        qty = int(qty_s) if qty_s.isdigit() else 1
        total_pcs += qty
        des = get_col(r, ['Designator', '位号'])
        name = get_col(r, ['Name', '名称', 'Comment', 'Device'])
        val_col = get_col(r, ['Value', '值'])
        fp = get_col(r, ['Footprint', '封装'])
        part_no = get_col(r, ['Manufacturer Part', '器件型号', '型号'])
        lcsc = get_col(r, ['Supplier Part', 'LCSC', '立创', '商品编号'])
        m = re.search(r'C\d+', lcsc)
        code = m.group(0) if m else lcsc
        label = part_no or name
        if val_col and val_col not in label:
            label = f'{label} ({val_col})'
        entry = (des, qty, label, fp, code)
        if code and code in inv_codes:
            in_stock.append(entry)
        else:
            to_buy.append(entry)

    stock_pcs = sum(x[1] for x in in_stock)
    buy_pcs = sum(x[1] for x in to_buy)

    md = [
        f'# {args.title} — 现有库存出库 vs 立创商城采购清单',
        '',
        f'- **统计汇总**：共 **{len(rows)} 种**物料、总计 **{total_pcs} 颗**元器件。',
        f'- **现有库存直接出库**：**{len(in_stock)} 种 / {stock_pcs} 颗**（覆盖率 **{stock_pcs * 100 / max(1, total_pcs):.1f}%**）。',
        f'- **需从立创商城新采购**：**{len(to_buy)} 种 / {buy_pcs} 颗**。',
        '',
        '## 一、直接从现有库存出库',
        '',
        '| 位号 | 数量 | 型号 / 规格 | 封装 | 立创编号 |',
        '| :--- | :---: | :--- | :--- | :---: |',
    ]
    for des, qty, label, fp, code in in_stock:
        md.append(f'| `{des}` | {qty} | {label} | {fp} | `{code}` |')

    md += [
        '',
        '## 二、需在立创商城新采购物料',
        '',
        '| 位号 | 数量 | 型号 / 规格 | 封装 | 立创编号 |',
        '| :--- | :---: | :--- | :--- | :---: |',
    ]
    for des, qty, label, fp, code in to_buy:
        md.append(f'| `{des}` | {qty} | {label} | {fp} | `{code}` |')

    open(args.out, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(f'Wrote {args.out}: {len(in_stock)} stock ({stock_pcs} pcs) / {len(to_buy)} buy ({buy_pcs} pcs)')


if __name__ == '__main__':
    main()
