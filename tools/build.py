#!/usr/bin/env python3
"""Costruisce il sito statico puzzlevictim.com nella cartella site/ (quella che pubblica Cloudflare Pages).

Uso (dalla cartella del repository):
  python3 tools/build.py                     pubblica i casi fino a domani (data UTC): l'uso normale
  python3 tools/build.py --fino 2026-12-31   prove: pubblica fino a quella data
  python3 tools/build.py --scorta 7          dopo la costruzione esce con errore se restano meno di 7 casi
                                             pronti oltre quelli pubblicati (serve alla pubblicazione automatica)

Perché "fino a domani UTC": a mezzanotte di Kiribati (UTC+14) è già domani, e la pagina deve avere il caso pronto.
Chi è ancora a oggi non lo vede: app.js mostra il caso della data locale del visitatore e blocca quelli futuri
("opens at midnight, your time"). La pubblicazione automatica gira ogni mattina alle 04:17 UTC.

Legge: data/cases/*.json (da tools/casi.py), data/zero.json (Caso Zero del libro), src/ (stile, script, font, immagini).
Scrive: site/ da zero a ogni giro (pagine, puzzles/*.json, sitemap.xml, robots.txt, _headers, _redirects, ...).
Solo libreria standard di Python.
"""
import argparse
import base64
import datetime
import glob
import hashlib
import html
import json
import os
import shutil
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
SRC = os.path.join(RADICE, 'src')
DATI = os.path.join(RADICE, 'data')
OUT = os.path.join(RADICE, 'site')

DOMINIO = 'https://puzzlevictim.com'
ANNO = 2026
TIKTOK = 'https://www.tiktok.com/@puzzle.victim'
INSTAGRAM = 'https://www.instagram.com/puzzle_victim/'
EMAIL = 'hello@puzzlevictim.com'
# US: Amazon Attribution "Mini sito – caso del giorno – US" (27/11/2026). Uguale a STORES in src/app.js.
STORES = [
    ('us', 'Amazon.com', 'US', 'https://www.amazon.com/dp/B0HNH7VDLL?maas=maas_adg_709D73D773F7E4614F29F5258C37FB84_afap_abs&ref_=aa_maas&tag=maas'),
    ('uk', 'Amazon.co.uk', 'UK', 'https://www.amazon.co.uk/dp/B0HNH7VDLL'),
    ('nl', 'Amazon.nl', 'NL', 'https://www.amazon.nl/dp/B0HNH7VDLL'),
    ('be', 'Amazon.com.be', 'BE', 'https://www.amazon.com.be/dp/B0HNH7VDLL'),
]
HOWTO = {'easy': 'across, down and diagonally', 'medium': 'across, down, diagonally and backwards',
         'hard': 'in all eight directions, also backwards', 'zero': 'across, down and diagonally'}

e = html.escape


# ---------------------------------------------------------------- dati

def carica_casi():
    casi = []
    for f in sorted(glob.glob(os.path.join(DATI, 'cases', '*.json'))):
        c = json.load(open(f, encoding='utf-8'))
        if c['date'] != os.path.basename(f)[:-5]:
            raise SystemExit(f'{f}: la data nel file non corrisponde al nome')
        casi.append(c)
    return casi


def segreto(d):
    """La soluzione viaggia in base64: non è una protezione, evita solo di leggerla per sbaglio nel sorgente."""
    return base64.b64encode(json.dumps(d, ensure_ascii=False).encode('utf-8')).decode('ascii')


def capitolo_pubblico(ch):
    parole = []
    for w in ch['words']:
        if w.get('missing') or w.get('m'):
            parole.append({'w': w['w'], 'k': w['k'], 'm': 1})
        else:
            parole.append({'w': w['w'], 'k': w['k'], 'r': w['r'], 'c': w['c'], 'd': w['d']})
    return {'id': ch['id'], 'label': ch['label'], 'size': ch['size'], 'place': ch['place'],
            'howto': HOWTO[ch['id']], 'grid': ch['grid'], 'words': parole, 'missing': ch['missing'],
            'message': ch['message'], 'leftover': ch['leftover']}


