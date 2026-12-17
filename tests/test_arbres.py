"""Connecteur arbres : pagination par clé, commit puis checkpoint, reprise. Sans réseau ni base."""
import json
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from ingest import arbres, db, http
from tests.fakes import FakeConn

BASE = "https://api.exemple.test/arbres/records"
def arbre(idbase, **champs):
    """Un arbre conforme aux règles ; `champs` permet d'y glisser un défaut."""
    return {"idbase": idbase, "espece": "platanoides", "hauteurenm": 12,
            "circonferenceencm": 100, "remarquable": "NON", **champs}


TOUS = [arbre(n) for n in (10, 12, 15, 20, 21)]  # trous volontaires dans les identifiants
TAILLE_PAGE = 2  # la fausse API renvoie 2 arbres par appel : inutile d'en fabriquer 100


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


def curseur_demande(request):
    where = parse_qs(urlparse(request.url).query)["where"][0]  # "idbase > 12"
    return int(where.split(">")[1])


def fausse_api(echec_apres=None, donnees=TOUS):
    """Imite l'API : renvoie les arbres dont idbase dépasse le curseur. Option : 401 passé un curseur."""

    def reponse(request):
        curseur = curseur_demande(request)
        if echec_apres is not None and curseur >= echec_apres:
            return 401, {}, json.dumps({"message": "Bad credentials"})
        page = [a for a in donnees if a["idbase"] > curseur][:TAILLE_PAGE]
        return 200, {}, json.dumps({"total_count": len(donnees), "results": page})

    responses.add_callback(responses.GET, BASE, callback=reponse, content_type="application/json")


def curseurs_appeles():
    return [curseur_demande(c.request) for c in responses.calls]


def test_page_params_construit_un_where_sur_le_curseur():
    params = arbres.page_params("99876")

    assert params["where"] == "idbase > 99876"
    assert params["order_by"] == "idbase"  # sans tri stable, "après le dernier" n'a pas de sens


def test_un_curseur_piege_est_refuse():
    with pytest.raises(ValueError):
        arbres.page_params("1 OR 1=1")


@responses.activate
def test_pagination_par_cle_jusqu_a_la_page_vide(checkpoints):
    fausse_api()
    conn = FakeConn()

    pages, inserees, doublons, _= arbres.ingest(conn, BASE, "run-1")

    assert (pages, inserees, doublons) == (3, 5, 0)
    assert curseurs_appeles() == [0, 12, 20, 21]  # le 4e appel revient vide : c'est la fin
    assert all("INSERT INTO arbres_raw " in sql for sql in conn.requetes)


@responses.activate
def test_commit_avant_checkpoint_a_chaque_page(checkpoints):
    fausse_api()
    conn = FakeConn()

    arbres.ingest(conn, BASE, "run-1")

    assert conn.evenements == [
        "commit", "commit", ("checkpoint", "12"),
        "commit", "commit", ("checkpoint", "20"),
        "commit", "commit", ("checkpoint", "21"),
        ("checkpoint", "0"),  # page vide : fin du jeu, le prochain run repart du début
    ]


@responses.activate
def test_reprise_depuis_le_checkpoint(checkpoints):
    fausse_api()
    checkpoints[arbres.SOURCE] = "20"  # un run précédent est mort après la page 2
    conn = FakeConn()

    pages, inserees, _, _ = arbres.ingest(conn, BASE, "run-2")

    assert (pages, inserees) == (1, 1)
    assert curseurs_appeles() == [20, 21]  # les pages 1 et 2 ne sont pas redemandées
    assert checkpoints[arbres.SOURCE] == "0"


@responses.activate
def test_un_run_limite_s_arrete_et_garde_son_curseur(checkpoints):
    fausse_api()
    conn = FakeConn()

    pages, inserees, _, _ = arbres.ingest(conn, BASE, "run-1", limit_pages=2)

    assert (pages, inserees) == (2, 4)
    assert curseurs_appeles() == [0, 12]
    assert checkpoints[arbres.SOURCE] == "20"  # pas remis à 0 : le run suivant continue


@responses.activate
def test_panne_garde_le_checkpoint_de_la_derniere_page_reussie(checkpoints):
    fausse_api(echec_apres=12)  # la page 1 passe, la page 2 est refusée (401)
    conn = FakeConn()

    with pytest.raises(http.HttpError):
        arbres.ingest(conn, BASE, "run-1")

    assert checkpoints[arbres.SOURCE] == "12"
    assert len(conn.lignes) == 2  # la page 1 est bien en base


@responses.activate
def test_relance_apres_run_complet_ne_cree_aucun_doublon(checkpoints):
    fausse_api()
    conn = FakeConn()
    arbres.ingest(conn, BASE, "run-1")
    responses.calls.reset()

    pages, inserees, doublons, _ = arbres.ingest(conn, BASE, "run-2")

    assert (pages, inserees, doublons) == (3, 0, 5)  # repart de zéro : tout est déjà là


@responses.activate
def test_un_refuse_va_dans_les_rejets_et_le_curseur_avance_quand_meme(checkpoints):
    fausse_api(donnees=[arbre(10), arbre(12, hauteurenm=0)])
    conn = FakeConn()

    pages, inserees, doublons, rejets = arbres.ingest(conn, BASE, "run-1")

    assert (pages, inserees, doublons, rejets) == (1, 1, 0, 1)
    assert len(conn.lignes) == 1 and len(conn.rejets) == 1
    assert ("checkpoint", "12") in conn.evenements  # 12 est refusé, mais il a été traité