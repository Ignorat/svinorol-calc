#!/usr/bin/env python3
"""Конвертер выгрузки Wahapedia (CSV, разделитель '|') в компактные JSON для приложения.
Запуск: python3 tools/build_data.py <папка_с_csv> <data/units.json>
Создаёт units.json (лёгкий, для расчёта) и рядом sheets.json (полные даташиты, грузится по кнопке)."""
import csv, json, re, sys, html
from collections import defaultdict
from pathlib import Path

csv.field_size_limit(10**9)
src, out = Path(sys.argv[1]), Path(sys.argv[2])
TAG = re.compile(r'<[^>]+>')

def rows(name, optional=False):
    p = src / name
    if optional and not p.exists():
        return
    with open(p, encoding='utf-8-sig', newline='') as f:
        r = csv.reader(f, delimiter='|', quoting=csv.QUOTE_NONE)
        head = [h.strip() for h in next(r)]
        for row in r:
            if not any(c.strip() for c in row):
                continue
            yield {h: (row[i].strip() if i < len(row) else '') for i, h in enumerate(head) if h}

def text(s):
    return re.sub(r'\s+', ' ', html.unescape(TAG.sub(' ', s or ''))).strip()

def rich(s):  # HTML -> текст с переносами строк
    s = re.sub(r'(?i)<br\s*/?>', '\n', s or '')
    s = re.sub(r'(?i)</(p|div|tr|ul|ol)>', '\n', s)
    s = re.sub(r'(?i)<li[^>]*>', '• ', s)
    s = re.sub(r'(?i)</li>', '\n', s)
    s = html.unescape(TAG.sub('', s))
    s = re.sub(r'[ \t\xa0]+', ' ', s)
    return re.sub(r'\n\s*\n+', '\n', s).strip()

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
by_name = {i: text(s['name']) for i, s in sheets.items()}
abil = {r['id']: r for r in rows('Abilities.csv', True)}

def sort_key(r):
    return (num(r.get('line'), 0), num(r.get('line_in_wargear'), 0))

models, models_full = defaultdict(list), defaultdict(list)
for r in sorted(rows('Datasheets_models.csv'), key=sort_key):
    d = r['datasheet_id']
    models[d].append([r.get('name', ''), num(r.get('T')), num(r.get('Sv')), num(r.get('inv_sv')), num(r.get('W'), 1)])
    models_full[d].append([text(r.get('name', '')), r.get('M', ''), r.get('T', ''), r.get('Sv', ''), r.get('inv_sv', ''),
                           text(r.get('inv_sv_descr', '')), r.get('W', ''), r.get('Ld', ''), r.get('OC', ''),
                           (r.get('base_size', '') + ' ' + text(r.get('base_size_descr', ''))).strip()])

weapons, weapons_full = defaultdict(list), defaultdict(list)
for r in sorted(rows('Datasheets_wargear.csv'), key=sort_key):
    if not r.get('name'):
        continue
    d = r['datasheet_id']
    k, x = keywords(r.get('description', ''))
    bs = r.get('BS_WS', '')
    weapons[d].append({
        'n': text(r['name']), 't': 'M' if r.get('type', '').lower().startswith('m') else 'R',
        'r': text(r.get('range', '')), 'a': text(r.get('A', '')).upper(),
        'bs': num(bs) if re.search(r'\d', bs) else 0,
        's': num(r.get('S')) if re.search(r'\d', r.get('S', '')) else 0,
        'ap': num(r.get('AP')), 'd': text(r.get('D', '')).upper(), 'k': k, 'x': x})
    weapons_full[d].append([text(r.get('dice', '')), text(r['name']), 'M' if r.get('type', '').lower().startswith('m') else 'R',
                            text(r.get('range', '')), text(r.get('A', '')), text(bs), text(r.get('S', '')),
                            text(r.get('AP', '')), text(r.get('D', '')), rich(r.get('description', ''))])

