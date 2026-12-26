# Downloads the candidate photos listed in list.json, with author and licence.
import json, os, re, sys, time, html, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)
UA = 'nouvel-an-photos/1.0 (https://github.com/DomenicoSisimulo/nouvel-an)'
API = 'https://commons.wikimedia.org/w/api.php'
LOG = []
STEP = sys.argv[1]
END = time.time() + 300
T0 = time.time()
def get(url, data=None, tries=4):
    for n in range(tries):
        if time.time() > END: LOG.append('trop tard ' + url[:120]); return None, ''
        try:
            r = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
            with urllib.request.urlopen(r, timeout=40) as f:
                return f.read(), f.headers.get('content-type', '')
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < tries - 1:
                LOG.append('%ds %s attente=%s %s' % (time.time() - T0, e.code, e.headers.get('retry-after'), url[:110]))
                time.sleep(min(12, int(e.headers.get('retry-after') or 0) or 3 * (n + 1)))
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
names = sorted({n for w in want.values() for n in w.get('files', [])}) if STEP == 'files' else []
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
    LOG.append('%ds %s : %s' % (time.time() - T0, q, 'rien recu' if not body else json.loads(body).get('result_count')))
    time.sleep(1)
    out = []
    for r in (json.loads(body).get('results') or []) if body else []:
        out.append({'title': r.get('title') or '', 'src': r['url'], 'page': r.get('foreign_landing_url') or '', 'by': r.get('creator') or '', 'lic': ('CC ' + r['license'].upper() + ' ' + (r.get('license_version') or '')).strip() if r['license'] not in ('cc0', 'pdm') else {'cc0': 'CC0', 'pdm': 'Public domain'}[r['license']],
                    'licUrl': r.get('license_url') or '', 'desc': ' '.join(t['name'] for t in (r.get('tags') or [])[:12])[:200], 'ow': r.get('width') or 0, 'oh': r.get('height') or 0, 'from': {'flickr': 'Flickr', 'wikimedia': 'Wikimedia Commons'}.get(r.get('source'), r.get('source') or '')})
    return out
MF = os.path.join(OUT, 'meta.json')
meta = json.load(open(MF, encoding='utf8')) if os.path.exists(MF) else {k: [] for k in want}
jobs = []
def add(k, r):
    if r and r['page'] not in {x['page'] for x in meta[k]}:
        r['n'] = len(meta[k]); meta[k].append(r); jobs.append((k, r['n'], r))
for k, w in want.items():
    if STEP == 'files':
        for n in w['files']: add(k, byname.get(n))
    if STEP == 'search':
        for q in w['search']:
            pages = commons({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': 'filetype:bitmap ' + q, 'gsrlimit': '4'}).get('pages', [])
            for p in sorted(pages, key=lambda p: p.get('index', 0)): add(k, rec(p))
    if STEP == 'open':
        for q in w['open']:
            for r in openverse(q)[:4]: add(k, r)
LOG.append('%ds recherche faite, %d photos a prendre' % (time.time() - T0, len(jobs)))
END = max(END, time.time() + 45)
def dl(j):
    k, n, r = j
    b, t = get(r['src'])
    r['file'] = None
    if not b or len(b) < 1500 or len(b) > 9e6: return
    ext = 'png' if b[:4] == b'\x89PNG' else 'webp' if b[8:12] == b'WEBP' else 'jpg'
    r['file'] = '%s__%d.%s' % (k, n, ext)
    open(os.path.join(OUT, r['file']), 'wb').write(b)
with ThreadPoolExecutor(2) as ex: list(ex.map(dl, jobs))
json.dump(meta, open(MF, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
open(os.path.join(OUT, 'log.txt'), 'a', encoding='utf8').write('== ' + STEP + '\n' + '\n'.join(LOG) + '\n%ds, %d photos\n' % (time.time() - T0, sum(1 for j in jobs if j[2].get('file'))))
