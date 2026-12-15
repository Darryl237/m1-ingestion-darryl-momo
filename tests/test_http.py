"""Retry : ce qui est réessayé, ce qui ne l'est jamais. Sans réseau, sans attente réelle."""
import pytest
import requests
import responses

from ingest import http

URL = "https://api.exemple.test/items"


@pytest.fixture
def attentes(monkeypatch):
    """Remplace time.sleep : le test ne dort pas, et on garde les durées demandées."""
    liste = []
    monkeypatch.setattr(http.time, "sleep", liste.append)
    return liste


@responses.activate
def test_429_puis_succes_respecte_retry_after(attentes):
    responses.add(responses.GET, URL, status=429, headers={"Retry-After": "2"})
    responses.add(responses.GET, URL, json=[{"id": 1}], status=200)

    resp = http.get_with_retry(URL)

    assert resp.json() == [{"id": 1}]
    assert len(responses.calls) == 2
    assert attentes == [2.0]  # on attend exactement ce que l'API demande


@responses.activate
def test_401_jamais_reessaye_et_message_de_l_api(attentes):
    responses.add(responses.GET, URL, json={"message": "Bad credentials"}, status=401)

    with pytest.raises(http.HttpError, match="401.*Bad credentials"):
        http.get_with_retry(URL)

    assert len(responses.calls) == 1  # une seule tentative
    assert attentes == []  # et aucune attente


@responses.activate
def test_404_jamais_reessaye(attentes):
    responses.add(responses.GET, URL, json={"message": "Not Found"}, status=404)

    with pytest.raises(http.HttpError, match="404"):
        http.get_with_retry(URL)

    assert len(responses.calls) == 1


@responses.activate
def test_abandon_apres_le_maximum_de_tentatives(attentes):
    responses.add(responses.GET, URL, status=503)

    with pytest.raises(http.HttpError, match="Abandon après 5 tentatives"):
        http.get_with_retry(URL)

    assert len(responses.calls) == http.MAX_ATTEMPTS == 5
    assert len(attentes) == 4  # pas d'attente après la dernière tentative


@responses.activate
def test_backoff_double_avec_jitter_et_plafond(attentes, monkeypatch):
    monkeypatch.setattr(http, "MAX_ATTEMPTS", 9)
    responses.add(responses.GET, URL, status=500)

    with pytest.raises(http.HttpError):
        http.get_with_retry(URL)

    # Délai de base : 1, 2, 4, 8, 16, 32, 60, 60 (plafonné) ; l'attente est dans [délai/2, délai].
    for tentative, attente in enumerate(attentes, start=1):
        delai = min(http.MAX_DELAY, http.BASE_DELAY * 2 ** (tentative - 1))
        assert delai / 2 <= attente <= delai
    assert max(attentes) <= 60


@responses.activate
def test_erreur_reseau_reessayee_puis_succes(attentes):
    responses.add(responses.GET, URL, body=requests.ConnectionError("coupé"))
    responses.add(responses.GET, URL, json={"ok": True}, status=200)

    assert http.get_with_retry(URL).json() == {"ok": True}
    assert len(responses.calls) == 2


@responses.activate
def test_retry_after_trop_long_arrete_tout_de_suite(attentes):
    responses.add(responses.GET, URL, status=429, headers={"Retry-After": "3600"})

    with pytest.raises(http.HttpError, match="attendre 3600 s"):
        http.get_with_retry(URL)

    assert len(responses.calls) == 1
    assert attentes == []