def pubblico(c):
    return {'date': c['date'], 'number': c['number'], 'theme': c['theme'], 'title': c['title'], 'story': c['story'],
            'suspects': c['suspects'], 'chapters': [capitolo_pubblico(ch) for ch in c['chapters']],
            'x': segreto({'culprit': c['culprit'], 'ending': c['ending']})}


def zero_pubblico(z):
    return {'title': z['title'], 'when': z['when'], 'story': z['story'], 'suspects': z['suspects'],
            'chapters': [capitolo_pubblico(ch) for ch in z['chapters']],
            'x': segreto({'culprit': z['culprit'], 'ending': z['ending']})}


def voce(c):
    return {'date': c['date'], 'number': c['number'], 'title': c['title'], 'theme': c['theme']}


def data(iso):
    return datetime.date.fromisoformat(iso)


def data_breve(iso):
    d = data(iso)
    return f'{d:%a}, {d:%b} {d.day}'


def data_lunga(iso):
    d = data(iso)
    return f'{d:%A}, {d:%B} {d.day}, {d.year}'


def taglia(testo, n):
    if len(testo) <= n:
        return testo
    t = testo[:n].rsplit(' ', 1)[0].rstrip(',;:')
    return t + '…'


def json_in_html(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/').replace('<!--', '<\\!--')


# ---------------------------------------------------------------- pezzi di pagina

def impronta(percorso):
    return hashlib.sha256(open(percorso, 'rb').read()).hexdigest()[:10]


class Sito:
    def __init__(self, casi, pubblicati, oggi, fino, zero):
        self.casi, self.pub, self.oggi, self.fino, self.zero = casi, pubblicati, oggi, fino, zero
        self.v_css = impronta(os.path.join(SRC, 'style.css'))
        self.v_js = impronta(os.path.join(SRC, 'app.js'))
        self.indice = [voce(c) for c in pubblicati]

    # ---- layout comune
    def pagina(self, percorso, titolo, descrizione, corpo, *, sezione='', og_type='website', jsonld=None, dati=None,
               og_titolo=None, robots=None):
        url = DOMINIO + percorso
        ld = ''
        if jsonld:
            ld = '\n<script type="application/ld+json">' + json_in_html(jsonld) + '</script>'
        dati_html = ''
        if dati is not None:
            dati_html = '\n<script type="application/json" id="pv-data">' + json_in_html(dati) + '</script>'
        rob = f'\n<meta name="robots" content="{robots}">' if robots else ''
        canon = '' if robots else f'\n<link rel="canonical" href="{url}">'
        og_url = '' if robots else f'\n<meta property="og:url" content="{url}">'
        cur = lambda s: ' aria-current="page"' if s == sezione else ''  # noqa: E731
        return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(titolo)}</title>
<meta name="description" content="{e(descrizione)}">{rob}{canon}
<meta name="theme-color" content="#FFF200">
<link rel="preload" href="/fonts/atkinson-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/anton-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css?v={self.v_css}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/img/icon-192.png" type="image/png" sizes="192x192">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Puzzle Victim">
<meta property="og:title" content="{e(og_titolo or titolo)}">
<meta property="og:description" content="{e(descrizione)}">{og_url}
<meta property="og:image" content="{DOMINIO}/img/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Puzzle Victim: a new murder every day. A free murder mystery word search.">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary_large_image">{ld}
<script src="/assets/app.js?v={self.v_js}" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="band">
  <div class="wrap">
    <a class="logo" href="/" aria-label="Puzzle Victim, today's case"><img src="/img/logo.png" alt="Puzzle Victim" width="77" height="44"></a>
    <div class="tag">Daily mystery<small>A new murder every day</small></div>
    <nav class="topnav" aria-label="Site">
      <a href="/"{cur('today')}>Today</a>
      <a href="/cases/"{cur('cases')}>All cases</a>
      <a href="/book/"{cur('book')}>The book</a>
    </nav>
  </div>
</header>
<main id="main">
{corpo}
</main>
<footer>
  <div class="wrap">
    <nav class="footnav" aria-label="Footer">
      <a href="/">Today's case</a><a href="/cases/">All cases</a><a href="/book/">The book</a><a href="/privacy/">Privacy</a>
      <a href="{TIKTOK}" rel="noopener">TikTok</a><a href="{INSTAGRAM}" rel="noopener">Instagram</a>
    </nav>
    <span>A new case every day at midnight, your time. Your progress is saved on this device only: no sign-up, no cookies.</span>
    <span>© {ANNO} Puzzle Victim · Puzzles Ink. Puzzle Victim is a series of murder mystery word search books by Nora Eicher.</span>
  </div>
