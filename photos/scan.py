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
    parts = []
    for b in BOX.values():
        bb = ','.join(map(str, b))
        parts += [f'nwr["artwork_type"="mosaic"]({bb});', f'nwr["material"~"mosaic"]({bb});', f'nwr["name"~"ozaic|osaic|озаик|озаїк"]({bb});', f'nwr["description"~"ozaic|osaic|озаик"]({bb});', f'nwr["surface"="mosaic"]({bb});', f'nwr["tourism"="artwork"]["artwork_type"!="statue"]({bb});']
    q = '[out:json][timeout:120];(' + ''.join(parts) + ');out center tags;'
    for host in ('https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://overpass.private.coffee/api/interpreter'):
        b = get(host, urllib.parse.urlencode({'data': q}).encode(), tries=2)
        if b: save('osm.json', json.loads(b)); LOG.append(host + ' ok'); break
    sp = 'SELECT ?i ?iLabel ?c ?img ?adr WHERE { VALUES ?city { wd:Q21197 wd:Q19660 } ?i wdt:P31/wdt:P279* wd:Q133067 ; wdt:P131* ?city . OPTIONAL { ?i wdt:P625 ?c } OPTIONAL { ?i wdt:P18 ?img } OPTIONAL { ?i wdt:P6375 ?adr } SERVICE wikibase:label { bd:serviceParam wikibase:language "ro,en,ru" } }'
    b = get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(sp))
    if b: save('wikidata.json', [{k: v['value'] for k, v in r.items()} for r in json.loads(b)['results']['bindings']])
    geo = {}
    for a in json.load(open(os.path.join(HERE, 'addresses.json'), encoding='utf8')):
        b = get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode({'q': a, 'format': 'jsonv2', 'limit': 3, 'addressdetails': 0, 'extratags': 1}))
        geo[a] = [{k: r.get(k) for k in ('lat', 'lon', 'display_name', 'category', 'type', 'osm_type', 'osm_id')} for r in json.loads(b)] if b else None
        time.sleep(1.1)
    save('geocode.json', geo)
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
    for c in ('Mosaics in Chișinău', 'Mosaics in Chisinau', 'Mosaics in Moldova', 'Soviet mosaics in Moldova', 'Mosaics in Bucharest', 'Mosaics in Bucharest by location', 'Soviet mosaics in Chișinău', 'Monumental art in Moldova', 'Socialist realist mosaics in Romania', 'Communist mosaics in Romania'): subcats(c, 2)
    for c in list(tree): query({'generator': 'categorymembers', 'gcmtitle': 'Category:' + c, 'gcmtype': 'file', 'gcmlimit': '100'}, 'cat ' + c)
    S = {'chi': ['mosaic Chișinău', 'mosaic Chisinau', 'mozaic Chișinău', 'мозаика Кишинёв', 'мозаика Кишинев', 'Soviet mosaic Moldova', 'Aurel David mozaic', 'Mihail Burea mozaic', 'Mosaik Chișinău', 'mosaïque Chișinău', 'mural Chișinău Soviet', 'Uniunea Scriitorilor Chișinău', 'Centrul Iurie Gagarin Chișinău', 'Moldtelecom Tighina Chișinău', 'Valea Morilor colonnade', 'Gara Chișinău mozaic', 'Gara Auto Chișinău interior', 'Termocom Chișinău', 'Strugurași motel Chișinău'],
         'buc': ['mosaic București', 'mosaic Bucharest', 'mozaic București', 'mozaic Bucuresti', 'Mosaik Bukarest', 'mosaïque Bucarest', 'communist mosaic Bucharest', 'Fântâna Miorița', 'Fântâna Zodiac', 'mozaic comunist', 'Cinema Favorit București', 'socialist realism mosaic Romania', 'mozaic metrou București', 'Politehnica București mozaic', 'mozaic școală București', 'Institutul de Matematică București', 'Casa Studenților Grigore Preoteasa', 'Muzeul Militar mozaic', 'Mausoleul Carol mozaic', 'Sala Radio mozaic', 'Teatrul Național București mozaic', 'Fântâni Bulevardul Unirii mozaic']}
    near = {'chi': '47.02,28.84', 'buc': '44.435,26.10'}
    for k, l in S.items():
        for w in l: query({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': 'filetype:bitmap ' + w, 'gsrlimit': '40'}, k + ' ' + w, 1)
        for w in ('mosaic', 'mozaic', 'мозаика', 'mosaik', 'mosaics', 'mosaïque'): query({'generator': 'search', 'gsrnamespace': '6', 'gsrsearch': f'filetype:bitmap nearcoord:14km,{near[k]} {w}', 'gsrlimit': '100'}, k + ' near ' + w, 2)
    save('tree.json', tree); LOG.append('%ds %d fichiers' % (time.time() - T0, len(files)))
    good = re.compile(r'mosai|mozai|мозаи|mural|panou|панно|mosaï', re.I)
    pick = [f for f in files.values() if good.search(' '.join([f['title'], f['desc'], *f['cats']])) or any(w.startswith('cat ') for w in f['why'])]
    LOG.append('%d avec mosaique' % len(pick)); END = max(END, time.time() + 50)
    def dl(a):
        n, f = a; b = get(re.sub(r'/500px-', '/330px-', f['src'])); f['file'] = None
        if b and len(b) > 1500: f['file'] = 't%03d.jpg' % n; open(os.path.join(OUT, f['file']), 'wb').write(b)
    with ThreadPoolExecutor(3) as ex: list(ex.map(dl, enumerate(pick[:420])))
    save('files.json', list(files.values()))
open(os.path.join(OUT, 'log.txt'), 'a', encoding='utf8').write('== ' + STEP + '\n' + '\n'.join(LOG) + '\n%ds\n' % (time.time() - T0))
