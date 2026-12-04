"""Buddys katalog: de 60 punkter med definitioner (katalogversion 2, godkendt af Jesper 4. dec. 2026 kl. 19:16).

Version 3 (3.17.0): TMDB har slet ikke genrerne Thriller, Gys og Romantik for serier – de tre afgøres derfor også af AI'en for serier.

Dokumentet claude/buddy-katalog.md i projektet er forlægget. Ændres en definition, et navn eller en regel her,
skal KATALOG_VERSION tælles op – så kan titlerne mærkes om (etape 1c).

kilde:  tmdb = Fangarr regner selv ud fra TMDB · ai = AI'en mærker · tmdb+ai = begge
serie:  True = for serier afgør AI'en punktet (TMDB slår genrerne sammen for serier)
rolle:  S = smag · F = format · O = opdagelse · G = grænse (vises ikke for kunden)
"""

KATALOG_VERSION = 3
SKALA = (0, 0.3, 0.6, 1)          # eller None = "ved ikke"
SPAER_FRA = 0.6                   # "vis mig aldrig" skjuler en titel fra denne værdi
SPAER_FRA_BARN = 0.3              # … og fra denne på børneprofiler (også ved "ved ikke")

GRUPPER = [
    ("genrer", "Genrer"),
    ("stemning", "Stemning og tone"),
    ("tempo", "Tempo og oplevelse"),
    ("miljo", "Miljø og tid"),
    ("form", "Form og sprog"),
    ("popularitet", "Popularitet og bedømmelse"),
    ("graenser", "Grænser"),
]


def _p(key, gruppe, navn, kilde, rolle, regel, serie=False):
    return {"key": key, "gruppe": gruppe, "navn": navn, "kilde": kilde, "rolle": rolle, "regel": regel, "serie_ai": serie}


