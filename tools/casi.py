"""Genera i casi di puzzlevictim.com dai temi scritti a mano (data/temi/*.json -> data/cases/AAAA-MM-GG.json).

Uso (dalla cartella del repository):
  python3 tools/casi.py --controlla              controlla tutti i temi (nomi, indizi, parole, finale), non genera
  python3 tools/casi.py                          genera i casi che mancano in data/cases
  python3 tools/casi.py 2026-12-01 2026-12-02    rigenera solo quelle date (sovrascrive)
  python3 tools/casi.py --tutti                  rigenera tutto
Esce con codice 1 se un controllo fallisce: in quel caso il caso non va pubblicato.

Un giorno = un caso in 3 capitoli (scelta del 26/11/2026):
- capitolo 1 easy    8x8   direzioni E S SE           (livello 1 del libro)
- capitolo 2 medium  9x9   + NE e W                   (livello 3 del libro)
- capitolo 3 hard   10x10  tutte e 8 le direzioni     (livello 7 del libro)
Ogni capitolo usa la meccanica del libro 1 (motore/griglia.py, copia invariata del generatore del libro): una parola
dell'elenco manca dalla griglia (un pezzo della storia, che il finale racconta), le lettere avanzate lette riga per
riga formano un indizio sul nome del colpevole. I tre indizi insieme lasciano un solo sospettato su 8; nessun indizio
e nessuna coppia di indizi basta da sola. Gli indizi li sceglie lo script (fatti sulle lettere del nome).
Griglie con le regole v10 del libro quando si può (niente parole leggibili che non sono da cercare, niente nomi dei
sospettati leggibili, poche parole sul bordo), altrimenti v9, altrimenti quelle di base.
"""
import argparse
import datetime
import glob
import itertools
import json
import os
import random
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(QUI, 'motore'))
import griglia  # noqa: E402

INIZIO = datetime.date(2026, 11, 15)  # Daily #1
CAPITOLI = [
    {'id': 'easy', 'label': 'Easy', 'size': 8, 'livello': 1, 'min': 7, 'max': 9},
    {'id': 'medium', 'label': 'Medium', 'size': 9, 'livello': 3, 'min': 9, 'max': 11},
    {'id': 'hard', 'label': 'Hard', 'size': 10, 'livello': 7, 'min': 11, 'max': 14},
]
# le armi del libro 1: mai negli elenchi del sito (regola anti-spoiler dei contenuti promozionali)
CHIAVI = ['SKILLET', 'NEEDLE', 'PIN', 'MALLET', 'TROPHY', 'CLUB', 'HORSESHOE', 'BAT', 'TEAPOT', 'CANDLESTICK']

NUMERI = {3: 'THREE', 4: 'FOUR', 5: 'FIVE', 6: 'SIX', 7: 'SEVEN', 8: 'EIGHT'}
VOCALI = set('AEIOU')
AN = set('AEFHILMNORSX')  # "an R", "an S"...
PREFISSI = ['', 'I SAW THAT ', 'I AM SURE ', 'REMEMBER ', 'NOTE THAT ', 'I KNOW ', 'TRUST ME ', 'I RECALL ',
            'I AM CERTAIN ', 'I NOTICED ', 'I CAN TELL YOU ', 'WRITE THIS DOWN ', 'LISTEN ']


