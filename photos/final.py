# The chosen photos, at 1280 px, with author and licence.
import json, os, re, time, html, urllib.request, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'final'); os.makedirs(OUT, exist_ok=True)
UA = 'nouvel-an-photos/1.0 (https://github.com/DomenicoSisimulo/nouvel-an)'
def get(url, data=None):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': UA}), timeout=60) as f: return f.read()
        except Exception as e: print(e, url[:120]); time.sleep(3 * (n + 1))
plain = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
want = json.load(open(os.path.join(HERE, 'final.json'), encoding='utf8'))
q = json.loads(get('https://commons.wikimedia.org/w/api.php', urllib.parse.urlencode({'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo', 'iiprop': 'url|size|mime|extmetadata', 'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl', 'iiurlwidth': '1280', 'titles': '|'.join(w['title'] for w in want.values())}).encode()))['query']
norm = {n['from']: n['to'] for n in q.get('normalized', [])}; pages = {p['title']: p for p in q['pages']}
for k, w in want.items():
    i = pages[norm.get(w['title'], w['title'])]['imageinfo'][0]; x = i.get('extmetadata') or {}
    v = lambda n: plain((x.get(n) or {}).get('value'))
    b = get(i['thumburl']); w.update(src=i['thumburl'], page=i['descriptionurl'], by=v('Artist'), lic=v('LicenseShortName'), licUrl=v('LicenseUrl'), file=k + ('.png' if b[:4] == b'\x89PNG' else '.jpg'))
    w['from'] = 'Wikimedia Commons'; open(os.path.join(OUT, w['file']), 'wb').write(b)
json.dump(want, open(os.path.join(OUT, 'final.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
