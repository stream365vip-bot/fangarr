# nyt-login – Stream365-guiden bag Plex-login

En lille app, der viser en statisk side (nyhedsbrevet på `nyt.stream365.vip`), men kun for Plex-konti med adgang til Stream365-serveren. Den hører ikke til Fangarr – koden ligger bare i samme repo, så den kan hentes med `git pull`.

## Sådan virker den
1. Brugeren trykker **Log ind med Plex** og godkender hos Plex (samme metode som Seerr).
2. Appen spørger plex.tv, hvilke servere kontoen har adgang til.
3. Er Stream365-serveren på listen, huskes brugeren på enheden i 90 dage (cookie) og ser siden. Ellers: "Kun for brugere af Stream365".

- **Login-koden laves i brugerens egen browser** (fra 13. nov. 2026, som Seerr). Så viser Plex' login brugerens egen adresse og by – ikke feeders (65.21.142.239, Helsinki, Finland) med en "Sikkerhedsadvarsel". Kan browseren ikke få en kode hos plex.tv, falder knappen automatisk tilbage til den gamle metode, hvor feeder beder om koden (så vises Finland igen, men login virker).
- Appen ser aldrig brugerens kodeord. Brugerens Plex-nøgle bruges til ét opslag og gemmes ikke.
- Appen har ingen af dine nøgler. Serverens id hentes fra `PLEX_URL/identity`, som ikke kræver nøgle.
- Adgangen tjekkes, **når brugeren logger ind**. En bruger, du fjerner i Plex, kan derfor stadig læse siden på en enhed, hvor de allerede er logget ind, til de 90 dage er gået. Log alle ud med det samme: `rm /opt/nyt/data/secret && cd /opt/nyt && docker compose restart` (alle skal så logge ind igen).
- Loggen (`docker logs nyt`) viser "Adgang givet til Plex-kontoen …" og "Afvist: …".

## Filer på feeder
- `/opt/nyt/docker-compose.yml` – lavet med `sb install generate-traefik-template` (uden Authelia, uden API-router), `build: /opt/fangarr/nyt-login`.
- `/opt/nyt/site/` – selve siden (`index.html`, `img/` …). Monteres skrivebeskyttet som `/site`.
- `/opt/nyt/data/` – `secret` (underskriver cookies) og `client_id` (appens id hos Plex). Monteres som `/config`.

## Indstillinger (miljøvariabler, alle valgfri)
`PUBLIC_URL` (standard `https://nyt.stream365.vip`), `PLEX_URL` (`https://plex.stream365.vip`), `PLEX_MACHINE_ID` (hvis serverens id ikke skal hentes automatisk), `SESSION_DAYS` (90), `CONTACT_TEXT`, `UPTIME_URL`, `UPTIME_SLUG` (kunder), `STATUS_LINKS` (se Driftstatus), `STAT` (1; 0 slår tælleren fra), `STAT_EXCLUDE` (Stream365), `STAT_DAYS` (90), `STAT_DIR` (se Tæller), `NEWS` (1; 0 slår nyhederne fra), `NEWS_URL` (`http://fangarr:8080/api/nyheder/guide`), `KOB_URL` (`http://fangarr:8080/api/kob`), `NYT_TOKEN` (i stedet for filen `fangarr_token`).

## Opdatering
- Ny udgave af siden: læg filerne i `/opt/nyt/site/` – ingen genstart.
- Ny udgave af appen: `cd /opt/fangarr && git pull` og derefter `cd /opt/nyt && docker compose up -d --build`.
- Kontrol: `docker exec nyt python -c "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8080/health').read().decode())"` → `"ok":true,"site":true,"server_id":true` (og `"news":true`, når nyhederne er hentet hos Fangarr).