</footer>{dati_html}
</body>
</html>
'''

    def book_card(self):
        us = STORES[0]
        altri = ' · '.join(f'<a href="{e(u)}" target="_blank" rel="noopener">{s}</a>' for _, _, s, u in STORES[1:])
        return f'''<div class="card"><div class="book">
      <a href="/book/"><img src="/img/cover.jpg" alt="Cover of No One by That Name" width="96" height="144" loading="lazy"></a>
      <div>
        <p class="series">Puzzle Victim · Book 1</p>
        <h2>No One by That Name</h2>
        <p>120 cases like this one, 12 murders, one long mystery. Find the words, eliminate the suspects, name the killer.</p>
        <a class="btn pink" href="{e(us[3])}" target="_blank" rel="noopener" data-store-main>Get it on {us[1]}</a>
        <p class="stores">Other stores: {altri} · <a href="/book/">About the book</a></p>
      </div></div></div>'''

    # ---- versione statica del gioco: la vede chi non ha JavaScript (e i motori di ricerca); app.js la sostituisce
    def gioco_statico(self, c, modo, nav=None):
        ch = c['chapters'][0]
        n = ch['size']
        piazzate = [w for w in ch['words'] if not w.get('m')]
        if modo == 'zero':
            testa = (f'<section class="casehead"><p class="eyebrow">From the book · {e(c["when"])}</p>'
                     f'<h2 class="title">{e(c["title"])}</h2>' + ''.join(f'<p>{e(p)}</p>' for p in c['story']) + '</section>')
            tabs = ''
        else:
            prev, nxt = nav
            off = ' aria-disabled="true"'
            frecce = (f'<a class="iconbtn" href="{"/case/" + prev + "/" if prev else "#"}" aria-label="Previous case"'
                      f'{"" if prev else off}>‹</a>'
                      f'<span class="when">Daily #{c["number"]} · {e(data_breve(c["date"]))}</span>'
                      f'<a class="iconbtn" href="{"/case/" + nxt + "/" if nxt else "#"}" aria-label="Next case"'
                      f'{"" if nxt else off}>›</a>')
            if modo == 'today':
                h = (f'<h1 class="eyebrow">Today\'s murder mystery word search · {e(c["theme"])}</h1>'
                     f'<h2 class="title">{e(c["title"])}</h2>')
            else:
                h = (f'<p class="eyebrow">Murder mystery word search · {e(c["theme"])}</p>'
                     f'<h1 class="title">{e(c["title"])}</h1>')
            testa = (f'<nav class="daynav" aria-label="Choose a day">{frecce}<a class="all" href="/cases/">All cases</a></nav>'
                     f'<section class="casehead">{h}<p>{e(c["story"])}</p></section>')
            sel = ' aria-selected="true"'
            tabs = '<div class="tabs">' + ''.join(
                f'<span class="tab"{sel if k == 0 else ""}><b>{k + 1}. {e(x["label"])}</b>'
                f'<span>{e(x["place"])} · {x["size"]}×{x["size"]}</span></span>' for k, x in enumerate(c['chapters'])) + '</div>'
        celle = ''.join(f'<span class="cell">{e(lettera)}</span>' for riga in ch['grid'] for lettera in riga)
        parole = ''.join(f'<li><span class="wt">{e(w["w"])}</span></li>' for w in ch['words'])
        def sospetto(p):
            ruolo = f'<span>{e(p["role"])}</span>' if p.get('role') else ''
            return f'<li><span class="static"><b>{e(p["name"])}</b>{ruolo}</span></li>'
        sospetti = ''.join(sospetto(p) for p in c['suspects'])
        return f'''{testa}
{tabs}
<noscript><p class="nojs">This puzzle needs JavaScript to mark the words. Turn it on and reload the page to play.</p></noscript>
<p class="howto">Drag across a word, or tap its first letter and then its last. Words run {e(HOWTO[ch["id"]])}.</p>
<div class="main">
  <div class="boardbox">
    <div class="board" style="--n:{n}"><div class="cells" style="grid-template-columns:repeat({n},1fr);grid-template-rows:repeat({n},1fr)" aria-hidden="true">{celle}</div></div>
    <div class="bar"><span class="clock">0:00</span><span class="count">0 of {len(piazzate)} found</span></div>
  </div>
  <div class="side">
    <div class="card"><p class="eyebrow">{e(ch["place"])} · find {len(piazzate)} words</p><ul class="words">{parole}</ul>
      <p class="small" style="margin-top:10px">One more word on this list is not in the grid.</p></div>
    <div class="card"><p class="eyebrow">Suspects</p><ul class="suspects">{sospetti}</ul></div>
    {'' if modo == 'zero' else self.book_card()}
  </div>
