"""Generatore di griglie word search con parola mancante e messaggio nascosto.

Regole (scheda definitiva, sezione 2):
- ogni parola dell'elenco compare UNA sola volta nella griglia (in qualsiasi delle 8 direzioni),
  tranne la parola mancante, che non compare in nessuna direzione;
- le lettere avanzate (celle non coperte da nessuna parola), lette riga per riga,
  compongono esattamente l'indizio;
- nel riempimento non nascono parole offensive.
"""
import math
import random

DIREZIONI = {
    "E": (0, 1), "S": (1, 0), "SE": (1, 1), "NE": (-1, 1),
    "W": (0, -1), "N": (-1, 0), "NW": (-1, -1), "SW": (1, -1),
}
AVANTI = ["E", "S", "SE", "NE"]
INDIETRO = ["W", "N", "NW", "SW"]

# direzioni ammesse e peso nella scelta, per livello: i tre di prima (caso finale, prove) e i 10 livelli
# numerati delle pagine dei casi (proposta_livelli_griglie.md, 04/10)
LIVELLI = {
    "facile": {"E": 3, "S": 3, "SE": 2},
    "medio": {"E": 3, "S": 3, "SE": 2, "NE": 2, "W": 1, "N": 1, "NW": 1, "SW": 1},
    "difficile": {d: 1 for d in DIREZIONI},
    1: {"E": 3, "S": 3, "SE": 2},
    2: {"E": 3, "S": 3, "SE": 2, "NE": 2},
    3: {"E": 3, "S": 3, "SE": 2, "NE": 2, "W": 1},
    4: {"E": 3, "S": 3, "SE": 2, "NE": 2, "W": 1, "N": 1},
    5: {"E": 3, "S": 3, "SE": 3, "NE": 3, "W": 1, "N": 1, "NW": 1, "SW": 1},  # al contrario una su quattro
    6: {"E": 2, "S": 2, "SE": 2, "NE": 2, "W": 1, "N": 1, "NW": 1, "SW": 1},  # una su tre
    7: {d: 1 for d in DIREZIONI},
    8: {d: 1 for d in DIREZIONI},
    9: {d: 1 for d in DIREZIONI},
    10: {d: 1 for d in DIREZIONI},
}
# quanto si preferiscono le posizioni che incrociano lettere già messe (esponente del peso); 9 e 10: più incroci
INCROCI = {9: 3, 10: 3}

CORTA = 5  # lettere di una parola "corta"

# parole da non far mai comparire (in nessuna direzione). Lista corta, da ampliare.
BLACKLIST = [
    "FUCK", "SHIT", "CUNT", "COCK", "DICK", "PISS", "TWAT", "SLUT", "WHORE", "BITCH",
    "NAZI", "RAPE", "PORN", "ANUS", "ARSE", "TITS", "FAG", "NIGGER", "NIGGA", "SPIC",
    "KIKE", "CHINK", "WANK", "BOOB", "SEX", "PENIS", "VAGINA", "DAMN",
]


def pulisci(parola):
    """Parola come appare in griglia: solo lettere maiuscole."""
    return "".join(c for c in parola.upper() if c.isalpha())


def occorrenze(griglia, parola):
    """Insiemi di celle (distinti) in cui la parola compare, in tutte le 8 direzioni."""
    R, C = len(griglia), len(griglia[0])
    trovate = set()
    L = len(parola)
    for r in range(R):
        for c in range(C):
            if griglia[r][c] != parola[0]:
                continue
            for dr, dc in DIREZIONI.values():
                rr, cc = r + dr * (L - 1), c + dc * (L - 1)
                if not (0 <= rr < R and 0 <= cc < C):
                    continue
                if all(griglia[r + dr * i][c + dc * i] == parola[i] for i in range(L)):
                    trovate.add(frozenset((r + dr * i, c + dc * i) for i in range(L)))
    return trovate


def _posizioni(griglia, parola, direzioni):
    R, C = len(griglia), len(griglia[0])
    L = len(parola)
    out = []
    for d in direzioni:
        dr, dc = DIREZIONI[d]
        for r in range(R):
            for c in range(C):
                rr, cc = r + dr * (L - 1), c + dc * (L - 1)
                if not (0 <= rr < R and 0 <= cc < C):
                    continue
                sovrapp = 0
                ok = True
                for i in range(L):
                    x = griglia[r + dr * i][c + dc * i]
                    if x is None:
                        continue
                    if x != parola[i]:
                        ok = False
                        break
                    sovrapp += 1
                if ok and sovrapp < L:
                    out.append((r, c, d, sovrapp))
    return out