## Regler ved første login (fra 12. nov. 2026)
- Ligger filen `/opt/nyt/site/_regler.json` der, møder en bruger reglerne og tre spørgsmål, **første gang** de logger ind. Guiden (og billederne) vises først, når alle tre svar er rigtige. Forkerte svar markeres med rødt, uden at det rigtige svar afsløres.
- Hvem der har accepteret, og hvornår, står i `/opt/nyt/data/accepteret.json` (Plex-id, brugernavn, tidspunkt, reglernes version). Vis den: `cat /opt/nyt/data/accepteret.json`.
- Accepten følger Plex-kontoen, ikke enheden – brugeren spørges ikke igen på en ny enhed.
- **Nye regler, som alle skal acceptere igen:** ret teksten i `_regler.json`, og sæt `"version"` ét tal op. Rettelser uden nyt versionsnummer vises kun for nye brugere.
- Filer, hvis navn begynder med `_` eller `.`, vises aldrig for brugerne.
- Fjern filen (eller omdøb den), hvis reglerne ikke skal vises.

## Adresse
`PUBLIC_URL` er guidens adresse (`https://guide.stream365.vip`). Adresser i `OLD_HOSTS` (fx `nyt.stream365.vip`) sendes videre dertil. Begge adresser skal stå i Traefik-reglen i `docker-compose.yml` og have en DNS-post til feeder (grå sky).

## Driftstatus øverst i guiden (fra 13. nov. 2026)
- Er `UPTIME_URL` sat (fx `http://uptime:3001`), får alle HTML-sider en statuslinje øverst: én lampe pr. monitor på Uptime Kuma-statussiden `UPTIME_SLUG` (Plex, Seerr, IPTV 1–3), status (Kører/Nede/Ustabil/Vedligehold) og oppetid de seneste 24 timer. Linjen opdateres hvert minut.
- Kun for brugere, der er logget ind og har accepteret reglerne (`/api/status` giver ellers 401). Appen spørger Uptime Kuma internt i Docker-netværket – Uptime Kuma åbnes ikke udefra.
- `STATUS_LINKS`: tekst vist under en monitor med knappen Kopiér, adskilt med `;` – `Monitornavn=tekst`. Navnet skal være monitorens navn på statussiden (store/små bogstaver ligegyldige).
- En hændelse (Incident) på statussiden i Uptime Kuma vises som besked i linjen; aktive vedligeholdelsesvinduer vises som "Planlagt vedligehold".
- **Fra 15. nov. 2026 er linjen aldrig foldet helt sammen:** der står altid "Driftstatus", en samlet tekst og en lampe med navn for hver tjeneste (Plex, Seerr, IPTV 1–3) – også på telefon. Knappen **Adresser og oppetid** (på telefon: **Adresser**) viser IPTV-adresserne og oppetiden. På computer er den foldet ud fra start. Ved problemer, en hændelse eller planlagt vedligehold skifter hele linjen farve (rød = nede, gul = ustabil, blå = vedligehold/besked) og folder sig ud af sig selv.
- Navnet i `STATUS_LINKS` sammenlignes uden mellemrum og tegn, så `IPTV 3`, `IPTV3` og `iptv-3` er samme monitor. Passer et navn ikke til nogen monitor, står det i loggen: `docker logs nyt 2>&1 | grep STATUS_LINKS`. Står der ingen adresse i `STATUS_LINKS`, bruges monitorens egen adresse, hvis "vis adresse" er slået til for den på statussiden i Uptime Kuma.
- Svarer Uptime Kuma ikke: "Driftstatus kan ikke hentes lige nu" (grå). Svaret gemmes i 30 sek., så Uptime Kuma spørges højst to gange i minuttet.
- Kontrol (feeder): `docker exec nyt python -c "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8080/health').read().decode())"` → `"status":true`.