def fatti():
    """Fatti sul nome: (chiave, testo breve per le note, funzione, formulazioni senza prefisso)."""
    out = []
    for x in 'AEIORLNTSMD':
        a = 'AN' if x in AN else 'A'
        out.append((f'has:{x}', f'has the letter {x}', lambda n, x=x: x in n,
                    [f'THE NAME HAS {a} {x}', f'THERE IS {a} {x} IN THE NAME', f'THE NAME HAS THE LETTER {x}',
                     f'THE NAME CONTAINS {a} {x}']))
        out.append((f'no:{x}', f'has no letter {x}', lambda n, x=x: x not in n,
                    [f'THE NAME HAS NO {x}', f'THERE IS NO {x} IN THE NAME', f'THE NAME HAS NO LETTER {x}',
                     f'NO LETTER {x} IN THE NAME']))
    for k, w in NUMERI.items():
        out.append((f'len:{k}', f'has {k} letters', lambda n, k=k: len(n) == k,
                    [f'THE NAME HAS {w} LETTERS', f'IT IS A {w} LETTER NAME', f'THE NAME IS {w} LETTERS LONG']))
    out.append(('start:vowel', 'starts with a vowel', lambda n: n[0] in VOCALI,
                ['THE NAME STARTS WITH A VOWEL', 'THE FIRST LETTER IS A VOWEL']))
    out.append(('start:cons', 'starts with a consonant', lambda n: n[0] not in VOCALI,
                ['THE NAME STARTS WITH A CONSONANT', 'THE FIRST LETTER IS NOT A VOWEL']))
    out.append(('end:vowel', 'ends with a vowel', lambda n: n[-1] in VOCALI,
                ['THE NAME ENDS WITH A VOWEL', 'THE LAST LETTER IS A VOWEL']))
    out.append(('end:cons', 'ends with a consonant', lambda n: n[-1] not in VOCALI,
                ['THE NAME ENDS WITH A CONSONANT', 'THE LAST LETTER IS NOT A VOWEL']))
    out.append(('double:yes', 'has a double letter', lambda n: any(a == b for a, b in zip(n, n[1:])),
                ['THE NAME HAS A DOUBLE LETTER', 'TWO SAME LETTERS SIT TOGETHER IN THE NAME']))
    out.append(('half:am', 'starts with a letter from A to M', lambda n: n[0] <= 'M',
                ['THE NAME STARTS WITH A LETTER FROM A TO M', 'THE FIRST LETTER IS BETWEEN A AND M']))
    out.append(('half:nz', 'starts with a letter from N to Z', lambda n: n[0] >= 'N',
                ['THE NAME STARTS WITH A LETTER FROM N TO Z', 'THE FIRST LETTER IS BETWEEN N AND Z']))
    return out


def terne(nomi, colpevole):
    """Tutte le terne di fatti veri per il colpevole che insieme lasciano solo lui, con ogni coppia che ne lascia
    almeno 2 e ogni fatto che elimina almeno 2 nomi; tipi diversi e lettere diverse."""
    N = [n.upper() for n in nomi]
    c = colpevole.upper()
    veri = [f for f in fatti() if f[2](c)]
    resta = lambda fs: [n for n in N if all(f[2](n) for f in fs)]  # noqa: E731
    buoni = []
    for tre in itertools.combinations(veri, 3):
        lettere = [f[0].split(':')[1] for f in tre if f[0][:3] in ('has', 'no:')]
        if len(set(lettere)) < len(lettere) or len({f[0].split(':')[0] for f in tre}) < 3:
            continue
        if resta(tre) != [c]:
            continue
        if any(len(resta(p)) < 2 for p in itertools.combinations(tre, 2)):
            continue
        if any(len(N) - len(resta([f])) < 2 for f in tre):
            continue
        buoni.append(tre)
    return buoni


def scegli_indizi(nomi, colpevole, rng):
    """Una terna a caso tra le buone; il primo indizio (capitolo facile) è quello che elimina di più."""
    buoni = terne(nomi, colpevole)
    if not buoni:
        return None
    N = [n.upper() for n in nomi]
    tre = list(rng.choice(buoni))
    tre.sort(key=lambda f: -sum(not f[2](n) for n in N))
    return tre


def frasi(fatto):
    return [p + b for b in fatto[3] for p in PREFISSI]


def vietata(parola):
    p = griglia.pulisci(parola)
    return any(k in p for k in CHIAVI) or any(b in p or b in p[::-1] for b in griglia.BLACKLIST)


def temi():
    out = {}
    for f in sorted(glob.glob(os.path.join(RADICE, 'data', 'temi', '*.json'))):
        for data, t in json.load(open(f, encoding='utf-8')).items():
            if data in out:
                raise SystemExit(f'{data} compare due volte in data/temi')
            out[data] = t
    return out