def _contenute(parole):
    """Coppie in cui una parola contiene l'altra (o la sua inversa): renderebbero impossibile l'unicità."""
    coppie = []
    for a in parole:
        for b in parole:
            if a != b and (a in b or a[::-1] in b):
                coppie.append((a, b))
    return coppie


def _metti(griglia, parola, r, c, d):
    dr, dc = DIREZIONI[d]
    for i, ch in enumerate(parola):
        griglia[r + dr * i][c + dc * i] = ch


def genera(n, pool, mancante, frasi, livello, rng, min_parole=12, max_parole=20,
           tentativi=20000, parole_obbligatorie=(), max_indizio=None, corte=0.0, regole=None):
    """Cerca una griglia n x n, o colonne x righe se n è una coppia (colonne, righe).

    pool: parole candidate (testo leggibile, es. "Rolling pin"); il generatore sceglie quali usare.
    mancante: la parola dell'elenco che NON deve stare in griglia (None: nessuna, come nel caso finale).
    frasi: formulazioni alternative dell'indizio (testo con spazi); se ne usa una sola,
           quella la cui lunghezza coincide con le celle rimaste libere.
    min_parole, max_parole: parole dell'elenco, mancante compresa.
    corte: quota minima di parole corte (CORTA lettere o meno) tra quelle in griglia (Giabba, 04/10: anche parole
    corte nelle griglie difficili).
    regole: v9 (Giabba 18/10) un dict come REGOLE_V9 per le griglie rifatte: meno parole tutte sul bordo
    ('max_bordo', 'quota_bordo') e nessuna parola leggibile che non è da cercare (vedi leggibili_vietate).
    None: il comportamento di prima, identico (stessi numeri casuali, stesse griglie).
    Ritorna un dict o None.

    Ogni tentativo sceglie quante parole mettere e quante celle lasciare libere (la lunghezza di una
    formulazione), poi sceglie le parole una alla volta con la lunghezza che serve per restare nel
    budget di celle. L'ultima parola è quella che chiude: tra tutte le parole e posizioni rimaste
    cerca quelle che lasciano libere esattamente le celle di una formulazione.
    """
    C, R = (n, n) if isinstance(n, int) else n
    pesi = LIVELLI[livello]
    esp = INCROCI.get(livello, 2)
    direzioni = list(pesi)
    m_pulita = pulisci(mancante) if mancante else None
    extra = 1 if mancante else 0  # la mancante sta nell'elenco ma non in griglia
    obbl = [pulisci(p) for p in parole_obbligatorie]
    leggibile = {}
    for p in pool:
        leggibile[pulisci(p)] = p
    if mancante:
        leggibile[m_pulita] = mancante
    candidate = [p for p in leggibile if p != m_pulita and len(p) <= max(R, C)
                 and not any(b in p or b in p[::-1] for b in BLACKLIST)]
    # togli parole che contengono o sono contenute in altre (inclusa la mancante)
    vietate = set()
    for a, b in _contenute(candidate + ([m_pulita] if mancante else [])):
        vietate.add(a if a != m_pulita else b)
    candidate = [p for p in candidate if p not in vietate]
    if any(p not in candidate for p in obbl):
        return None
    if max_indizio:
        frasi = [f for f in frasi if len(pulisci(f)) <= max_indizio]
    if not frasi:
        return None
    frasi_per_lunghezza = {}
    for f in frasi:
        frasi_per_lunghezza.setdefault(len(pulisci(f)), []).append(f)
    lunghezze = sorted(frasi_per_lunghezza)
    N = R * C

    for tentativo in range(tentativi):
        bersaglio = N - rng.choice(lunghezze)          # celle da coprire
        quante = rng.randint(min_parole - extra, max_parole - extra)  # parole in griglia (la mancante no)
        griglia = [[None] * C for _ in range(R)]
        coperte = 0
        piazzate = []  # (parola, r, c, d)
        uso = {d: 0 for d in direzioni}
        restanti = candidate[:]
        rng.shuffle(restanti)
        obbligo = obbl[:]
        scartate = set()
        servono_corte = math.ceil(corte * quante)
        while len(piazzate) < quante - 1:
            mancano = quante - len(piazzate)
            budget = (bersaglio - coperte) / mancano     # celle nuove per parola, in media
            disp = [p for p in restanti if p not in scartate]
            if not disp:
                break
            # le corte che mancano alla quota entrano sparse, come le obbligatorie
            n_corte = sum(len(p) <= CORTA for p, *_ in piazzate)
            if servono_corte > n_corte and rng.random() < (servono_corte - n_corte) / (mancano - 1):
                disp = [p for p in disp if len(p) <= CORTA] or disp
            # le parole si sovrappongono sempre di più: verso la fine servono un po' più lunghe
            sovr = min(2.0, len(piazzate) / 5)
            voto = lambda p: abs(len(p) - budget - sovr) + rng.random() * 2.5  # noqa: E731
            # le obbligatorie entrano sparse (con probabilità pari alla loro quota dei posti che restano),
            # e per forza quando restano solo i loro posti
            da_mettere = [p for p in obbligo if p in disp]
            liberi = quante - 1 - len(piazzate)
            if da_mettere and (len(obbligo) >= liberi or rng.random() < len(obbligo) / liberi):
                parola = min(da_mettere, key=voto)
            else:
                parola = min(disp, key=voto)
            pos = _posizioni(griglia, parola, direzioni)
            if regole:
                pos = _meno_bordo(pos, R, C, len(parola), regole, rng)
            pos = [p for p in pos if coperte + len(parola) - p[3] <= bersaglio - 2 * (mancano - 1)]
            if not pos:
                scartate.add(parola)
                continue
            # prima la direzione (pesi del livello, penalizzando quelle già usate), poi la posizione
            # preferendo le sovrapposizioni: così la griglia non diventa un elenco di righe
            dir_disp = sorted({p[2] for p in pos})
            d_scelta = rng.choices(dir_disp, weights=[pesi[d] / (1 + uso[d]) ** 3 for d in dir_disp])[0]
            pos = [p for p in pos if p[2] == d_scelta]
            r, c, d, s = rng.choices(pos, weights=[(1 + 2 * p[3]) ** esp for p in pos])[0]
            _metti(griglia, parola, r, c, d)
            coperte += len(parola) - s
            uso[d] += 1
            piazzate.append((parola, r, c, d))
            restanti.remove(parola)
            if parola in obbligo:
                obbligo.remove(parola)
            scartate = set()
        if len(piazzate) < quante - 1 or any(p in restanti for p in obbl):
            continue
        if sum(len(p) <= CORTA for p, *_ in piazzate) < servono_corte - 1:  # la chiusura può essere l'ultima corta
            continue
        # già giusta senza la parola di chiusura?
        if len(piazzate) + extra >= min_parole and (N - coperte) in frasi_per_lunghezza and _varia(piazzate, livello):
            for frase in frasi_per_lunghezza[N - coperte]:
                ris = _completa(griglia, piazzate, m_pulita, frase, leggibile, regole)
                if ris:
                    ris["tentativi"] = tentativo + 1
                    ris["livello"] = livello
                    return ris
        # la parola che chiude
        chiusure = []
        for parola in restanti:
            pp = _posizioni(griglia, parola, direzioni)
            for p in (_meno_bordo(pp, R, C, len(parola), regole, rng) if regole else pp):
                if N - coperte - (len(parola) - p[3]) in frasi_per_lunghezza:
                    chiusure.append((parola, p))
        rng.shuffle(chiusure)
        for parola, (r, c, d, s) in chiusure[:40]:
            pz = piazzate + [(parola, r, c, d)]
            if not _varia(pz, livello):
                continue
            g2 = [row[:] for row in griglia]
            _metti(g2, parola, r, c, d)
            for frase in frasi_per_lunghezza[N - coperte - (len(parola) - s)]:
                ris = _completa(g2, pz, m_pulita, frase, leggibile, regole)
                if ris:
                    ris["tentativi"] = tentativo + 1
                    ris["livello"] = livello
                    return ris
    return None


