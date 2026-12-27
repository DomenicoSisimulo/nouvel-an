# Finds the mosaics of Chisinau and Bucharest: positions (OpenStreetMap, Wikidata) and free photos (Wikimedia Commons).
import json, os, re, sys, time, html, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
UA = 'nouvel-an-photos/1.0 (https://github.com/DomenicoSisimulo/nouvel-an)'
API = 'https://commons.wikimedia.org/w/api.php'
STEP, LOG, T0 = sys.argv[1], [], time.time()
END = T0 + 200
def get(url, data=None, tries=4, head=None):
    for n in range(tries):
        if time.time() > END: LOG.append('trop tard ' + url[:120]); return None
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': UA, **(head or {})}), timeout=60) as f: return f.read()
        except urllib.error.HTTPError as e:
            LOG.append('%ds %s attente=%s %s' % (time.time() - T0, e.code, e.headers.get('retry-after'), url[:120]))
            if e.code in (429, 500, 502, 503, 504) and n < tries - 1: time.sleep(min(15, int(e.headers.get('retry-after') or 0) or 4 * (n + 1))); continue
            return None
        except Exception as e:
            LOG.append('%s %s' % (e, url[:120])); time.sleep(2)
    return None
def save(name, v): json.dump(v, open(os.path.join(OUT, name), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
plain = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
BOX = {'chi': (46.93, 28.70, 47.10, 29.00), 'buc': (44.33, 25.95, 44.56, 26.26)}
if STEP == 'map':
    geo = {}
    for a in json.load(open(os.path.join(HERE, 'addresses2.json'), encoding='utf8')):
        b = get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode({'q': a, 'format': 'jsonv2', 'limit': 3, 'addressdetails': 0, 'extratags': 1}))
        geo[a] = [{k: r.get(k) for k in ('lat', 'lon', 'display_name', 'category', 'type', 'osm_type', 'osm_id')} for r in json.loads(b)] if b else None
        time.sleep(1.1)
    save('geocode2.json', geo)
if STEP == 'commons':
    PROPS = {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo|coordinates|categories', 'cllimit': 'max', 'clshow': '!hidden', 'colimit': 'max', 'iiprop': 'url|size|mime|extmetadata', 'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl|ImageDescription|DateTimeOriginal|GPSLatitude|GPSLongitude', 'iiurlwidth': '500'}
    files, tree = {}, {}
    def keep(p, why):
        i = (p.get('imageinfo') or [None])[0]
        if not i or not i.get('thumburl') or not re.match(r'image/(jpeg|png|webp|tiff)', i.get('mime', '')): return
        x = i.get('extmetadata') or {}; v = lambda n: plain((x.get(n) or {}).get('value')); co = (p.get('coordinates') or [{}])[0]
        r = files.setdefault(p['title'], {'title': p['title'], 'src': i['thumburl'], 'page': i['descriptionurl'], 'by': v('Artist')[:120], 'lic': v('LicenseShortName'), 'licUrl': v('LicenseUrl'), 'desc': v('ImageDescription')[:400], 'date': v('DateTimeOriginal')[:20],
            'lat': co.get('lat') or v('GPSLatitude') or None, 'lon': co.get('lon') or v('GPSLongitude') or None, 'ow': i['width'], 'oh': i['height'], 'cats': [c['title'][9:] for c in p.get('categories', [])], 'why': []})
        if why not in r['why']: r['why'].append(why)
    def query(extra, why, most=3):
        cont, n = {}, 0
        while n < most:
            b = get(API, urllib.parse.urlencode({**PROPS, **extra, **cont}).encode())
            if not b: return
            j = json.loads(b)
            for p in (j.get('query') or {}).get('pages', []): keep(p, why)
            if 'continue' not in j: return
            cont = j['continue']; n += 1
    def subcats(c, depth):
        if c in tree or depth < 0: return
        b = get(API, urllib.parse.urlencode({'action': 'query', 'format': 'json', 'formatversion': '2', 'list': 'categorymembers', 'cmtitle': 'Category:' + c, 'cmtype': 'subcat', 'cmlimit': '200'}).encode())
        s = [m['title'][9:] for m in (json.loads(b).get('query') or {}).get('categorymembers', [])] if b else []
        tree[c] = s
        for x in s: subcats(x, depth - 1)
    W = json.load(open(os.path.join(HERE, 'want2.json'), encoding='utf8'))
    for k, l in W['words'].items():
        for w in l: query({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': 'filetype:bitmap ' + w, 'gsrlimit': '14'}, k + ': ' + w, 1)
    for k, (la, lo, r) in W['near'].items(): query({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': f'filetype:bitmap nearcoord:{r}m,{la},{lo}', 'gsrlimit': '50'}, k + ': ici', 1)
    for t in W['titles']: query({'titles': t}, 'titre', 1)
    LOG.append('%ds %d fichiers' % (time.time() - T0, len(files)))
    good = re.compile(r'mosai|mozai|мозаи|mural|panou|панно|mosaï', re.I)
    pick = list(files.values())
    LOG.append('%d avec mosaique' % len(pick)); END = max(END, time.time() + 50)
    def dl(a):
        n, f = a; b = get(re.sub(r'/500px-', '/330px-', f['src'])); f['file'] = None
        if b and len(b) > 1500: f['file'] = 'x%03d.jpg' % n; open(os.path.join(OUT, f['file']), 'wb').write(b)
    with ThreadPoolExecutor(3) as ex: list(ex.map(dl, enumerate(pick[:620])))
    save('files4.json', list(files.values()))
if STEP == 'open':
    W = json.load(open(os.path.join(HERE, 'open.json'), encoding='utf8')); out = []
    for q in W:
        b = get('https://api.openverse.org/v1/images/?' + urllib.parse.urlencode({'q': q, 'page_size': 14, 'license': 'by,by-sa,by-nc,by-nc-sa,cc0,pdm'}), tries=1)
        if not b: LOG.append('rien : ' + q); break
        j = json.loads(b); LOG.append('%s : %s' % (q, j.get('result_count')))
        for r in j.get('results') or []:
            if r['foreign_landing_url'] in {x['page'] for x in out}: continue
            lic = {'cc0': 'CC0', 'pdm': 'Public domain'}.get(r['license']) or 'CC ' + r['license'].upper() + ' ' + (r.get('license_version') or '')
            out.append({'q': q, 'title': 'File:' + (r.get('title') or ''), 'src': r['url'], 'page': r['foreign_landing_url'], 'by': r.get('creator') or '', 'lic': lic, 'licUrl': r.get('license_url') or '', 'desc': ' '.join(t['name'] for t in (r.get('tags') or [])[:14])[:240], 'date': '', 'ow': r.get('width') or 0, 'oh': r.get('height') or 0, 'from': r.get('source'), 'lat': None, 'lon': None})
        time.sleep(1.2)
    END = max(END, time.time() + 60)
    def dl(a):
        n, f = a; b = get(f['src'], tries=2); f['file'] = None
        if b and 1500 < len(b) < 9e6: f['file'] = 'w%03d.jpg' % n; open(os.path.join(OUT, f['file']), 'wb').write(b)
    with ThreadPoolExecutor(3) as ex: list(ex.map(dl, enumerate(out)))
    save('files3.json', out)
open(os.path.join(OUT, 'log.txt'), 'a', encoding='utf8').write('== ' + STEP + '\n' + '\n'.join(LOG) + '\n%ds\n' % (time.time() - T0))
