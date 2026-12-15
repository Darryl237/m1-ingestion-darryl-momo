"""Connecteur : pagination par l'en-tête Link, ordre commit puis checkpoint, reprise."""
import pytest
import responses

from ingest import db, github_issues, http
from tests.fakes import FakeConn

BASE = "https://api.exemple.test/repos/acme/proj/issues"
DEBUT = github_issues.first_page_url(BASE)
PAGE2 = "https://api.exemple.test/repositories/42/issues?per_page=50&state=all&after=abc"
CLE = github_issues.checkpoint_key(BASE)


@pytest.fixture
def checkpoints(monkeypatch):
    """Table checkpoints en mémoire. Chaque écriture est notée dans l'historique de la connexion."""
    valeurs = {}
    monkeypatch.setattr(db, "get_checkpoint", lambda conn, cle: valeurs.get(cle))

    def set_checkpoint(conn, cle, valeur):
        conn.evenements.append(("checkpoint", valeur))
        valeurs[cle] = valeur

    monkeypatch.setattr(db, "set_checkpoint", set_checkpoint)
    return valeurs


def deux_pages():
    responses.add(
        responses.GET, DEBUT, json=[{"id": 1}, {"id": 2}],
        headers={"Link": f'<{PAGE2}>; rel="next"'},
    )
    responses.add(responses.GET, PAGE2, json=[{"id": 3}])  # pas de Link : dernière page


@responses.activate
def test_pagination_sur_deux_pages_arret_dicte_par_l_api(checkpoints):
    deux_pages()
    conn = FakeConn()

    pages, inserees, doublons = github_issues.ingest(conn, BASE, "run-1")

    assert (pages, inserees, doublons) == (2, 3, 0)
    assert [c.request.url for c in responses.calls] == [DEBUT, PAGE2]


@responses.activate
def test_commit_avant_checkpoint_a_chaque_page(checkpoints):
    deux_pages()
    conn = FakeConn()

    github_issues.ingest(conn, BASE, "run-1")

    assert conn.evenements == [
        "commit", ("checkpoint", PAGE2),  # page 1 : commit PUIS checkpoint vers la page 2
        "commit", ("checkpoint", DEBUT),  # page 2 : fin, le checkpoint revient au début
    ]


@responses.activate
def test_reprise_depuis_le_checkpoint_sans_refaire_la_page_1(checkpoints):
    responses.add(responses.GET, PAGE2, json=[{"id": 3}])
    checkpoints[CLE] = PAGE2  # un run précédent est mort après la page 1
    conn = FakeConn()

    pages, inserees, _ = github_issues.ingest(conn, BASE, "run-2")

    assert (pages, inserees) == (1, 1)
    assert [c.request.url for c in responses.calls] == [PAGE2]  # la page 1 n'est pas redemandée
    assert checkpoints[CLE] == DEBUT


@responses.activate
def test_panne_au_milieu_garde_le_checkpoint_de_la_page_non_lue(checkpoints):
    responses.add(
        responses.GET, DEBUT, json=[{"id": 1}], headers={"Link": f'<{PAGE2}>; rel="next"'},
    )
    responses.add(responses.GET, PAGE2, status=401, json={"message": "Bad credentials"})
    conn = FakeConn()

    with pytest.raises(http.HttpError):
        github_issues.ingest(conn, BASE, "run-1")

    assert checkpoints[CLE] == PAGE2  # on repartira de la page qui a échoué, pas de zéro
    assert len(conn.lignes) == 1  # la page 1 est bien en base


@responses.activate
def test_relance_apres_run_complet_ne_cree_aucun_doublon(checkpoints):
    deux_pages()
    conn = FakeConn()
    github_issues.ingest(conn, BASE, "run-1")
    responses.calls.reset()

    pages, inserees, doublons = github_issues.ingest(conn, BASE, "run-2")

    assert (pages, inserees, doublons) == (2, 0, 3)  # repart de zéro, tout est déjà là


def test_le_token_est_ajoute_seulement_s_il_existe(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert "Authorization" not in github_issues.request_headers()

    monkeypatch.setenv("GITHUB_TOKEN", "faux-token-de-test")
    assert github_issues.request_headers()["Authorization"] == "Bearer faux-token-de-test"


def test_parametres_deja_presents_dans_l_url_sont_conserves():
    url = github_issues.first_page_url("https://api.exemple.test/repos/acme/proj/issues?labels=bug")

    assert url == "https://api.exemple.test/repos/acme/proj/issues?labels=bug&per_page=50&state=all"
    assert url.count("?") == 1  # un seul "?" : le filtre n'est pas corrompu


def test_un_filtre_different_a_son_propre_checkpoint():
    sans_filtre = github_issues.checkpoint_key(BASE)
    avec_filtre = github_issues.checkpoint_key(BASE + "?labels=bug")

    assert sans_filtre != avec_filtre