# ------------------------------------------------------------------ v9 (Giabba 18/10): bordi e parole leggibili
# Le griglie fino al 17/10 avevano quasi sempre una cornice di parole sui quattro lati (le righe di bordo restano libere
# più a lungo e il generatore ci metteva le parole lunghe) e in qualche caso parole leggibili che non sono da cercare
# (NAME del messaggio in chiaro nel caso 12). Con regole=REGOLE_V9: al massimo max_bordo parole tutte su un lato
# (livelli 1-4: 2, poi 3), le posizioni tutte sul bordo si scelgono solo con probabilità quota_bordo, nessun pezzo del
# messaggio letto da sinistra a destra nelle celle avanzate che sia una parola inglese comune di 4+ lettere, nessuna
# PAROLE_GIOCO in nessuna direzione se non dentro una parola dell'elenco.
PAROLE_GIOCO = set("""NAME NAMES KILL KILLS DEAD DEATH DIED DIES LIES LIAR SHOT SIGN SIGNED HELP BLOOD MURDER POISON GRAVE
FAKE""".split())
REGOLE_V9 = {'quota_bordo': 0.3, 'max_bordo': {k: (2 if k <= 4 else 3) for k in range(1, 11)}}
_COMUNI = None


def regole_v9(livello):
    """Le regole v9 per un livello (max_bordo diventa un numero)."""
    return {'quota_bordo': REGOLE_V9['quota_bordo'], 'max_bordo': REGOLE_V9['max_bordo'][livello]}