PUNKTER = [
    # 1. Genrer (14)
    _p("action", "genrer", "Action", "tmdb", "S", "TMDB-genren Action", True),
    _p("eventyr", "genrer", "Eventyr", "tmdb", "S", "TMDB-genren Eventyr", True),
    _p("komedie", "genrer", "Komedie", "tmdb", "S", "TMDB-genren Komedie"),
    _p("drama", "genrer", "Drama", "tmdb", "S", "TMDB-genren Drama"),
    _p("scifi", "genrer", "Sci-fi", "tmdb", "S", "TMDB-genren Science fiction", True),
    _p("fantasy", "genrer", "Fantasy", "tmdb", "S", "TMDB-genren Fantasy", True),
    _p("krimi", "genrer", "Krimi/mysterie", "tmdb", "S", "TMDB-genrerne Krimi eller Mysterie"),
    _p("thriller", "genrer", "Thriller", "tmdb", "S", "TMDB-genren Thriller (film). TMDB har ikke genren for serier", True),
    _p("gys", "genrer", "Gys", "tmdb", "S", "TMDB-genren Gys (film). TMDB har ikke genren for serier", True),
    _p("romantik", "genrer", "Romantik", "tmdb", "S", "TMDB-genren Romantik (film). TMDB har ikke genren for serier", True),
    _p("dokumentar", "genrer", "Dokumentar", "tmdb", "S", "TMDB-genren Dokumentar"),
    _p("historisk_krig", "genrer", "Historisk/krig", "tmdb", "S", "Film: TMDB-genrerne Historie eller Krig", True),
    _p("sand_historie", "genrer", "Sand historie/biografi", "tmdb+ai", "S",
       "En fast liste af TMDB-nøgleord (sand historie, biografi), eller AI'en vurderer, at titlen bygger på virkelige personer eller begivenheder."),
    _p("familie", "genrer", "Familie", "tmdb", "S", "TMDB-genrerne Familie eller (serier) Børn"),
    # 2. Stemning og tone (8)
    _p("moerk", "stemning", "Mørk/dyster", "ai", "S",
       "Atmosfæren er dyster, kold, kynisk eller præget af vedvarende ubehag. Gælder den følelsesmæssige tone, ikke at billederne er mørke. "
       "En titel kan være mørk uden at være deprimerende, fx en mørk krimi, der stadig er underholdende."),
    _p("feelgood", "stemning", "Feel-good/varm", "ai", "S",
       "Man bliver i godt humør. Varme mellem personerne og en grundlæggende optimistisk tone, også selv om der er modgang undervejs."),
    _p("spaending", "stemning", "Spændingsfyldt", "ai", "S",
       "Titlen holder én på kanten af sædet: fare, tidspres eller uvished bærer oplevelsen. Gælder nerve, ikke mængden af action."),
    _p("roerende", "stemning", "Rørende", "ai", "S",
       "Titlen fremkalder medfølelse, sorg, glæde, kærlighed eller stærk tilknytning til personerne. Rørende er ikke det samme som trist. "
       "Høj værdi, når det følelsesmæssige engagement er en væsentlig del af oplevelsen."),
    _p("alvorlig", "stemning", "Alvorlig", "ai", "S",
       "Emnet behandles alvorligt, og den overordnede tone er alvorlig. Enkelte humoristiske scener trækker ikke ned."),
    _p("satire", "stemning", "Tør/satirisk humor", "ai", "S",
       "Humoren er underspillet, ironisk eller satirisk og gør grin med samfund, magt eller mennesker. Ikke falde-på-halen-humor."),
    _p("absurd", "stemning", "Skæv/absurd", "ai", "S",
       "Titlen er bevidst mærkelig, surrealistisk eller absurd i handling, personer eller stil."),
    _p("romantisk", "stemning", "Romantisk", "ai", "S",
       "Kærlighed og tiltrækning fylder i stemningen, også når genren ikke er romantik."),
    # 3. Tempo og oplevelse (10)
    _p("langsom", "tempo", "Langsomt/fordybende", "ai", "S",
       "Rolige scener og tid til stemning; handlingen udvikler sig langsomt, og det er meningen. Vurder det overordnede tempo, ikke enkelte sekvenser."),
    _p("haesblaesende", "tempo", "Hæsblæsende", "ai", "S",
       "Højt tempo og hele tiden noget på spil, set over hele titlen. En langsom titel med en intens slutning er ikke hæsblæsende."),
    _p("overraskelser", "tempo", "Drevet af overraskelser", "ai", "S",
       "Gåder, afsløringer og uforudsigelighed er en bærende del af fortællingens opbygning. At titlen er en thriller eller en krimi er ikke nok i sig selv. "
       "Bedøm kun, at titlen har det – nævn aldrig hvad."),
    _p("dialog", "tempo", "Dialogtung", "ai", "S",
       "Samtaler bærer historien. Meget foregår i replikker frem for handling og billeder."),
    _p("jordnaer", "tempo", "Realistisk/jordnær", "ai", "S",
       "Personer, dialog og konflikter er troværdige; personerne reagerer naturligt, og handlingen bygger ikke på urimelige tilfældigheder eller overdrevne løsninger. "
       "Gælder fortællemåden, ikke universet: en titel i rummet kan godt være jordnær."),
    _p("visuel", "tempo", "Visuel oplevelse", "ai", "S",
       "Billeder, effekter, scenografi eller landskaber er en hovedgrund til at se titlen. \"Ved ikke\", når der er for lidt at gå ud fra."),
    _p("kraevende", "tempo", "Mentalt krævende", "ai", "S",
       "Kræver opmærksomhed: mange personer, flere tidslinjer, komplekse ideer eller en handling, man skal tænke over."),
    _p("let", "tempo", "Let underholdning", "ai", "S",
       "Nem at følge og afslappende at se. Handler om, hvor let titlen er at følge, ikke om kvaliteten."),
    _p("karakter", "tempo", "Karakterdrevet", "ai", "S",
       "Personernes udvikling og indbyrdes forhold er vigtigere end plottet."),
    _p("antihelt", "tempo", "Antihelt/moralsk gråzone", "ai", "S",
       "En eller flere af de centrale personer gør forkerte eller tvivlsomme ting, eller titlen har ingen klare helte og skurke. Bipersoner tæller ikke."),
    # 4. Miljø og tid (8)
    _p("nordisk", "miljo", "Nordisk", "tmdb", "S",
       "1, hvis originalsproget er dansk, svensk, norsk, finsk eller islandsk (uanset produktionsland). 0,6, hvis originalsproget er et andet, "
       "men mindst ét produktionsland er Danmark, Sverige, Norge, Finland eller Island. Ellers 0."),
    _p("britisk", "miljo", "Britisk/irsk", "tmdb", "S", "Produktionslandet er Storbritannien eller Irland"),
    _p("storby", "miljo", "Storby", "ai", "S", "En stor by præger fortællingen som helhed."),
    _p("smaaby", "miljo", "Småby/landet", "ai", "S", "En lille by, en landsby eller livet på landet præger fortællingen som helhed."),
    _p("natur", "miljo", "Natur/vildmark", "ai", "S",
       "Naturen er en vigtig del af fortællingen: bjerge, hav, skov, ødemark. En enkelt scene i en skov tæller ikke."),
    _p("historisk_tid", "miljo", "Historisk tid", "ai", "S",
       "Handlingen foregår i en tydeligt tidligere periode end den, titlen blev lavet i, normalt før 1980. Opdigtede verdener uden for vores tid får 0."),
    _p("nutid", "miljo", "Nutid", "ai", "S",
       "Handlingen foregår i den virkelige verden omkring den tid, titlen blev lavet. Opdigtede verdener uden for vores tid får 0."),
    _p("fremtid", "miljo", "Fremtid/rummet", "ai", "S",
       "Handlingen foregår i fremtiden, hovedsageligt i rummet eller i en verden, der teknologisk ligger foran vores. Opdigtede verdener uden for vores tid får 0."),
    # 5. Form og sprog (10)
    _p("film", "form", "Film", "tmdb", "F", "Titlen er en film"),
    _p("serie", "form", "Serie", "tmdb", "F", "Titlen er en serie"),
    _p("miniserie", "form", "Miniserie", "tmdb", "F", "TMDB kalder den en miniserie, eller den er afsluttet med én sæson og højst 10 afsnit"),
    _p("lang_serie", "form", "Lang serie", "tmdb", "F", "Mindst 30 afsnit, eller mindst 3 sæsoner og mindst 20 afsnit"),
    _p("animation", "form", "Animation", "tmdb", "F", "TMDB-genren Animation"),
    _p("kort_spilletid", "form", "Kort spilletid", "tmdb", "F", "Film under 100 minutter"),
    _p("lang_spilletid", "form", "Lang spilletid", "tmdb", "F", "Film over 140 minutter"),
    _p("andre_sprog", "form", "Andre ikke-engelske sprog", "tmdb", "F", "Originalsproget er hverken engelsk eller nordisk"),
    _p("aeldre", "form", "Ældre titler (før 1990)", "tmdb", "O", "Film: premieredato før 1990. Serier: første afsnit sendt før 1990"),
    _p("ny", "form", "Ny (seneste 5 år)", "tmdb", "O", "Film: premieredato. Serier: datoen for første afsnit. Regnes om hver nat"),
    # 6. Popularitet og bedømmelse (4)
    _p("kendt", "popularitet", "Kendte titler", "tmdb", "O", "Film: mindst 5.000 stemmer hos TMDB. Serier: mindst 1.500 stemmer"),
    _p("mindre_kendt", "popularitet", "Mindre kendte titler", "tmdb", "O",
       "Film: under 500 stemmer hos TMDB. Serier: under 150 stemmer. Gælder ikke titler, der er under 1 år gamle"),
    _p("hoejt_bedoemt", "popularitet", "Højt bedømt", "tmdb", "O",
       "Film: mindst 7,8 med mindst 1.000 stemmer. Serier: mindst 8,0 med mindst 300 stemmer"),
    _p("kult", "popularitet", "Kult", "ai", "O",
       "Titlen har en trofast fanskare og omtales som kult, typisk fordi den er skæv, overset ved premieren eller citeret igen og igen. "
       "\"Ved ikke\", hvis du ikke kender titlens ry."),
    # 7. Grænser (6)
    _p("vold", "graenser", "Grafisk vold", "ai", "G",
       "Volden vises tydeligt: blod, kvæstelser, tortur eller drab i nærbillede. Ikke vold, der kun antydes eller sker uden for billedet."),
    _p("uhygge", "graenser", "Uhygge/chok", "ai", "G",
       "Titlen vil skræmme: uhyggelig stemning, vedvarende ubehag, pludselige forskrækkelser, overnaturlige trusler eller psykisk terror. Gælder også titler, der ikke er gys."),
    _p("tung", "graenser", "Tung/deprimerende", "ai", "G",
       "Indholdet er følelsesmæssigt belastende, eller tonen er gennemgående håbløs og nedtrykkende, så det tynger bagefter. "
       "Et alvorligt emne alene er ikke nok; sygdom eller krig fortalt håbefuldt giver lav værdi."),
    _p("sex", "graenser", "Nøgenhed og seksuelt indhold", "ai", "G",
       "Nøgenhed, seksuelle situationer eller sexscener, der vises tydeligt. Ikke kys og antydninger."),
    _p("sprog", "graenser", "Groft sprog", "ai", "G",
       "Bandeord eller groft og nedsættende sprog, vurderet efter hvor ofte og hvor groft, set over hele titlen. En enkelt grov replik giver ikke en høj værdi."),
    _p("familievenlig", "graenser", "Familievenlig", "ai", "G",
       "Indhold og tone egner sig overvejende til, at børn og voksne ser sammen. En smagsbeskrivelse, ikke en garanti for, at titlen passer til et barn i en bestemt alder."),
]
for _i, _x in enumerate(PUNKTER, 1):
    _x["nr"] = _i

