#!/usr/bin/env python3
"""Конвертер выгрузки Wahapedia (CSV, разделитель '|') в компактный data/units.json.
Запуск: python3 tools/build_data.py <папка_с_csv> <выходной_json>"""
import csv, json, re, sys, html
from collections import defaultdict
from pathlib import Path

csv.field_size_limit(10**9)
src, out = Path(sys.argv[1]), Path(sys.argv[2])
TAG = re.compile(r'<[^>]+>')

def rows(name):
    with open(src / name, encoding='utf-8-sig', newline='') as f:
        r = csv.reader(f, delimiter='|', quoting=csv.QUOTE_NONE)
        head = [h.strip() for h in next(r)]
        for row in r:
            if not any(c.strip() for c in row):
                continue
            yield {h: (row[i].strip() if i < len(row) else '') for i, h in enumerate(head) if h}

def text(s):
    return re.sub(r'\s+', ' ', html.unescape(TAG.sub(' ', s or ''))).strip()

def num(s, default=0):
    m = re.search(r'\d+', s or '')
    return int(m.group()) if m else default

def small(v):  # "3" -> 3, "d3" -> 2, "d6" -> 3
    v = v.lower()
    return int(v) if v.isdigit() else {'d3': 2, 'd6': 3}.get(v, 1)

def keywords(desc):
    t = text(desc).lower()
    k = {}
    if re.search(r'\blethal hits\b', t): k['let'] = 1
    m = re.search(r'sustained hits\s*(\d+|d3|d6)', t)
    if m: k['sus'] = small(m.group(1))
    if 'devastating wounds' in t: k['dev'] = 1
    if re.search(r'\btorrent\b', t): k['tor'] = 1
    m = re.search(r'\bblast\b\s*(\d+)?', t)
    if m: k['blast'] = int(m.group(1) or 1)
    m = re.search(r'rapid fire\s*(\d+|d3|d6)', t)
    if m: k['rf'] = small(m.group(1))
    m = re.search(r'\bmelta\b\s*(\d+|d3|d6)', t)
    if m: k['melta'] = small(m.group(1))
    if 'twin-linked' in t: k['twin'] = 1
    return k, t[:120]

factions = {r['id']: r['name'] for r in rows('Factions.csv')}
sheets = {r['id']: r for r in rows('Datasheets.csv') if r.get('virtual', '').lower() != 'true'}

models = defaultdict(list)
for r in sorted(rows('Datasheets_models.csv'), key=lambda r: num(r.get('line'), 0)):
    models[r['datasheet_id']].append([r.get('name', ''), num(r.get('T')), num(r.get('Sv')),
                                      num(r.get('inv_sv')), num(r.get('W'), 1)])

weapons = defaultdict(list)
wg = sorted(rows('Datasheets_wargear.csv'), key=lambda r: (num(r.get('line'), 0), num(r.get('line_in_wargear'), 0)))
for r in wg:
    if not r.get('name'):
        continue
    k, x = keywords(r.get('description', ''))
    bs = r.get('BS_WS', '')
    weapons[r['datasheet_id']].append({
        'n': text(r['name']), 't': 'M' if r.get('type', '').lower().startswith('m') else 'R',
        'r': text(r.get('range', '')), 'a': text(r.get('A', '')).upper(),
        'bs': num(bs) if re.search(r'\d', bs) else 0,
        's': num(r.get('S')) if re.search(r'\d', r.get('S', '')) else 0,
        'ap': num(r.get('AP')), 'd': text(r.get('D', '')).upper(), 'k': k, 'x': x})

fnp = {}
for r in rows('Datasheets_abilities.csv'):
    m = re.search(r'feel no pain\s*(\d)\+', text(r.get('name', '') + ' ' + r.get('parameter', '')), re.I)
    if m and r['datasheet_id'] not in fnp:
        fnp[r['datasheet_id']] = int(m.group(1))

size = defaultdict(lambda: [0, 0])
for r in rows('Datasheets_unit_composition.csv'):
    m = re.match(r'\s*(\d+)(?:\s*[-–]\s*(\d+))?\s+\S', text(r.get('description', '')))
    if m:
        lo = int(m.group(1)); hi = int(m.group(2) or lo)
        size[r['datasheet_id']][0] += lo; size[r['datasheet_id']][1] += hi

units = []
for i, s in sheets.items():
    if i not in models:
        continue
    lo, hi = size[i] if size[i][1] else [1, 1]
    u = {'i': i, 'n': text(s['name']), 'f': s.get('faction_id', ''), 'm': models[i], 'sz': [lo, hi], 'w': weapons.get(i, [])}
    if i in fnp: u['fnp'] = fnp[i]
    units.append(u)
units.sort(key=lambda u: u['n'].lower())

used = {u['f'] for u in units}
last = next(iter(rows('Last_update.csv')), {}).get('last_update', '')
data = {'v': last, 'f': sorted([[k, v] for k, v in factions.items() if k in used], key=lambda x: x[1].lower()), 'u': units}
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print(f'units: {len(units)}, factions: {len(data["f"])}, weapons: {sum(len(u["w"]) for u in units)}, size: {out.stat().st_size} bytes')