fnp, abilities = {}, defaultdict(list)
for r in sorted(rows('Datasheets_abilities.csv'), key=lambda r: num(r.get('line'), 0)):
    d, a = r['datasheet_id'], abil.get(r.get('ability_id', ''), {})
    name = text(r.get('name') or a.get('name', ''))
    desc = rich(r.get('description') or a.get('description', ''))
    param = text(r.get('parameter', ''))
    abilities[d].append([text(r.get('type', '')), name, param, desc, text(r.get('model', ''))])
    m = re.search(r'feel no pain\s*(\d)\+', name + ' ' + param, re.I)
    if m and d not in fnp:
        fnp[d] = int(m.group(1))

kw = defaultdict(list)
for r in rows('Datasheets_keywords.csv', True):
    kw[r['datasheet_id']].append([text(r.get('keyword', '')), 1 if r.get('is_faction_keyword', '').lower() == 'true' else 0])

options = defaultdict(list)
for r in sorted(rows('Datasheets_options.csv', True), key=lambda r: num(r.get('line'), 0)):
    options[r['datasheet_id']].append(rich(r.get('button', '') + ' ' + r.get('description', '')))

comp, size = defaultdict(list), defaultdict(lambda: [0, 0])
for r in sorted(rows('Datasheets_unit_composition.csv'), key=lambda r: num(r.get('line'), 0)):
    d = r['datasheet_id']
    comp[d].append(rich(r.get('description', '')))
    m = re.match(r'\s*(\d+)(?:\s*[-–]\s*(\d+))?\s+\S', text(r.get('description', '')))
    if m:
        lo = int(m.group(1)); hi = int(m.group(2) or lo)
        size[d][0] += lo; size[d][1] += hi

cost = defaultdict(list)
for r in sorted(rows('Datasheets_models_cost.csv', True), key=lambda r: num(r.get('line'), 0)):
    cost[r['datasheet_id']].append([text(r.get('description', '')), text(r.get('cost', ''))])

leads, led_by = defaultdict(list), defaultdict(list)
for r in rows('Datasheets_leader.csv', True):
    a, b = r.get('leader_id', ''), r.get('attached_id', '')
    if a in by_name and b in by_name:
        leads[a].append(by_name[b]); led_by[b].append(by_name[a])

units, details = [], {}
for i, s in sheets.items():
    if i not in models:
        continue
    lo, hi = size[i] if size[i][1] else [1, 1]
    u = {'i': i, 'n': by_name[i], 'f': s.get('faction_id', ''), 'm': models[i], 'sz': [lo, hi], 'w': weapons.get(i, [])}
    if i in fnp: u['fnp'] = fnp[i]
    units.append(u)
    details[i] = {'ro': text(s.get('role', '')), 'lo': rich(s.get('loadout', '')), 'tr': rich(s.get('transport', '')),
                  'm': models_full[i], 'w': weapons_full.get(i, []), 'ab': abilities.get(i, []), 'kw': kw.get(i, []),
                  'co': comp.get(i, []), 'op': options.get(i, []), 'pt': cost.get(i, []),
                  'dm': [text(s.get('damaged_w', '')), rich(s.get('damaged_description', ''))],
                  'ld': sorted(set(leads.get(i, []))), 'lb': sorted(set(led_by.get(i, []))), 'u': s.get('link', '')}
units.sort(key=lambda u: u['n'].lower())

used = {u['f'] for u in units}
last = next(iter(rows('Last_update.csv')), {}).get('last_update', '')
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(dump({'v': last, 'f': sorted([[k, v] for k, v in factions.items() if k in used], key=lambda x: x[1].lower()), 'u': units}), encoding='utf-8')
sheet_path = out.with_name('sheets.json')
sheet_path.write_text(dump(details), encoding='utf-8')
print(f'units: {len(units)}, weapons: {sum(len(u["w"]) for u in units)}, units.json: {out.stat().st_size} bytes, sheets.json: {sheet_path.stat().st_size} bytes')