</div>'''

    def vicini(self, iso):
        date = [v['date'] for v in self.indice]
        i = date.index(iso)
        return (date[i - 1] if i > 0 else None), (date[i + 1] if i + 1 < len(date) else None)

    # ---- home
    def home(self):
        rif = [c for c in self.pub if c['date'] <= self.oggi.isoformat()]
        rif = rif[-1] if rif else self.pub[0]
        dintorni = {}
        for c in self.pub:
            if abs((data(c['date']) - self.oggi).days) <= 1:
                dintorni[c['date']] = pubblico(c)
        recenti = [c for c in self.pub if c['date'] <= self.oggi.isoformat()][-7:][::-1]
        lista = ''.join(f'<li><a href="/case/{c["date"]}/">#{c["number"]} {e(c["title"])}</a> <span>· {e(data_breve(c["date"]))} · {e(c["theme"])}</span></li>'
                        for c in recenti)
        corpo = f'''<div class="wrap">
<div id="app" data-mode="today">
{self.gioco_statico(rif, 'today', self.vicini(rif['date']))}
</div>
</div>
<section class="about" aria-labelledby="about-title"><div class="wrap"><div class="prose">
<h2 id="about-title">A murder mystery word search, every day</h2>
<p>Puzzle Victim Daily is a free word search with a crime inside it. Every day at midnight there's a new cozy murder: a victim, eight suspects and three word searches that get harder as you go, from an easy 8×8 grid to a hard 10×10.</p>
<p>Each grid hides one twist. One word on the list isn't in the grid at all: it's the piece of the story that went missing. And the letters you don't use, read row by row, spell out what a witness remembers about the killer's name. Three chapters, three clues, eight names. Cross out the suspects until only one is left, and you've solved the case.</p>
<h3>How to play</h3>
<ol>
<li><b>Find the words.</b> Drag across a word in the grid, or tap its first letter and then its last.</li>
<li><b>Spot the missing word.</b> One word on each list isn't in the grid. It's part of the story.</li>
<li><b>Read the leftover letters.</b> Row by row, they spell a clue about the culprit's name.</li>
<li><b>Name the killer.</b> Cross out the suspects the clues rule out until one name is left.</li>
</ol>
<h3>Recent cases</h3>
<ul class="recent">{lista}</ul>
<p><a href="/cases/">See all cases</a></p>
<h3>Questions</h3>
<dl>
<dt>Is it free?</dt><dd>Yes. Every daily case is free to play, with no sign-up and no ads.</dd>
<dt>When does the new case come out?</dt><dd>At midnight, your time. Missed a day? Every past case stays in <a href="/cases/">the archive</a>.</dd>
<dt>Where is my progress saved?</dt><dd>In your browser, on this device only. Nothing is sent anywhere, so there's nothing to log in to.</dd>
<dt>I'm stuck. Can I get help?</dt><dd>Use the Hint button: it flashes the first letter of a word you haven't found yet, and adds 15 seconds to your time.</dd>
<dt>Is there more?</dt><dd>Yes: <a href="/book/">No One by That Name</a>, the first Puzzle Victim book, has 120 cases like these and a mystery that runs through the whole year.</dd>
</dl>
</div></div></section>'''
        jsonld = {'@context': 'https://schema.org', '@graph': [
            {'@type': 'WebSite', '@id': DOMINIO + '/#website', 'url': DOMINIO + '/', 'name': 'Puzzle Victim',
             'alternateName': 'Puzzle Victim Daily', 'inLanguage': 'en',
             'description': 'A free murder mystery word search every day.', 'publisher': {'@id': DOMINIO + '/#org'}},
            {'@type': 'Organization', '@id': DOMINIO + '/#org', 'name': 'Puzzle Victim', 'url': DOMINIO + '/',
             'logo': DOMINIO + '/img/icon-512.png', 'sameAs': [TIKTOK, INSTAGRAM]},
        ]}
        dati = {'mode': 'today', 'index': self.indice, 'cases': dintorni}
        return self.pagina('/', 'Puzzle Victim: free daily murder mystery word search',
                           'A new cozy murder every day. Solve three word searches, read the clue in the leftover letters '
                           'and cross out suspects until one name is left. Free, no sign-up.',
                           corpo, sezione='today', jsonld=jsonld, dati=dati,
                           og_titolo='Puzzle Victim: a new murder every day')

    # ---- pagina di un caso
    def caso(self, c):
        prev, nxt = self.vicini(c['date'])
        corpo = f'''<div class="wrap">
