"""3.15.0: "Kommer automatisk" udløber – en titel, der ikke er kommet af sig selv efter auto_vent_dage, kan ønskes."""
import datetime

from app import find

T = datetime.date.today()
S = dict(find.DEFAULTS)


def _d(n):
    return (T - datetime.timedelta(days=n)).isoformat()


def _film(rel, digi=None, theat=None, lang="en"):
    rd = [{"type": 4, "release_date": _d(digi) + "T00:00:00.000Z"}] if digi is not None else []
    rd += [{"type": 3, "release_date": _d(theat) + "T00:00:00.000Z"}] if theat is not None else []
    return {"originalLanguage": lang, "releaseDate": _d(rel), "releases": {"results": [{"iso_3166_1": "US", "release_dates": rd}] if rd else []}}


def test_film():
    assert find._is_auto("movie", _film(10, digi=10), S)                 # udkom digitalt for 10 dage siden – venter stadig
    assert not find._is_auto("movie", _film(20, digi=15), S)             # 15 dage – kan ønskes
    assert find._is_auto("movie", _film(60, digi=-30, theat=60), S)      # digital udgivelse om 30 dage
    assert find._is_auto("movie", _film(100, theat=100), S)              # ingen digital dato: biograf + 120 dage er ikke nået
    assert not find._is_auto("movie", _film(140, theat=140), S)          # … nået for 20 dage siden
    assert not find._is_auto("movie", _film(200), S)                     # kun premieredato (lister uden udgivelsesdatoer)
    assert find._is_auto("movie", _film(60), S)
    assert not find._is_auto("movie", _film(5, digi=5, lang="pl"), S)    # andre sprog kommer aldrig af sig selv
    assert not find._is_auto("movie", _film(500, digi=5), S)             # ældre end auto_months
    assert find._is_auto("movie", {"originalLanguage": "da"}, S)         # ingen dato endnu


def test_slaaet_fra():
    assert find._is_auto("movie", _film(20, digi=15), {**S, "auto_vent_dage": 0})


def test_serie():
    s1 = {"originalLanguage": "en", "firstAirDate": _d(30), "seasons": [{"seasonNumber": 1, "airDate": _d(30)}]}
    assert not find._is_auto("tv", s1, S)
    assert find._is_auto("tv", {**s1, "firstAirDate": _d(5), "seasons": [{"seasonNumber": 1, "airDate": _d(5)}]}, S)
    s2 = {"originalLanguage": "en", "firstAirDate": _d(200), "seasons": [{"seasonNumber": 0, "airDate": _d(1)}, {"seasonNumber": 1, "airDate": _d(200)},
                                                                        {"seasonNumber": 2, "airDate": _d(3)}, {"seasonNumber": 3, "airDate": _d(-40)}]}
    assert find._is_auto("tv", s2, S)                                    # sæson 2 er lige begyndt
    assert find._is_auto("tv", {"originalLanguage": "en", "firstAirDate": _d(-10)}, S)
