"""Buddys katalog: de 60 punkter med definitioner (katalogversion 5). Version 2 blev godkendt af Jesper 4. dec. 2026 kl. 19:16.

Version 3 (3.17.0): TMDB har slet ikke genrerne Thriller, Gys og Romantik for serier – de tre afgøres derfor også af AI'en for serier.

Version 4 (3.17.1, godkendt af Jesper 4. dec. 2026 kl. 22:25): "Kendte titler", "Mindre kendte titler", "Højt bedømt" og "Kult" er ikke
længere smagspunkter. TMDB's stemmetal måler ikke, om en nordisk titel er kendt (halvdelen af de nordiske film har 6 stemmer eller færre),
og kendt/bedømt/kult er en titels ry, ikke en smag. I stedet: Western, Musik, Historisk og Krig hver for sig, Krimi og Mysterie hver for sig.
Kult og "Kendt i Danmark" mærkes af AI'en i et lag for sig (EKSTRA), og "kendt eller overset" bliver én indstilling pr. profil (UDBREDELSE).

Version 5 (3.18.2, godkendt af Jesper 4. dec. 2026 kl. 23:33, efter første modeltest og gennemgang hos Gemini og ChatGPT): eksempler i
definitionerne af Grafisk vold, Fremtid/rummet og Hæsblæsende, og en regel om enkeltscener for indholdsadvarslerne. Haiku satte Grafisk vold
til 0,6 på Inception og Jagten (så de ville blive spærret), kaldte The Walking Dead fremtid og overså en advarsel i Pulp Fiction.

Dokumentet claude/buddy-katalog.md i projektet er forlægget. Ændres en definition, et navn eller en regel her,
skal KATALOG_VERSION tælles op – så kan titlerne mærkes om (etape 1c).

kilde:  tmdb = Fangarr regner selv ud fra TMDB · ai = AI'en mærker · tmdb+ai = begge
serie:  True = for serier afgør AI'en punktet (TMDB slår genrerne sammen for serier)
rolle:  S = smag · F = format · O = opdagelse · G = grænse (vises ikke for kunden)
"""

KATALOG_VERSION = 5
SKALA = (0, 0.3, 0.6, 1)          # eller None = "ved ikke"
SPAER_FRA = 0.6                   # "vis mig aldrig" skjuler en titel fra denne værdi
SPAER_FRA_BARN = 0.3              # … og fra denne på børneprofiler (også ved "ved ikke")

GRUPPER = [
    ("genrer", "Genrer"),
    ("stemning", "Stemning og tone"),
    ("tempo", "Tempo og oplevelse"),
    ("miljo", "Miljø og tid"),
    ("form", "Form og sprog"),
    ("graenser", "Grænser"),
]


def _p(key, gruppe, navn, kilde, rolle, regel, serie=False):
    return {"key": key, "gruppe": gruppe, "navn": navn, "kilde": kilde, "rolle": rolle, "regel": regel, "serie_ai": serie}