<div id="app" data-mode="day">
{self.gioco_statico(c, 'day', (prev, nxt))}
</div>
</div>'''
        titolo = f'{c["title"]}: murder mystery word search #{c["number"]} | Puzzle Victim'
        if len(titolo) > 65:  # Google taglia i titoli lunghi: meglio perdere il marchio che le parole chiave
            titolo = f'{c["title"]}: murder mystery word search #{c["number"]}'
        coda = f' Find the words, read the clues, name the killer. Free daily case #{c["number"]}.'
        descr = taglia(c['story'], 158 - len(coda)) + coda
        jsonld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Puzzle Victim', 'item': DOMINIO + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': 'All cases', 'item': DOMINIO + '/cases/'},
            {'@type': 'ListItem', 'position': 3, 'name': f'#{c["number"]} {c["title"]}', 'item': f'{DOMINIO}/case/{c["date"]}/'},
        ]}
        dati = {'mode': 'day', 'index': self.indice, 'case': pubblico(c)}
        return self.pagina(f'/case/{c["date"]}/', titolo, descr, corpo, sezione='cases', og_type='article',
                           jsonld=jsonld, dati=dati, og_titolo=f'Daily #{c["number"]}: {c["title"]}')

    # ---- archivio
    def archivio(self):
        mesi = {}
        for c in reversed(self.pub):
            d = data(c['date'])
            mesi.setdefault(f'{d:%B} {d.year}', []).append(c)
        blocchi = []
        i = 0
        for mese, casi in mesi.items():
            righe = []
            for c in casi:
                righe.append(f'<li data-date="{c["date"]}" style="--i:{min(i, 10)}"><a href="/case/{c["date"]}/">'
                             f'<span class="num">#{c["number"]}</span><span><span class="t">{e(c["title"])}</span>'
                             f'<span class="m">{e(data_breve(c["date"]))} · {e(c["theme"])}</span></span>'
                             f'<span class="s" data-status>Play</span></a></li>')
                i += 1
            blocchi.append(f'<h2 class="eyebrow">{e(mese)}</h2>\n<ul class="days" data-archive>{"".join(righe)}</ul>')
        corpo = f'''<div class="wrap"><section class="archive">
<div class="daynav"><a class="btn" href="/">‹ Today's case</a></div>
<h1 class="pagetitle">All cases</h1>
<p class="small">Every daily murder mystery so far, newest first. Pick any day and play: your progress is kept on this device.</p>
{chr(10).join(blocchi)}
</section></div>'''
        jsonld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Puzzle Victim', 'item': DOMINIO + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': 'All cases', 'item': DOMINIO + '/cases/'},
        ]}
        return self.pagina('/cases/', 'All cases: daily murder mystery word searches | Puzzle Victim',
                           'Every Puzzle Victim daily case so far: cozy murders hidden in free word searches. '
                           'Pick any day and play, no sign-up needed.', corpo, sezione='cases', jsonld=jsonld)

    # ---- libro + Caso Zero
    def libro(self):
        us = STORES[0]
        altri = ' · '.join(f'<a href="{e(u)}" target="_blank" rel="noopener">{s}</a>' for _, _, s, u in STORES[1:])
        corpo = f'''<div class="wrap page">