## Tæller – hvem har været inde, og hvad har de set på (fra 15. nov. 2026)
Vises i **Fangarr › Guide** med rigtige navne fra Kunder (Tautulli). Kunderne ser ingenting til tælleren.
- **Hvad der gemmes:** login (Plex-login på en enhed), besøg (guiden åbnes efter mindst 30 minutters pause), læste afsnit (afsnittet har stået midt på skærmen i 5 sekunder) og søgeord (mindst 3 tegn, efter 1,5 sekunds pause). For hver: tidspunkt, Plex-id og brugernavn. **Ingen IP-adresser.**
- **Hvor:** én fil pr. dag i `/opt/nyt/data/statistik/` (fx `2026-11-15.jsonl`) plus `accepteret.json` (kopi af listen over accepterede regler). Filer ældre end `STAT_DAYS` (90) dage slettes automatisk.
- **Hvem tælles ikke:** konti i `STAT_EXCLUDE` (standard `Stream365`) – de får slet ikke tælle-scriptet, og intet om dem gemmes.
- Den gamle adresse `nyt.stream365.vip` sender videre til guiden, før noget tælles – ingen tælles dobbelt.
- Afsnit findes automatisk i siden: `<section id="…">` (overskriften i afsnittet bruges som navn), ellers overskrifter med id (`<h2 id="…">`). Søgefeltet er `<input type="search">` eller et felt med "søg" i navn/hjælpetekst. Siden selv skal ikke ændres.
- **Fangarr skal kunne læse mappen:** tilføj under `volumes:` i `/opt/fangarr/docker-compose.yml`: `- "/opt/nyt/data/statistik:/guide-stat:ro"` og kør `cd /opt/fangarr && docker compose up -d`.
- Se dagens hændelser (feeder): `tail -n 20 /opt/nyt/data/statistik/$(date +%F).jsonl`
- Slå tælleren fra: `STAT: "0"` i compose-filen og `cd /opt/nyt && docker compose up -d`. Slet alt, der er talt: `rm -r /opt/nyt/data/statistik`.

## Søgefeltet i toppen på telefon (fra 15. nov. 2026)
Guidens søgefelt lå kun inde i menuen, så det var gemt væk på telefon og smalle skærme (under 960 px), hvor menuen er foldet ind. Scriptet `soeg-i-toppen.py` flytter feltet op i toppen ved siden af "Menu" på de skærme; resultaterne vises som en liste under feltet. På computer er intet ændret.
- Kør (feeder): `python3 /opt/fangarr/nyt-login/soeg-i-toppen.py /opt/nyt/site/index.html` – ingen genstart. Scriptet tilføjer kun en blok før `</body>` og gemmer først en kopi som `/opt/nyt/index.html.før-soeg-<dato>`.
- Fortryd: samme kommando med `--fjern` til sidst.
- **Skal køres igen, hver gang en ny udgave af guiden er pakket ud i `/opt/nyt/site/`** – indtil ændringen er kommet med i guidens byggescript.

## Nyheder øverst i guiden (fra 21. nov. 2026)
Skrives i **Fangarr › Guide › Nyheder** (se Fangarrs LÆSMIG › Nyheder i guiden). Appen her viser dem bare.
- Hvert 30. sekund spørger appen Fangarr inde i Docker-netværket (`NEWS_URL`, standard `http://fangarr:8080/api/nyheder/guide`) og sender guidens afsnit med (`<section id>` + første overskrift i afsnittet, læst fra `/site/index.html`). Svaret – nyhederne, kontaktlinks og tegningen (JavaScript) – gemmes i `/opt/nyt/data/nyheder.json`, så nyhederne vises, også mens Fangarr genstarter.
- Alle HTML-sider får `<script src="/api/nyheder.js">` før `</body>` (ligesom driftlinjen). Scriptet henter `/api/nyheder` og sætter kortet ind under toppen og over guidens overskrift (`h1`), i sin egen skygge (shadow DOM). Pop-up'en lægges oven på siden. Ingen aktive nyheder = intet kort.
- Kun for brugere, der er logget ind og har accepteret reglerne (401 ellers). Appen vælger selv, hvem der ser hvad: nyhedens periode og "kun for nye brugere" (ud fra datoen i `accepteret.json`). Lukkede nyheder huskes i browseren (`localStorage`).
- Tælleren får hændelsen `news` med nyhedens id og `a` = `seen`, `click`, `popup`, `contact` eller `close`.
- Svarer Fangarr ikke, står der én linje i loggen ("Nyhederne kunne ikke hentes hos Fangarr …") og "Nyhederne hentes igen hos Fangarr", når det virker igen. Slå nyhederne fra: `NEWS: "0"` under `environment:` i `/opt/nyt/docker-compose.yml` og `cd /opt/nyt && docker compose up -d`.