def controlla_tema(data, t):
    """Controlli che non richiedono di generare le griglie. Ritorna la lista degli errori."""
    err = []
    try:
        datetime.date.fromisoformat(data)
    except ValueError:
        return [f'data non valida {data}']
    for k in ('theme', 'title', 'story', 'suspects', 'culprit', 'chapters', 'ending'):
        if not t.get(k):
            err.append(f'manca {k}')
    if err:
        return err
    nomi = [s['name'] for s in t['suspects']]
    if len(nomi) != 8:
        err.append(f'{len(nomi)} sospettati invece di 8')
    if len(set(n.upper() for n in nomi)) != len(nomi):
        err.append('due sospettati con lo stesso nome')
    for n in nomi:
        if not n.isalpha() or not 3 <= len(n) <= 8:
            err.append(f'nome {n}: solo lettere, da 3 a 8')
    for s in t['suspects']:
        if not s.get('role'):
            err.append(f"{s['name']} senza ruolo")
    if t['culprit'] not in nomi:
        err.append('il colpevole non è tra i sospettati')
    elif not terne(nomi, t['culprit']):
        err.append('nessuna terna di indizi lascia solo il colpevole: cambiare qualche nome')
    if len(t['chapters']) != 3:
        err.append('servono 3 capitoli')
    fine = t['ending'].upper()
    if t.get('culprit') and t['culprit'].upper() not in fine:
        err.append('il finale non nomina il colpevole')
    for cfg, cap in zip(CAPITOLI, t['chapters']):
        m = griglia.pulisci(cap.get('missing', ''))
        if not m:
            err.append(f"{cfg['id']}: manca la parola mancante")
            continue
        if len(m) > cfg['size']:
            err.append(f"{cfg['id']}: la mancante {cap['missing']} è più lunga della griglia")
        if cap['missing'].upper() not in fine and m not in griglia.pulisci(fine):
            err.append(f"{cfg['id']}: il finale non nomina la mancante {cap['missing']}")
        lunghe = [w for w in cap['words'] if len(griglia.pulisci(w)) > cfg['size']]
        if lunghe:
            err.append(f"{cfg['id']}: parole più lunghe della griglia {lunghe}")
        utili = [w for w in cap['words'] if len(griglia.pulisci(w)) <= cfg['size']]
        if len(utili) < cfg['max'] + 4:
            err.append(f"{cfg['id']}: solo {len(utili)} parole utili, ne servono almeno {cfg['max'] + 4}")
        pul = [griglia.pulisci(w) for w in cap['words']]
        if m in pul:
            err.append(f"{cfg['id']}: la mancante è anche nell'elenco delle parole")
        if len(set(pul)) != len(pul):
            err.append(f"{cfg['id']}: parole doppie")
        for w in cap['words'] + [cap['missing']]:
            if vietata(w):
                err.append(f"{cfg['id']}: parola vietata {w}")
            if not all(ch.isalpha() or ch in " -'" for ch in w):
                err.append(f"{cfg['id']}: caratteri strani in {w}")
    return err


def una_griglia(cfg, cap, fatto, nomi, rng):
    """Prova le regole v10, poi v9, poi quelle di base. Ritorna (griglia, regole usate) o (None, None)."""
    fr = frasi(fatto)
    vietati = frozenset(n.upper() for n in nomi if len(n) >= 4)
    tentativi = [('v10', dict(griglia.regole_v10(cfg['livello']), nomi=vietati), 30000),
                 ('v9', griglia.regole_v9(cfg['livello']), 30000),
                 ('base', None, 60000)]
    for nome, regole, quanti in tentativi:
        rng.shuffle(fr)
        g = griglia.genera(cfg['size'], cap['words'], cap['missing'], fr, cfg['livello'], rng,
                           min_parole=cfg['min'], max_parole=cfg['max'], tentativi=quanti, regole=regole)
        if g is not None:
            return g, nome
    return None, None