<section class="bookhero">
  <img src="/img/cover.jpg" alt="Cover of No One by That Name, Puzzle Victim book 1" width="260" height="390">
  <div>
    <p class="series">Puzzle Victim · Book 1 · by Nora Eicher</p>
    <h1 class="pagetitle">No One by That Name</h1>
    <p class="pitch">Every grid is a clue. Every clue takes a name off the list. Skip one and the killer walks.</p>
    <p>A cozy murder mystery you solve with a pencil, one word search at a time. There are 120 whodunit cases, and none of them is filler: every grid hides something a witness remembers, and what the witness remembers decides who stays on the suspect list.</p>
    <div class="row"><a class="btn pink" href="{e(us[3])}" target="_blank" rel="noopener" data-store-main>Get it on {us[1]}</a><a class="btn" href="#case-zero">Try Case Zero free</a></div>
    <p class="stores" data-store-others>Other stores: {altri}</p>
  </div>
</section>
<div class="prose">
<p class="quote"><b>Flambeau, Indiana, 1987. A party every month. A death at every party.</b></p>
<p>The town is turning a hundred, and the Centennial committee has planned a party for every month of the year: a tasting at the Grange, a sweetheart dance at the Armory, corned beef at the Elks. At every one of them, somebody dies. And in every guest book there is one name that doesn't match a single guest.</p>
<p>Sheriff Horn has his deputy's lists. You get the word searches. Twelve parties make twelve case files, and put together, the whole year starts to point in one direction.</p>
<h2>How it works</h2>
<ol>
<li><b>Find the words.</b> Every case is a word search, one clear grid per page.</li>
<li><b>Read what is left.</b> The letters you didn't use tell you what the witness remembered.</li>
<li><b>Eliminate the suspects.</b> Each file comes with its own guest list. Every clue takes names off it.</li>
<li><b>Name the killer.</b> Keep going until one name is left.</li>
</ol>
<h2>What's inside</h2>
<ul>
<li><b>120 cozy mystery word searches</b>, one clear grid per page</li>
<li><b>12 case files</b>, one for every party of the Centennial year</li>
<li><b>A suspect list in every file</b>, so you always know how many names are left</li>
<li><b>It gets harder:</b> gentle in January, tricky by December, across 10 levels</li>
<li><b>3 bonus puzzles</b>, a final case and an epilogue that tie the whole year together</li>
<li><b>All solutions</b> at the back. Everything you need is printed in the book: no website or app needed.</li>
</ul>
<p>For word search fans who want a reason to keep going, and for cozy mystery readers. A gift for mystery lovers, puzzle fans and armchair detectives: for the holidays, a birthday or a Secret Santa.</p>
</div>
<section class="zero-sec" id="case-zero" aria-labelledby="zero-title">
<h2 class="pagetitle" id="zero-title" style="margin-top:22px">Try Case Zero</h2>
<p class="lead">The book opens with a practice case. Here it is, free: one grid, twelve names, one clue. Nobody gets hurt in this one.</p>
<div id="app" data-mode="zero">
{self.gioco_statico(self.zero, 'zero')}
</div>
</section>
</div>'''
        jsonld = {'@context': 'https://schema.org', '@type': 'Book', '@id': DOMINIO + '/book/#book',
                  'name': 'No One by That Name', 'url': DOMINIO + '/book/', 'image': DOMINIO + '/img/cover.jpg',
                  'author': {'@type': 'Person', 'name': 'Nora Eicher'},
                  'publisher': {'@type': 'Organization', 'name': 'Puzzles Ink'},
                  'isPartOf': {'@type': 'BookSeries', 'name': 'Puzzle Victim'},
                  'bookFormat': 'https://schema.org/Paperback', 'inLanguage': 'en', 'genre': ['Puzzles', 'Cozy mystery'],
                  'description': 'A cozy murder mystery word search book: 120 whodunit cases where every grid is a clue '
                                 'and every clue takes a name off the suspect list.',
                  'sameAs': 'https://www.amazon.com/dp/B0HNH7VDLL'}
        dati = {'mode': 'zero', 'case': zero_pubblico(self.zero)}
        return self.pagina('/book/', 'No One by That Name: a murder mystery word search book | Puzzle Victim',
                           '120 cozy murder mystery word searches in one book. Every grid is a clue, every clue takes a '
                           'name off the list. Play Case Zero free, then get the paperback.',
                           corpo, sezione='book', og_type='book', jsonld=jsonld, dati=dati,
                           og_titolo='No One by That Name · Puzzle Victim book 1')

    def privacy(self):
        corpo = f'''<div class="wrap page"><div class="prose">