def comuni():
    """Le parole inglesi comuni di 4+ lettere (le prime 6000 di dati/parole_en.tsv)."""
    global _COMUNI
    if _COMUNI is None:
        import os
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dati', 'parole_en.tsv')
        voc = [r.split('\t')[0] for r in open(path)]
        _COMUNI = {w for w in voc[:6000] if len(w) >= 4 and w.isalpha()}
    return _COMUNI


def _celle(parola, r, c, d):
    dr, dc = DIREZIONI[d]
    return [(r + dr * i, c + dc * i) for i in range(len(parola))]


def _tutta_sul_bordo(R, C, celle):
    return all(x[0] in (0, R - 1) for x in celle) or all(x[1] in (0, C - 1) for x in celle)


def _meno_bordo(pos, R, C, L, regole, rng):
    """Toglie le posizioni tutte sul bordo, tenendone ognuna con probabilità quota_bordo."""
    return [p for p in pos if not _tutta_sul_bordo(R, C, _celle('x' * L, p[0], p[1], p[2]))
            or rng.random() < regole['quota_bordo']]


def parole_sul_bordo(g, piazzate):
    R, C = len(g), len(g[0])
    return sum(_tutta_sul_bordo(R, C, _celle(p, r, c, d)) for p, r, c, d in piazzate)


def leggibili_vietate(g, piazzate, libere, regole=None):
    """Le parole leggibili che non sono da cercare: [(parola, direzione, r, c, tipo)], tipo 'messaggio' (pezzo del
    messaggio da sinistra a destra nelle celle avanzate) o 'gioco' (una PAROLE_GIOCO fuori dalle parole dell'elenco)."""
    R, C = len(g), len(g[0])
    libere = set(map(tuple, libere))
    insiemi = [set(_celle(p, r, c, d)) for p, r, c, d in piazzate]
    out = []
    for r in range(R):
        for c in range(C):
            for d, (dr, dc) in DIREZIONI.items():
                for L in range(4, 8):
                    cc = [(r + dr * i, c + dc * i) for i in range(L)]
                    if not all(0 <= a < R and 0 <= b < C for a, b in cc):
                        break
                    w = ''.join(g[a][b] for a, b in cc)
                    if w in PAROLE_GIOCO and not any(set(cc) <= s for s in insiemi):
                        out.append((w, d, r, c, 'gioco'))
                    elif d in ('E', 'W') and w in comuni() and all(x in libere for x in cc):
                        out.append((w, d, r, c, 'messaggio'))
    return out


# ------------------------------------------------------------------ v10 (Giabba 28/10): parole leggibili, tutte le direzioni
# "verifica sempre che non appaiano parole che non ci sono nei termini di ricerca, possibilmente in tutte le direzioni".
# Con regole=regole_v10(livello) (le v9 più 'v10') le parole leggibili si cercano in tutte le 8 direzioni:
# - 'gioco': una PAROLE_GIOCO fuori dalle parole dell'elenco (come v9);
# - 'parola': una parola inglese di 5+ lettere (le prime 10000 di dati/parole_en.tsv) che non sta dentro un termine;
# - 'messaggio': una parola inglese comune di 4+ lettere (comuni()) tutta nelle celle avanzate (v9: solo da sinistra a
#   destra e al contrario).
# - 'nome' (28/10): con regole['nomi'], uno di quei nomi (i nomi della lista del fascicolo di 5+ lettere e il nome
#   firmato) fuori dai termini: un nome della lista letto nella griglia sembrerebbe un indizio.
# Le parole di 4 lettere nate per caso dagli incroci (SEEN, NOTE, REST...) restano: nelle griglie del 18/10 sono in
# media 7 per griglia e nessuna griglia ne è senza. Restano anche i nomi di 4 lettere della lista (DEAN, LISA...).
_LUNGHE = None
_PREFISSI = None


def lunghe():
    """Le parole inglesi di 5+ lettere tra le prime 10000 di dati/parole_en.tsv."""
    global _LUNGHE
    if _LUNGHE is None:
        import os
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dati', 'parole_en.tsv')
        voc = [r.split('\t')[0] for r in open(path)]
        _LUNGHE = {w for w in voc[:10000] if len(w) >= 5 and w.isalpha()}
    return _LUNGHE


