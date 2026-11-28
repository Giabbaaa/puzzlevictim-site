# puzzlevictim.com

Il sito gratuito di **Puzzle Victim**: ogni giorno un nuovo omicidio "cozy" da risolvere con tre crucipuzzle
(word search), per far conoscere il libro *No One by That Name* (Nora Eicher, Puzzles Ink, ASIN B0HNH7VDLL).

- **Caso del giorno** (`/`): 3 capitoli (facile 8×8, medio 9×9, difficile 10×10), 8 sospettati, un colpevole.
  In ogni griglia manca una parola dell'elenco (un pezzo della storia) e le lettere avanzate, lette riga per riga,
  danno un indizio sul nome del colpevole. Stessa meccanica del libro.
- **Archivio** (`/cases/`): tutti i casi usciti, dal Daily #1 del 15/11/2026.
- **Il libro** (`/book/`): scheda del libro e il Caso Zero del libro giocabile gratis.
- **Privacy** (`/privacy/`) e pagina 404.

Il caso nuovo si apre a **mezzanotte dell'ora di chi gioca**. I progressi restano nel browser (localStorage):
niente account, niente cookie, niente pubblicità.

## Come è fatto

```
data/temi/AAAA-MM.json   temi scritti a mano, un caso per giorno (storia, sospettati, colpevole, parole, finale)
tools/casi.py            temi -> data/cases/AAAA-MM-GG.json (griglie, indizi, controlli)
tools/motore/griglia.py  il generatore di griglie del libro 1 (copia invariata)
data/zero.json           il Caso Zero del libro
src/                     stile, script del gioco, font, immagini
tools/build.py           costruisce il sito statico in site/ (è la cartella che va online)
.github/workflows/       pubblicazione automatica ogni giorno
```

Solo Python 3 con la libreria standard, nessuna dipendenza. Il gioco è JavaScript semplice, senza librerie.

## Pubblicazione automatica

Ogni mattina (05:17 ora italiana d'inverno, con un secondo giro di riserva alle 09:47) GitHub Actions:

1. genera i casi che mancano dai temi (`tools/casi.py`);
2. ricostruisce `site/` con i casi fino a domani (`tools/build.py`);
3. salva tutto nel repository: Cloudflare Pages vede il commit e mette online `site/`;
4. controlla che restino almeno 7 casi pronti. Se no, l'azione fallisce e GitHub manda una mail:
   è il segnale che bisogna scrivere i temi del mese dopo.

Si può lanciare a mano da GitHub: scheda **Actions** → *Pubblica il caso del giorno* → **Run workflow**.
Parte da sola anche quando si modificano temi, stile, script o strumenti.

## Aggiungere un mese di casi

1. Scrivere `data/temi/AAAA-MM.json` con un caso per giorno, come quelli esistenti:
   `theme`, `title`, `story`, 8 `suspects` (`name`, `role`), `culprit`, 3 `chapters`
   (`place`, `missing` = la parola che manca dalla griglia, `words` = circa 20 parole tra cui scegliere) e `ending`
   (il finale, che nomina il colpevole e spiega le 3 parole mancanti).
2. `python3 tools/casi.py --controlla` controlla i temi (nomi, indizi possibili, parole vietate, finale).
3. `python3 tools/casi.py` genera i casi nuovi in `data/cases/`.
4. Commit e push: l'azione ricostruisce e pubblica.

Regole dei temi: omicidi "cozy" (niente sangue, niente violenza esplicita), nomi dei sospettati tutti diversi tra
loro, il colpevole è uno degli 8, le parole non devono contenere parole vietate (lo script le segnala).

## Provare in locale

```
python3 tools/build.py --fino 2026-12-31
python3 -m http.server 8000 -d site
```

Poi aprire http://localhost:8000. Prima di fare commit, ricostruire normalmente con `python3 tools/build.py`
(senza `--fino`), altrimenti finiscono online casi futuri.

## Cloudflare Pages (una volta sola)

1. Cloudflare → **Workers & Pages** → **Create** → **Pages** → **Connect to Git** → questo repository.
2. Branch `main`, Framework preset **None**, Build command **vuoto**, Build output directory **`site`**.
3. Dopo il primo deploy: **Custom domains** → `puzzlevictim.com` e `www.puzzlevictim.com`.
4. **Rules** → **Redirect Rules** → modello *Redirect from WWW to root* (www → puzzlevictim.com).
5. Nel progetto Pages: **Metrics** → **Web Analytics** → attiva (statistiche senza cookie).
6. **Email Routing** del dominio: `hello@puzzlevictim.com` inoltrata alla casella personale (è l'indirizzo
   scritto nella pagina Privacy).
7. Google Search Console: proprietà di tipo dominio `puzzlevictim.com`, verifica tramite Cloudflare, poi
   **Sitemaps** → `https://puzzlevictim.com/sitemap.xml`.

## SEO

- Ogni caso ha la sua pagina `/case/AAAA-MM-GG/` con titolo, descrizione, canonical, Open Graph e breadcrumb
  (JSON-LD). La griglia, le parole e i sospettati sono già scritti nell'HTML, quindi i motori di ricerca li leggono
  anche senza eseguire lo script.
- Home: dati strutturati WebSite + Organization (con TikTok e Instagram). Pagina libro: dati strutturati Book.
- `sitemap.xml` con i casi già usciti, `robots.txt`, immagine per i social `img/og.png` (1200×630).
- Il dominio di prova `*.pages.dev` è escluso dai motori di ricerca (`_headers`), così non fa concorrenza al dominio vero.

## Link al libro

Il bottone Amazon.com usa il tag Amazon Attribution "Mini sito – caso del giorno – US" (27/11/2026).
UK, NL e BE sono link semplici. Il sito propone per primo il negozio del paese di chi visita (fuso orario e lingua).
I link sono in due posti: `STORES` in `src/app.js` e in `tools/build.py`.

## Da sapere

- La soluzione di ogni caso è nella pagina in base64: non è un segreto, serve solo a non leggerla per sbaglio.
- `site/` è generata: non modificarla a mano, si cambia `src/`, `data/` o `tools/` e si ricostruisce.
- Casi pronti fino al 31/12/2026. I temi di gennaio vanno scritti entro metà dicembre.