GRUPPE_NOTE = {
    "genrer": "For film: 1, hvis titlen har genren hos TMDB, ellers 0. For serier har TMDB kun de sammenlagte genrer \"Action og eventyr\", "
              "\"Sci-fi og fantasy\" og \"Krig og politik\" – har en serie en af dem, vurderer AI'en punkterne hver for sig. "
              "Thriller, Gys og Romantik findes slet ikke som genrer for serier hos TMDB, så dem vurderer AI'en altid for serier.",
    "stemning": "Mørk/dyster = atmosfæren · Alvorlig = hvordan emnet behandles · Rørende = den følelsesmæssige oplevelse · Tung/deprimerende = indhold, der tynger bagefter.",
    "miljo": "Nordisk og Britisk/irsk er, hvor titlen kommer fra. Storby, Småby og Natur er det fysiske miljø. De tre sidste er tiden. Flere kan gælde for samme titel.",
    "form": "En titel behøver ikke ramme noget: film mellem 100 og 140 minutter får hverken Kort eller Lang spilletid. Mangler TMDB spilletid, sprog eller dato, bliver punktet \"ved ikke\".",
    "popularitet": "Tallene er udgangspunkt og sættes endeligt, når vi har set dine egne titler. Punkterne måler, hvor mange der har stemt, og hvad de gav – ikke om en titel var et hit eller har vundet priser.",
    "graenser": "Vurderes samlet efter hvor tydeligt det vises, hvor ofte og hvor centralt det er. En enkelt kort scene giver højst 0,3. "
                "\"Vis mig aldrig\" skjuler en titel fra 0,6 – på børneprofiler fra 0,3 og ved \"ved ikke\". Børnebeskyttelsen ligger i aldersmærket, ikke i Familievenlig.",
}