PUNKTER = [
    # 1. Genrer (18)
    _p("action", "genrer", "Action", "tmdb", "S", "TMDB-genren Action", True),
    _p("eventyr", "genrer", "Eventyr", "tmdb", "S", "TMDB-genren Eventyr", True),
    _p("komedie", "genrer", "Komedie", "tmdb", "S", "TMDB-genren Komedie"),
    _p("drama", "genrer", "Drama", "tmdb", "S", "TMDB-genren Drama"),
    _p("scifi", "genrer", "Sci-fi", "tmdb", "S", "TMDB-genren Science fiction", True),
    _p("fantasy", "genrer", "Fantasy", "tmdb", "S", "TMDB-genren Fantasy", True),
    _p("krimi", "genrer", "Krimi", "tmdb", "S", "TMDB-genren Krimi"),
    _p("mysterie", "genrer", "Mysterie", "tmdb", "S", "TMDB-genren Mysterie"),
    _p("thriller", "genrer", "Thriller", "tmdb", "S", "TMDB-genren Thriller (film). TMDB har ikke genren for serier", True),
    _p("gys", "genrer", "Gys", "tmdb", "S", "TMDB-genren Gys (film). TMDB har ikke genren for serier", True),
    _p("romantik", "genrer", "Romantik", "tmdb", "S", "TMDB-genren Romantik (film). TMDB har ikke genren for serier", True),
    _p("dokumentar", "genrer", "Dokumentar", "tmdb", "S", "TMDB-genren Dokumentar"),
    _p("historisk", "genrer", "Historisk", "tmdb", "S", "TMDB-genren Historie (film). TMDB har ikke genren for serier", True),
    _p("krig", "genrer", "Krig", "tmdb", "S", "TMDB-genren Krig (film). Serier: har serien TMDB's sammenlagte genre \"Krig og politik\", afgør AI'en punktet", True),
    _p("western", "genrer", "Western", "tmdb", "S", "TMDB-genren Western"),
    _p("musik", "genrer", "Musik", "tmdb", "S", "TMDB-genren Musik (film). TMDB har ikke genren for serier", True),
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
       "Højt tempo og hele tiden noget på spil, set over hele titlen. En langsom titel med en intens slutning er ikke hæsblæsende. "
       "En spændende titel med langsom opbygning er heller ikke hæsblæsende (fx Breaking Bad: højst 0,3)."),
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
       "Handlingen foregår i fremtiden, hovedsageligt i rummet eller i en verden, der teknologisk ligger foran vores. Opdigtede verdener uden for vores tid får 0. "
       "En katastrofe i vores egen tid, fx en epidemi eller zombier, er ikke fremtid."),
    # 5. Form og sprog (10)
    _p("film", "form", "Film", "tmdb", "F", "Titlen er en film"),
    _p("serie", "form", "Serie", "tmdb", "F", "Titlen er en serie"),
    _p("miniserie", "form", "Miniserie", "tmdb", "F", "TMDB kalder den en miniserie, eller den er afsluttet med én sæson og højst 10 afsnit"),
    _p("lang_serie", "form", "Lang serie", "tmdb", "F", "Mindst 30 afsnit, eller mindst 3 sæsoner og mindst 20 afsnit"),
    _p("animation", "form", "Animation", "tmdb", "F", "TMDB-genren Animation"),
    _p("kort_spilletid", "form", "Kort spilletid", "tmdb", "F", "Film under 90 minutter"),
    _p("lang_spilletid", "form", "Lang spilletid", "tmdb", "F", "Film over 140 minutter"),
    _p("andre_sprog", "form", "Andre ikke-engelske sprog", "tmdb", "F", "Originalsproget er hverken engelsk eller nordisk"),
    _p("aeldre", "form", "Ældre titler (før 1990)", "tmdb", "O", "Film: premieredato før 1990. Serier: første afsnit sendt før 1990"),
    _p("ny", "form", "Ny (seneste 5 år)", "tmdb", "O", "Film: premieredato. Serier: datoen for første afsnit. Regnes om hver nat"),
    # 6. Grænser (6)
    _p("vold", "graenser", "Grafisk vold", "ai", "G",
       "Volden vises tydeligt: blod, kvæstelser, tortur eller drab i nærbillede. Ikke vold, der kun antydes eller sker uden for billedet. "
       "0,3 = få, korte voldsscener, eller vold uden blod og kvæstelser i nærbillede (fx Inception, Jagten). "
       "0,6 = gentagen, tydelig vold med blod og kvæstelser (fx Gladiator). "
       "1 = grafisk vold er gennemgående og en del af titlens udtryk (fx Kill Bill, The Walking Dead)."),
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
              "Thriller, Gys, Romantik, Historisk og Musik findes slet ikke som genrer for serier hos TMDB, så dem vurderer AI'en altid for serier. "
              "Krimi, Mysterie og Western har TMDB for både film og serier.",
    "stemning": "Mørk/dyster = atmosfæren · Alvorlig = hvordan emnet behandles · Rørende = den følelsesmæssige oplevelse · Tung/deprimerende = indhold, der tynger bagefter.",
    "miljo": "Nordisk og Britisk/irsk er, hvor titlen kommer fra. Storby, Småby og Natur er det fysiske miljø. De tre sidste er tiden. Flere kan gælde for samme titel.",
    "form": "En titel behøver ikke ramme noget: film mellem 90 og 140 minutter får hverken Kort eller Lang spilletid. Mangler TMDB spilletid, sprog eller dato, bliver punktet \"ved ikke\".",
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
                 "At emnet ikke er nævnt i TMDB-teksten, er ikke grundlag for 0; så er svaret \"ved ikke\". "
                 "Tænk på kendte enkeltscener. Én tydelig scene giver 0,3; er scenen lang, central eller særligt voldsom, giver den 0,6. "
                 "Kender du titlen godt og ved, at emnet ikke forekommer, er svaret 0.")

# Mærker for sig (katalogversion 4): AI'en sætter dem sammen med de andre, men de er ikke smagspunkter og tæller ikke i profilen.
EKSTRA = [
    {"key": "kult", "navn": "Kult", "brug": "Kan nævnes i Buddys begrundelse. Tæller ikke i smagsprofilen.",
     "regel": "Titlen har en trofast fanskare og omtales som kult, typisk fordi den er skæv, overset ved premieren eller citeret igen og igen. "
              "\"Ved ikke\", hvis du ikke kender titlens ry."},
    {"key": "kendt_dk", "navn": "Kendt i Danmark", "brug": "Gemmes kun. Bruges ikke i nogen beregning, før en test har vist, at mærket er til at stole på.",
     "regel": "Kun nordiske titler. Hvor kendt titlen er blandt almindelige danske seere – ikke blandt filmkendere og ikke i udlandet. "
              "1 = noget de fleste voksne danskere kender, fx Olsen-banden, Matador eller Klovn. 0,6 = kendt af mange, fx en biografsucces eller en serie i bedste sendetid. "
              "0,3 = kendt af et mindre publikum. 0 = næsten ingen kender den. \"Ved ikke\" ved den mindste tvivl."},
]
EKSTRA_NOTE = ("TMDB's stemmetal siger ikke, om en nordisk titel er kendt: halvdelen af de nordiske film i biblioteket har 6 stemmer eller færre. "
               "Derfor er kendt, bedømt og kult ikke smagspunkter.")

# "Kendt eller overset?": én indstilling pr. profil (startspørgsmålet "Hvilke film og serier foretrækker du at opdage?"), som kun kunden selv ændrer.
# Grænserne er faste: sat én gang ud fra biblioteket 4. dec. 2026 og regnes ikke om af sig selv (så skifter titler ikke mærke uden grund).
# Ændres de, tælles UDBREDELSE_VERSION op. Gælder kun ikke-nordiske titler; nordiske har ingen brugbare tal hos TMDB.
UDBREDELSE_VERSION = 1
UDBREDELSE = {"movie": {"kendt": 5000, "overset": 250}, "tv": {"kendt": 1200, "overset": 30}}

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
SERIE_ALTID_AI = ("thriller", "gys", "romantik", "historisk", "musik")
# … og disse kun, når serien har TMDB's sammenlagte genre (ellers er de 0): punkt → TMDB's genre-id for serier
SERIE_SAMMENLAGT = {"action": 10759, "eventyr": 10759, "scifi": 10765, "fantasy": 10765, "krig": 10768}
