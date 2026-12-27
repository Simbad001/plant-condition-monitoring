"""Embed the machine catalogue, chapter titles, sensor rules and the example
project into platform/index.html (so the page works offline as one file).

Reads (read-only):
  ../../../machine_guide/machine-catalogue.csv   (all rows)
  ../../../machine_guide/README.md                  (chapter titles from the chapter table)
  sensor_rules.json
  ../../example/example-project.json                (written by make_example.py)
Rewrites only the contents of two <script type="application/json"> blocks in index.html:
  id="catalogue-data" and id="example-data".

Run:  python -I build_embeds.py
"""
import csv
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORM = os.path.normpath(os.path.join(HERE, '..'))
LAYOUT = os.path.normpath(os.path.join(PLATFORM, '..'))
ROOT = os.path.normpath(os.path.join(LAYOUT, '..'))
CATALOGUE = os.path.join(ROOT, 'machine_guide', 'machine-catalogue.csv')
README = os.path.join(ROOT, 'machine_guide', 'README.md')
INDEX = os.path.join(PLATFORM, 'index.html')


def to_script_json(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    # '<' only occurs inside JSON strings; \u003c keeps '</script>' and '<!--' out of the page
    return s.replace('<', '\\u003c')


def chapter_titles():
    titles = {}
    for line in open(README, encoding='utf-8'):
        m = re.match(r'^\|\s*(\d+\.\d+[ab]?)\s*\|\s*([^|]+?)\s*\|', line)
        if m:
            t = m.group(2)
            t = re.sub(r'\s*\(family \d+[^)]*\)', '', t)
            t = re.sub(r'\s*-\s*family \d+ starts', '', t)
            titles[m.group(1)] = t.strip()
    return titles


def main():
    rows = list(csv.reader(open(CATALOGUE, encoding='utf-8')))
    cols, data = rows[0], [r for r in rows[1:] if r]
    titles = chapter_titles()
    chapters = []
    for r in data:
        if r[0] not in [c[0] for c in chapters]:
            chapters.append([r[0], titles.get(r[0], r[1])])
    rules = json.load(open(os.path.join(HERE, 'sensor_rules.json'), encoding='utf-8'))['rules']
    catalogue = {
        'source': 'machine_guide/machine-catalogue.csv',
        'built': datetime.date.today().isoformat(),
        'cols': cols, 'rows': data, 'chapters': chapters, 'rules': rules,
    }
    example = json.load(open(os.path.join(LAYOUT, 'example', 'example-project.json'), encoding='utf-8'))

    html = open(INDEX, encoding='utf-8').read()
    for sid, obj in (('catalogue-data', catalogue), ('example-data', example)):
        pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % sid, re.S)
        if not pat.search(html):
            raise SystemExit('marker not found: ' + sid)
        payload = to_script_json(obj)
        html = pat.sub(lambda m: m.group(1) + payload + m.group(3), html, count=1)
    with open(INDEX, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)
    print('catalogue rows', len(data), 'chapters', len(chapters), 'titles from README', len(titles),
          'rules', len(rules), '| page bytes', len(html.encode('utf-8')))


if __name__ == '__main__':
    main()