# Indholdsadvarsler: et lag for sig (Jesper 4. dec. kl. 19:16). Ikke en del af de 60 punkter, påvirker ikke smagen, vises ikke for kunderne endnu.
ADVARSLER = [
    {"key": "misbrug", "navn": "Stoffer og misbrug", "regel": "Stoffer, alkoholmisbrug, afhængighed og misbrug af medicin."},
    {"key": "selvskade", "navn": "Selvmord og selvskade", "regel": "Selvmord, selvmordsforsøg og selvskade."},
    {"key": "overgreb", "navn": "Seksuelle overgreb", "regel": "Seksuelle overgreb, tvang og seksuel udnyttelse."},
    {"key": "dyr", "navn": "Vold mod dyr", "regel": "Mishandling af og vold mod dyr."},
    {"key": "had", "navn": "Diskrimination og had", "regel": "Racisme, homofobi, hadtale og anden diskrimination."},
]
ADVARSEL_NOTE = ("Der mærkes på, om emnet vises eller fylder i titlen – ikke på om titlen støtter eller fordømmer det. "
                 "At emnet ikke er nævnt i TMDB-teksten, er ikke grundlag for 0; så er svaret \"ved ikke\".")

AI_REGLER = [
    "Bedøm hvert punkt for sig. En høj værdi på ét punkt må ikke trække andre med op.",
    "Brug kun værdierne 0 · 0,3 · 0,6 · 1 eller \"ved ikke\".",
    "0 betyder, at du har grundlag for at sige, at egenskaben ikke er der. Har du for lidt at gå ud fra, er svaret \"ved ikke\".",
    "Udfyld ikke for enhver pris. \"Ved ikke\" er bedre end et gæt.",
    "Angiv dit kendskab til titlen fra 0 til 1. Er det under 0,4, må du kun udfylde det, der kan læses direkte af TMDB-materialet.",
    "Vurder titlens samlede karakter. En enkelt scene afgør ikke en værdi.",
    "En serie vurderes som helhed, ikke ud fra ét afsnit eller én sæson.",
    "Ingen spoilere i beskrivelsen: ikke slutning, vendinger, hvem der dør eller skjulte identiteter.",
    "Familievenlig er aldrig en garanti for, at en titel egner sig til et bestemt barn.",
    "Svar kun i det faste skema. Alt andet er et ugyldigt svar.",
]


def ai_keys(kind="movie"):
    """Nøglerne på de punkter, AI'en skal mærke for en film ('movie') eller en serie ('tv')."""
    return [p["key"] for p in PUNKTER if "ai" in p["kilde"] or (kind == "tv" and p["serie_ai"])]

# Serier: disse genrepunkter afgør AI'en altid (TMDB har ikke genren for serier) …
SERIE_ALTID_AI = ("thriller", "gys", "romantik")
# … og disse kun, når serien har TMDB's sammenlagte genre (ellers er de 0): punkt → TMDB's genre-id for serier
SERIE_SAMMENLAGT = {"action": 10759, "eventyr": 10759, "scifi": 10765, "fantasy": 10765, "historisk_krig": 10768}