## Køb i guiden – "Få flere ønsker" (fra 21. nov. 2026)
Kunden vælger selv pakke eller køber film og sæsoner. Fangarr regner beløbet ud, lægger det på næste betaling og retter Seerr (se Fangarrs LÆSMIG › Køb i guiden). Appen her viser bare arket og sender videre.
- Adresser for indloggede kunder: `GET /api/kob` (kundens pakke, købte ønsker og næste betaling), `POST /api/kob/tilbud` (hvad koster det) og `POST /api/kob/vaelg` (gem valget – kun fra guidens egen side). Appen sender **kun** Plex-id og brugernavn fra cookien til Fangarr (`KOB_URL`, standard `http://fangarr:8080/api/kob`) med headeren `X-Nyt-Token`.
- **Nøglen** står i filen `/opt/nyt/data/fangarr_token` (samme værdi som `NYT_TOKEN` i `/opt/fangarr/fangarr.env`, chmod 600). Uden filen er køb lukket: ingen knap i guiden, og `/api/kob` svarer 404. Filen læses igen, når den ændres – ingen genstart.
- Knappen "Se dine ønsker" sættes ind i guidens afsnit om Seerr af nyhedsscriptet, når Fangarr siger, at køb er åbent.

## Temaer – Mørk og Varm (fra 28. nov. 2026; Lys fjernet i 3.13.0)
- Under Min konto står "Udseende: Mørk · Varm". Kunden trykker, og guiden skifter med det samme. Valget gemmes på kundens konto og i browseren (`localStorage` `s365tema`). **Lys er fjernet 3. dec. 2026 (3.13.0):** kunder, der havde valgt Lys, får Mørk. **Mørk er standard** og ser ud præcis som før.
- Farver: Mørk (Biograf) #0B0C0E/mint #58D9AE · Varm (Espresso) #24201C/champagne #F0D39A.
- Sådan virker det (`app.py`, afsnittet "temaer"): når guiden sendes, laves nogle få faste farver i guidens stilark om til variabler (`#C9CFCD`, `#D3D8D6`, `#0E1012`, toppens baggrund og mint-tonerne – standardværdien er den gamle farve), og en lille `<style>` + `<script>` sættes ind før `</head>`, så temaet er på plads, før siden tegnes. Knapperne kommer fra `/api/tema.js` (sat ind før `</body>` som driftlinjen). `index.html` på disken røres ikke, så intet skal køres igen ved en ny udgave af guiden.
- Plakateksemplerne (`.poster`, `.chip`, `.player`) beholder de mørke farver, fordi de viser Plex-plakaterne.
- Driftlinjen læser variablerne `--d-*` (standard = de gamle farver).
- Slå fra: `TEMA: "0"` under `environment:` i `/opt/nyt/docker-compose.yml` og `cd /opt/nyt && docker compose up -d`.
- Bygger guidens byggescript nye faste farver ind i stilarket, kan de mangle i Varm – tilføj dem i `_TEMA_SWAP`.