def _prefissi(nomi=frozenset()):
    global _PREFISSI
    if _PREFISSI is None:
        _PREFISSI = {frozenset(): {w[:i] for w in lunghe() | comuni() | PAROLE_GIOCO for i in range(1, len(w) + 1)}}
    if nomi not in _PREFISSI:
        _PREFISSI[nomi] = _PREFISSI[frozenset()] | {w[:i] for w in nomi for i in range(1, len(w) + 1)}
    return _PREFISSI[nomi]


def regole_v10(livello):
    """Le regole v10 per un livello: quelle v9 con le parole leggibili in tutte le direzioni (leggibili_v10)."""
    return dict(regole_v9(livello), v10=True)


def leggibili_v10(g, piazzate, libere, nomi=frozenset()):
    """Le parole leggibili che non sono da cercare, in tutte le 8 direzioni: [(parola, direzione, r, c, tipo)], tipo
    'gioco', 'parola', 'nome' (se ci sono nomi, un frozenset di parole pulite) o 'messaggio' (vedi sopra)."""
    R, C = len(g), len(g[0])
    libere = set(map(tuple, libere))
    coperta = {}  # cella -> i termini che la usano
    for i, (p, r, c, d) in enumerate(piazzate):
        for x in _celle(p, r, c, d):
            coperta.setdefault(x, set()).add(i)
    pref, lun, com = _prefissi(nomi), lunghe(), comuni()
    out = []
    for r in range(R):
        for c in range(C):
            for d, (dr, dc) in DIREZIONI.items():
                w, dentro, tutta_libera = '', None, True
                a, b = r, c
                while 0 <= a < R and 0 <= b < C:
                    w += g[a][b]
                    if w not in pref:
                        break
                    dentro = coperta.get((a, b), set()) if dentro is None else dentro & coperta.get((a, b), set())
                    tutta_libera = tutta_libera and (a, b) in libere
                    if len(w) >= 4 and not dentro:
                        if w in PAROLE_GIOCO:
                            out.append((w, d, r, c, 'gioco'))
                        elif len(w) >= 5 and w in lun:
                            out.append((w, d, r, c, 'parola'))
                        elif w in nomi:
                            out.append((w, d, r, c, 'nome'))
                        elif tutta_libera and w in com:
                            out.append((w, d, r, c, 'messaggio'))
                    a, b = a + dr, b + dc
    return out


def _varia(piazzate, livello):
    """Griglia non 'a righe': nessuna direzione oltre il 40% delle parole, almeno 3 diagonali."""
    dirs = [d for *_, d in piazzate]
    if max(dirs.count(d) for d in set(dirs)) > 0.45 * len(dirs):
        return False
    return sum(1 for d in dirs if len(d) == 2) >= 3


def _completa(griglia, piazzate, mancante, frase, leggibile, regole=None):
    lettere = pulisci(frase)
    g = [row[:] for row in griglia]
    k = 0
    libere = []
    for r in range(len(g)):
        for c in range(len(g[0])):
            if g[r][c] is None:
                g[r][c] = lettere[k]
                libere.append((r, c))
                k += 1
    assert k == len(lettere)
    problemi = controlla(g, [p for p, *_ in piazzate], mancante)
    if problemi:
        return None
    if regole and parole_sul_bordo(g, piazzate) > regole['max_bordo']:
        return None
    if regole and (leggibili_v10(g, piazzate, libere, regole.get('nomi', frozenset())) if regole.get('v10') else
                   leggibili_vietate(g, piazzate, libere, regole)):
        return None
    return {
        "griglia": ["".join(row) for row in g],
        "parole": sorted([leggibile[p] for p, *_ in piazzate] + ([leggibile[mancante]] if mancante else []),
                         key=lambda s: pulisci(s)),
        "mancante": leggibile[mancante] if mancante else None,
        "indizio": frase,
        "piazzamenti": [{"parola": p, "r": r, "c": c, "dir": d} for p, r, c, d in piazzate],
        "celle_libere": libere,
    }


def controlla(g, presenti, mancante):
    """Controlli 1 e 2 della scheda. Ritorna lista di problemi (vuota = ok)."""
    problemi = []
    for p in presenti:
        k = len(occorrenze(g, p))
        if k != 1:
            problemi.append(f"{p} compare {k} volte")
    if mancante and occorrenze(g, mancante):
        problemi.append(f"la mancante {mancante} compare")
    for b in BLACKLIST:
        if occorrenze(g, b):
            problemi.append(f"parola vietata {b}")
    return problemi