def genera_caso(data, t, seme='pv'):
    err = controlla_tema(data, t)
    if err:
        return None, err
    rng = random.Random(f'{seme}-{data}')
    nomi = [s['name'] for s in t['suspects']]
    tre = scegli_indizi(nomi, t['culprit'], rng)
    capitoli = []
    for cfg, cap, fatto in zip(CAPITOLI, t['chapters'], tre):
        t0 = time.time()
        g, regole = una_griglia(cfg, cap, fatto, nomi, rng)
        if g is None:
            err.append(f"{cfg['id']}: nessuna griglia trovata (provare altre parole)")
            continue
        m = griglia.pulisci(cap['missing'])
        presenti = [x['parola'] for x in g['piazzamenti']]
        err += [f"{cfg['id']}: {e}" for e in griglia.controlla([list(r) for r in g['griglia']], presenti, m)]
        leggibile = {griglia.pulisci(w): w for w in cap['words']}
        parole = [{'w': leggibile[x['parola']], 'k': x['parola'], 'r': x['r'], 'c': x['c'], 'd': x['dir']}
                  for x in g['piazzamenti']]
        parole.append({'w': cap['missing'], 'k': m, 'missing': True})
        parole.sort(key=lambda x: x['k'])
        capitoli.append({
            'id': cfg['id'], 'label': cfg['label'], 'size': cfg['size'], 'place': cap['place'],
            'grid': g['griglia'], 'words': parole, 'missing': cap['missing'], 'message': g['indizio'],
            'clue': {'key': fatto[0], 'text': 'The name ' + fatto[1] + '.'},
            'leftover': [list(x) for x in g['celle_libere']],
            'rules': regole, 'seconds': round(time.time() - t0, 1),
        })
    # verifica finale: i tre indizi lasciano solo il colpevole
    N = {n: n.upper() for n in nomi}
    resto = [n for n in nomi if all(f[2](N[n]) for f in tre)]
    if resto != [t['culprit']]:
        err.append(f'gli indizi lasciano {resto}')
    numero = (datetime.date.fromisoformat(data) - INIZIO).days + 1
    caso = {'date': data, 'number': numero, 'theme': t['theme'], 'title': t['title'], 'story': t['story'],
            'suspects': t['suspects'], 'culprit': t['culprit'], 'ending': t['ending'], 'chapters': capitoli}
    return caso, err


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('date', nargs='*')
    ap.add_argument('--controlla', action='store_true')
    ap.add_argument('--tutti', action='store_true')
    ap.add_argument('--seme', default='pv')
    a = ap.parse_args()
    T = temi()
    if a.controlla:
        falliti = 0
        for data in sorted(T):
            err = controlla_tema(data, T[data])
            if err:
                falliti += 1
                print(data, 'ERRORI:', *err, sep='\n- ')
        print(f'{len(T)} temi, {falliti} con errori')
        sys.exit(1 if falliti else 0)
    cartella = os.path.join(RADICE, 'data', 'cases')
    os.makedirs(cartella, exist_ok=True)
    if a.date:
        date = a.date
    elif a.tutti:
        date = sorted(T)
    else:
        date = [d for d in sorted(T) if not os.path.exists(os.path.join(cartella, f'{d}.json'))]
    falliti = 0
    for data in date:
        if data not in T:
            print(data, 'non è in data/temi')
            falliti += 1
            continue
        caso, err = genera_caso(data, T[data], a.seme)
        if err:
            print(data, 'ERRORI:', *err, sep='\n- ')
            falliti += 1
            continue
        json.dump(caso, open(os.path.join(cartella, f'{data}.json'), 'w', encoding='utf-8'), ensure_ascii=False,
                  indent=1)
        print('ok', data, '#%d' % caso['number'],
              ' | '.join(f"{c['message']} [{c['rules']} {c['seconds']}s]" for c in caso['chapters']), flush=True)
    sys.exit(1 if falliti else 0)


if __name__ == '__main__':
    main()
