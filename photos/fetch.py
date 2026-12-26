# Downloads the candidate photos listed in list.json, with author and licence.
import json, os, re, time, html, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)
UA = 'nouvel-an-photos/1.0 (https://github.com/DomenicoSisimulo/nouvel-an)'
API = 'https://commons.wikimedia.org/w/api.php'
LOG = []
def get(url, data=None, tries=6):
    for n in range(tries):
        try:
            r = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
            with urllib.request.urlopen(r, timeout=40) as f:
                return f.read(), f.headers.get('content-type', '')
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < tries - 1:
                time.sleep(min(60, int(e.headers.get('retry-after') or 0) or 3 * (n + 1)))
                continue
            LOG.append('%s %s' % (e.code, url[:200])); return None, ''
        except Exception as e:
            if n < tries - 1: time.sleep(2 * (n + 1)); continue
            LOG.append('%s %s' % (e, url[:200])); return None, ''
plain = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
PROPS = {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo', 'iiprop': 'url|size|mime|extmetadata',
         'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl|ImageDescription|DateTimeOriginal', 'iiurlwidth': '960'}
def commons(extra):
    body, _ = get(API, urllib.parse.urlencode({**PROPS, **extra}).encode())
    return (json.loads(body).get('query') or {}) if body else {}
def rec(p):
    i = (p.get('imageinfo') or [None])[0]
    if not i or not i.get('thumburl') or not re.match(r'image/(jpeg|png|webp|tiff)', i.get('mime', '')): return None
    x = i.get('extmetadata') or {}
    v = lambda n: plain((x.get(n) or {}).get('value'))
    return {'title': p['title'], 'src': i['thumburl'], 'page': i['descriptionurl'], 'by': v('Artist')[:120], 'lic': v('LicenseShortName'),
            'licUrl': v('LicenseUrl'), 'desc': v('ImageDescription')[:300], 'date': v('DateTimeOriginal')[:20], 'ow': i['width'], 'oh': i['height'], 'from': 'Wikimedia Commons'}
want = json.load(open(os.path.join(HERE, 'list.json'), encoding='utf8'))
# exact files, by lots of 40
names = sorted({n for w in want.values() for n in w.get('files', [])})
byname = {}
for a in range(0, len(names), 40):
    q = commons({'titles': '|'.join('File:' + n for n in names[a:a + 40]), 'redirects': '1'})
    to = {x['from']: x['to'] for x in q.get('normalized', []) + q.get('redirects', [])}
    pages = {p['title']: rec(p) for p in q.get('pages', [])}
    for n in names[a:a + 40]:
        t = 'File:' + n
        for _ in range(3): t = to.get(t, t)
        byname[n] = pages.get(t)
        if not byname[n]: LOG.append('absent: ' + n)
def openverse(q):
    body, _ = get('https://api.openverse.org/v1/images/?' + urllib.parse.urlencode({'q': q, 'page_size': 8, 'license': 'by,by-sa,by-nc,by-nc-sa,cc0,pdm'}))
    time.sleep(3.2)
    out = []
    for r in (json.loads(body).get('results') or []) if body else []:
        out.append({'title': r.get('title') or '', 'src': r['url'], 'page': r.get('foreign_landing_url') or '', 'by': r.get('creator') or '', 'lic': ('CC ' + r['license'].upper() + ' ' + (r.get('license_version') or '')).strip() if r['license'] not in ('cc0', 'pdm') else {'cc0': 'CC0', 'pdm': 'Public domain'}[r['license']],
                    'licUrl': r.get('license_url') or '', 'desc': ' '.join(t['name'] for t in (r.get('tags') or [])[:12])[:200], 'ow': r.get('width') or 0, 'oh': r.get('height') or 0, 'from': {'flickr': 'Flickr', 'wikimedia': 'Wikimedia Commons'}.get(r.get('source'), r.get('source') or '')})
    return out
meta = {}
jobs = []
for k, w in want.items():
    c, seen = [], set()
    def add(r):
        if r and r['page'] not in seen: seen.add(r['page']); c.append(r)
    for n in w.get('files', []): add(byname.get(n))
    for q in w.get('search', []):
        pages = commons({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': 'filetype:bitmap ' + q, 'gsrlimit': str(w.get('n', 5))}).get('pages', [])
        for p in sorted(pages, key=lambda p: p.get('index', 0)): add(rec(p))
        time.sleep(0.3)
    for q in w.get('open', []):
        for r in openverse(q)[:w.get('on', 5)]: add(r)
    meta[k] = c[:w.get('max', 9)]
    for n, r in enumerate(meta[k]): jobs.append((k, n, r))
def dl(j):
    k, n, r = j
    b, t = get(r['src'])
    if not b or len(b) < 1500 or len(b) > 9e6: r['file'] = None; return
    ext = 'png' if b[:4] == b'\x89PNG' else 'webp' if b[8:12] == b'WEBP' else 'jpg'
    r['file'] = '%s__%d.%s' % (k, n, ext)
    open(os.path.join(OUT, r['file']), 'wb').write(b)
with ThreadPoolExecutor(3) as ex: list(ex.map(dl, jobs))
json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
open(os.path.join(OUT, 'log.txt'), 'w', encoding='utf8').write('\n'.join(LOG) + '\n%d photos\n' % sum(1 for j in jobs if j[2].get('file')))
print('\n'.join(LOG)); print(len(jobs))
