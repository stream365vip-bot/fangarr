"""Det kan Buddy – ÉN liste, der bruges tre steder (Fangarr 3.51.0):
1. forslagene på Buddys startskærm i guiden (find_js.py),
2. afsnittet "Spørg Buddy" i guiden (guide.html, mellem de to buddy-kan-mærker),
3. Buddys egne opslag i vejledningerne (app/buddy/vejledninger.json).

Får Buddy en ny funktion, skal den skrives her. Kør derefter:  python3 scripts/buddy_vejledninger.py
Testen test_67 fejler, hvis et af Buddys opslag (chat.VAERKTOEJER) ikke står under "vaerktoejer" i listen,
eller hvis afsnittet i guiden ikke passer til listen. Så kan ændringen ikke flettes, før guiden er opdateret.
"""
import html

BUDDY_KAN = [
    {"id": "find", "ikon": "heart", "titel": "Find noget at se", "eksempel": "noget hyggeligt på under to timer",
     "tekst": "Skriv, hvad du har lyst til: stemning, længde, dansk tale, noget til børnene eller hvad den skal handle om. Buddy foreslår titler, der ligger på Stream365, og springer det over, husstanden allerede har set. Er der for lidt om et emne, viser Buddy også titler, du kan ønske.",
     "vaerktoejer": ["soeg_bibliotek"], "forrest": True,
     "eksempler": ["noget hyggeligt på under to timer", "en spændende dansk krimiserie", "en sjov film vi kan se med børnene", "noget feelgood til i aften",
                   "en kort serie vi kan nå i weekenden", "en nervepirrende thriller", "noget der ligner Breaking Bad", "en julefilm med dansk tale",
                   "en film med god musik", "en film om en skattejagt", "noget med tidsrejser", "overrask mig"]},
    {"id": "har", "ikon": "soeg", "titel": "Har I den?", "eksempel": "har I alle Harry Potter-filmene?",
     "tekst": "Spørg efter en titel, en filmserie eller en skuespiller. Ligger titlen ikke på Stream365, kan du ønske den direkte fra svaret.",
     "vaerktoejer": ["tjek_titel", "med_person"],
     "eksempler": ["har I alle Harry Potter-filmene?", "har I den nyeste sæson af The Bear?", "film med Mads Mikkelsen", "ligger Ringenes Herre herinde?",
                   "noget Christopher Nolan har instrueret"]},
    {"id": "husk", "ikon": "spm", "titel": "Kan du ikke huske titlen?", "eksempel": "den med manden, der vågner til den samme dag igen og igen",
     "tekst": "Beskriv handlingen, så godt du kan. Buddy gætter titlen og ser efter, om den ligger på Stream365.",
     "vaerktoejer": ["tjek_titel"],
     "eksempler": ["den med manden, der vågner til den samme dag igen og igen", "den danske film med fire lærere, der drikker", "serien om kemilæreren, der laver stoffer",
                   "filmen hvor han sidder fast på Mars og dyrker kartofler", "den gamle film med kæmpehajen ved stranden"]},
    {"id": "hjaelp", "ikon": "plus", "titel": "Hjælp, når noget driller", "eksempel": "billedet hakker på mit tv",
     "tekst": "Buddy slår op i guiden her og giver dig trinene. Er det en fejl på én bestemt titel, laver Buddy en fejlmelding, som du selv sender med ét tryk.",
     "vaerktoejer": ["hjaelp", "fejl_udkast"],
     "eksempler": ["billedet hakker på mit tv", "der er ingen danske tekster", "hvordan ønsker jeg en film?", "hvordan fjerner jeg Plex' reklamer?",
                   "lyden passer ikke til billedet"]},
    {"id": "konto", "ikon": "konto", "titel": "Din konto", "eksempel": "hvor mange point har jeg?",
     "tekst": "Spørg til dine point, dine ønsker og din næste betaling. Buddy kan kun se din egen konto.",
     "vaerktoejer": ["konto"],
     "eksempler": ["hvor mange point har jeg?", "hvornår er min næste betaling?", "hvad har jeg ønsket?"]},
    {"id": "ven", "ikon": "smil", "titel": "Henvis en ven", "eksempel": "min ven vil gerne på Stream365",
     "tekst": "Kontoen er til din egen husstand. Vil en ven eller et familiemedlem med, får de deres egen konto med første måned gratis. Buddy åbner formularen for dig.",
     "vaerktoejer": ["ny_bruger"],
     "eksempler": ["min ven vil gerne på Stream365", "kan min søster få sin egen konto?", "hvordan henviser jeg en ven?"]},
]

KAN_IKKE = ["Buddy kan ikke købe, ønske eller ændre noget for dig. Det gør du selv med knapperne i svaret.",
            "Buddy kender kun film, serier, Stream365, Plex og din egen konto. Alt andet siger den pænt nej til.",
            "Buddy ved intet om andre brugere.",
            "Buddy kan tage fejl. Er du i tvivl, så meld en fejl under Min konto, så svarer et menneske."]

GODT_AT_VIDE = ["Det, du skriver til Buddy, sendes til en AI-tjeneste for at få et svar. Dit navn, din mail og dit telefonnummer sendes ikke med, så skriv dem heller ikke selv i beskeden.",
                "Samtaler gemmes i højst 14 dage, så fejl kan findes og rettes.",
                "Du kan sende op til 40 beskeder i døgnet."]

START, SLUT = "<!-- buddy-kan:start (lavet af scripts/buddy_vejledninger.py ud fra nyt-login/buddy_kan.py – ret ikke i hånden) -->", "<!-- buddy-kan:slut -->"


def til_guiden_js():
    """Det, startskærmen i guiden skal bruge – intet om opslagene bag."""
    return [{"ikon": k["ikon"], "titel": k["titel"], "eksempel": k["eksempel"], "eksempler": k.get("eksempler") or [k["eksempel"]],
             "forrest": bool(k.get("forrest"))} for k in BUDDY_KAN]


def afsnit_html():
    e = html.escape
    ud = [START, '    <h3>Det kan Buddy</h3>', '    <ul class="plain">']
    for k in BUDDY_KAN:
        ud.append('      <li><strong>%s</strong> %s Prøv: “%s”.</li>' % (e(k["titel"].rstrip("?.") + ("?" if k["titel"].endswith("?") else ".")), e(k["tekst"]), e(k["eksempel"])))
    ud += ['    </ul>', '    <h3>Det kan Buddy ikke</h3>', '    <ul class="plain">'] + ['      <li>%s</li>' % e(x) for x in KAN_IKKE]
    ud += ['    </ul>', '    <h3>Godt at vide</h3>', '    <ul class="plain">'] + ['      <li>%s</li>' % e(x) for x in GODT_AT_VIDE] + ['    </ul>', "    " + SLUT]
    return "\n".join(ud)


def saet_i_guiden(doc):
    """Skift blokken mellem de to mærker i guide.html ud med den, listen giver."""
    a, b = doc.index(START), doc.index(SLUT) + len(SLUT)
    return doc[:a] + afsnit_html().strip() + doc[b:]