## Min konto (fra 29. nov. 2026, Fangarr 2.6.0)
- Knappen **Min konto** står i toppen af guiden på telefon og øverst i menuen på computer. Den åbner kundens egne oplysninger: abonnement, næste betaling (med tillæg/fradrag), en opkrævning der venter, de seneste betalinger, Seerr-pakke og ønsker tilbage, de seneste ønsker fra Seerr med status, login til Plex og IPTV, henvisninger, dato for "Forstået" til reglerne og hjælp (Messenger/Telegram fra Fangarr › Guide › Nyheder › Indstillinger).
- Appen her spørger Fangarr internt på `/api/konto/mig` med samme nøgle som "Få flere ønsker" (`fangarr_token` = `NYT_TOKEN`) og sender kun den indloggede kundes Plex-id. Fangarr svarer kun med den kundes egne oplysninger.
- **Kodeord og IPTV-koder** er ikke med i oversigten. De hentes én ad gangen på `/api/konto/kode`, når kunden trykker **Vis** eller kopiér (højst 10 gange pr. 10 min.). Hver visning kommer på kundens tidslinje i Fangarr (aldrig selve koden).
- Følger temaerne (Mørk, Varm). Slå fra: `KONTO: "0"` under `environment:` i `/opt/nyt/docker-compose.yml`.
- **Fra 2.7.0:** knapperne **Henvis en ven**, **Meld en fejl** og **Ønsk en ændring** åbner en formular i vinduet. Appen her sender kun de udfyldte felter og kundens Plex-id videre til Fangarr (`POST /api/konto/send/<ven|fejl|aendring>`, kun fra samme side). Kunden ser status og Jespers svar i Min konto. "Kunde siden" og IPTV-udløb vises ikke længere. Under "Mine ønsker" kan kunden **fjerne** et ønske, der endnu ikke hentes (`POST /api/konto/fjern`, bekræftes i vinduet først).

## Afsnittet "Bedste billede" med 4K (fra 29. nov. 2026)
- (Fra 29. nov. senere: står nu direkte i `guide.html` – udskiftningen ved visning er fjernet.) Før:: Fjernkvalitet **Maksimum** til 4K-tv og **1080p (20 Mbps)** til andre skærme, en ny boks "Film i 4K" (lilla stribe og 4K-fane fra plakattema v17, Afspil version › 1080p, download i 1080p) og et nyt speedometer-ikon i menuen (det gamle så skåret over ud).
- Findes `<section id="kvalitet">` ikke i en ny udgave af guiden, ændres intet. Når byggescriptet har fået den nye tekst, kan det slås fra med `KVALITET: "0"` under `environment:` i `/opt/nyt/docker-compose.yml`.

## Guidens tekst ligger i repoet (fra 29. nov. 2026)
- **`nyt-login/guide.html` er guiden.** Den bygges med ind i appen (Dockerfile) og vises i stedet for `index.html` i `/opt/nyt/site/`. Billeder (`img/`) og `_regler.json` ligger stadig i `/opt/nyt/site/`.
- Rettes guiden, rettes `guide.html` her og installeres som alt andet: `./opdater.sh` og `docker compose up -d --build` i `/opt/nyt`. Der skal ikke længere pakkes en zip ud eller køres scripts (`soeg-i-toppen.py` og plakat-scriptet er allerede bagt ind).
- Tilbage til den gamle måde: `GUIDE: "site"` under `environment:` i `/opt/nyt/docker-compose.yml`.
- Startede som en kopi af guiden pr. 28. nov. (sha256 `e8d9b5d3…`) og blev 29. nov. rettet efter gennemgangen i `claude/guide-gennemgang.md` (Seerr-pakker uden gratis ønsker, plakater med sidestriber og serier, Anbefalet, Min konto, Bedste billede med 4K, Nyt siden sidst m.m.).
- `window.S365Konto.open()` åbner Min konto (bruges af knapperne "Åbn Min konto" i guiden).


## Find og ønsk (Fangarr 2.8.0)

Søgefelt øverst på hver side, et "NYT I GUIDEN"-kort på forsiden og en flydende "Ønsk en film"-knap. Det hele åbner et vindue, hvor kunden søger, ser et kort med alt om titlen og ønsker med ét tryk. Efter ønsket tæller tiden til Plex ned (timer:minutter:sekunder), og den rettes hvert 30. sekund, mens vinduet er åbent. Guiden kalder `/api/find/*`, som sendes videre til Fangarr med `NYT_TOKEN`. Koden ligger i `find_js.py`. Slå fra: `FIND: "off"` under `environment:`.