<h1 class="pagetitle">Privacy</h1>
<p class="small">Last updated: November 28, 2026</p>
<p>Puzzle Victim is a free puzzle website. It was built to know as little about you as possible.</p>
<h2>What stays on your device</h2>
<p>Your progress (the words you found, your time, the suspects you crossed out) and whether you opened “How to solve it” are saved in your browser's local storage, on this device only. They are never sent to us. To delete them, clear this site's data in your browser settings.</p>
<h2>No cookies, no accounts, no ads</h2>
<p>This site doesn't set cookies. There is no sign-up, no advertising and no tracking pixel. The fonts are served from this site, not from a third party.</p>
<h2>Visit statistics</h2>
<p>We count visits with Cloudflare Web Analytics, which doesn't use cookies, doesn't fingerprint your device and doesn't follow you across other websites. It tells us things like how many people opened a page and from which country. See <a href="https://www.cloudflare.com/web-analytics/" rel="noopener">Cloudflare Web Analytics</a>.</p>
<h2>Hosting</h2>
<p>The site runs on Cloudflare Pages. Like any web server, Cloudflare processes your IP address to deliver the pages and protect the site from attacks. See <a href="https://www.cloudflare.com/privacypolicy/" rel="noopener">Cloudflare's privacy policy</a>.</p>
<h2>Links to Amazon</h2>
<p>The buttons to get the book take you to Amazon. What happens there is covered by Amazon's own privacy notice. We only see aggregated numbers about how many visitors clicked through and bought (Amazon Attribution), never who you are.</p>
<h2>Contact</h2>
<p>Questions about this page: <a href="mailto:{EMAIL}">{EMAIL}</a></p>
</div></div>'''
        return self.pagina('/privacy/', 'Privacy | Puzzle Victim',
                           'What Puzzle Victim stores (only your progress, in your own browser) and what it doesn\'t: no cookies, '
                           'no accounts, no ads.', corpo)

    def non_trovata(self):
        corpo = '''<div class="wrap page"><div class="prose">
<p class="eyebrow">Error 404</p>
<h1 class="big404">No page by that name.</h1>
<p>The page you were looking for isn't here. It may have been mistyped, or it was never on the list.</p>
<p class="row" style="display:flex;flex-wrap:wrap;gap:10px"><a class="btn solid" href="/">Play today's case</a><a class="btn" href="/cases/">All cases</a></p>
</div></div>'''
        return self.pagina('/404.html', 'No page by that name | Puzzle Victim',
                           'This page is not on the list. Play today\'s free murder mystery word search, or pick a case '
                           'from the archive.', corpo,
                           robots='noindex')


# ---------------------------------------------------------------- file di servizio

def headers():
    csp = ("default-src 'self'; script-src 'self' https://static.cloudflareinsights.com; "
           "connect-src 'self' https://cloudflareinsights.com; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
           "font-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
    return f'''/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
  X-Frame-Options: DENY
  Strict-Transport-Security: max-age=31536000
  Content-Security-Policy: {csp}

/assets/*
  Cache-Control: public, max-age=31536000, immutable

/fonts/*
  Cache-Control: public, max-age=31536000, immutable

/img/*
  Cache-Control: public, max-age=604800

/puzzles/*
  Cache-Control: public, max-age=300
  X-Robots-Tag: noindex

https://:project.pages.dev/*
  X-Robots-Tag: noindex

https://:version.:project.pages.dev/*
  X-Robots-Tag: noindex
'''


REDIRECTS = '''/archive /cases/ 301
/archive/ /cases/ 301
/case /cases/ 301
/case/ /cases/ 301
/today / 302
/zero /book/#case-zero 301
/case-zero /book/#case-zero 301
'''


def sitemap(pub, oggi):
    righe = [(DOMINIO + '/', oggi.isoformat()), (DOMINIO + '/cases/', oggi.isoformat()), (DOMINIO + '/book/', None),
             (DOMINIO + '/privacy/', None)]
    righe += [(f'{DOMINIO}/case/{c["date"]}/', c['date']) for c in reversed(pub) if c['date'] <= oggi.isoformat()]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url, mod in righe:
        xml.append(f'  <url><loc>{url}</loc>' + (f'<lastmod>{mod}</lastmod>' if mod else '') + '</url>')
    xml.append('</urlset>')
    return '\n'.join(xml) + '\n'


ROBOTS = f'''User-agent: *
Allow: /

Sitemap: {DOMINIO}/sitemap.xml
'''

MANIFEST = {
    'name': 'Puzzle Victim Daily', 'short_name': 'Puzzle Victim', 'description': 'A free murder mystery word search every day.',
    'start_url': '/', 'scope': '/', 'display': 'standalone', 'background_color': '#FFF200', 'theme_color': '#FFF200',
    'icons': [{'src': '/img/icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
              {'src': '/img/icon-512.png', 'sizes': '512x512', 'type': 'image/png'},
              {'src': '/img/icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}],
}


# ---------------------------------------------------------------- main

def scrivi(rel, testo):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(testo)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fino', help='pubblica i casi fino a questa data (AAAA-MM-GG), per le prove')
    ap.add_argument('--scorta', type=int, default=0, help='errore se restano meno di N casi pronti da pubblicare')
    a = ap.parse_args()

    oggi = datetime.datetime.now(datetime.timezone.utc).date()
    fino = datetime.date.fromisoformat(a.fino) if a.fino else oggi + datetime.timedelta(days=1)
    if a.fino:
        oggi = min(oggi, fino - datetime.timedelta(days=1))
    casi = carica_casi()
    pub = [c for c in casi if c['date'] <= fino.isoformat()]
    if not pub:
        raise SystemExit('nessun caso da pubblicare')
    zero = json.load(open(os.path.join(DATI, 'zero.json'), encoding='utf-8'))

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    # file statici
    for cartella in ('fonts', 'img'):
        shutil.copytree(os.path.join(SRC, cartella), os.path.join(OUT, cartella))
    os.makedirs(os.path.join(OUT, 'assets'))
    shutil.copy(os.path.join(SRC, 'style.css'), os.path.join(OUT, 'assets', 'style.css'))
    shutil.copy(os.path.join(SRC, 'app.js'), os.path.join(OUT, 'assets', 'app.js'))
    for f in glob.glob(os.path.join(SRC, 'root', '*')):
        shutil.copy(f, OUT)

    sito = Sito(casi, pub, oggi, fino, zero)
    scrivi('index.html', sito.home())
    for c in pub:
        scrivi(f'case/{c["date"]}/index.html', sito.caso(c))
        scrivi(f'puzzles/{c["date"]}.json', json.dumps(pubblico(c), ensure_ascii=False, separators=(',', ':')))
    scrivi('puzzles/index.json', json.dumps(sito.indice, ensure_ascii=False, separators=(',', ':')))
    scrivi('cases/index.html', sito.archivio())
    scrivi('book/index.html', sito.libro())
    scrivi('privacy/index.html', sito.privacy())
    scrivi('404.html', sito.non_trovata())
    scrivi('sitemap.xml', sitemap(pub, oggi))
    scrivi('robots.txt', ROBOTS)
    scrivi('_headers', headers())
    scrivi('_redirects', REDIRECTS)
    scrivi('site.webmanifest', json.dumps(MANIFEST, indent=1))

    futuri = [c for c in casi if c['date'] > fino.isoformat()]
    print(f'sito costruito: {len(pub)} casi pubblicati (fino al {fino}), ultimo #{pub[-1]["number"]} {pub[-1]["date"]}; '
          f'pronti da pubblicare: {len(futuri)}' + (f' (fino al {futuri[-1]["date"]})' if futuri else ''))
    if a.scorta and len(futuri) < a.scorta:
        print(f'ATTENZIONE: restano solo {len(futuri)} casi pronti. Scrivere i temi del mese prossimo in data/temi/ '
              f'(vedi README) prima che il sito resti senza caso nuovo.', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
