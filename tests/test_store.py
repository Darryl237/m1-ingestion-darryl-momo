"""store() : un objet par ligne, doublons comptés, un commit par appel. Faux curseur, pas de base."""
import oracledb
import pytest

from ingest import store
from tests.fakes import FakeConn

ITEMS = [{"id": 1, "title": "a"}, {"id": 2, "title": "b"}]


def test_insere_un_objet_par_ligne_et_commite_une_fois():
    conn = FakeConn()

    assert store.store(conn, ITEMS, "src", "https://x/", "run-1") == (2, 0)
    assert conn.evenements == ["commit"]


def test_comptage_des_doublons_au_second_appel():
    conn = FakeConn()
    store.store(conn, ITEMS, "src", "https://x/", "run-1")

    assert store.store(conn, ITEMS, "src", "https://x/", "run-2") == (0, 2)  # même contenu


def test_un_objet_modifie_est_une_nouvelle_ligne():
    conn = FakeConn()
    store.store(conn, ITEMS, "src", "https://x/", "run-1")
    modifies = [{"id": 1, "title": "a CHANGÉ"}, {"id": 2, "title": "b"}]

    assert store.store(conn, modifies, "src", "https://x/", "run-2") == (1, 1)


def test_une_autre_erreur_oracle_n_est_pas_avalee():
    conn = FakeConn(fail_with=12899)  # valeur trop grande pour la colonne, par exemple

    with pytest.raises(oracledb.IntegrityError):
        store.store(conn, ITEMS, "src", "https://x/", "run-1")
    assert conn.evenements == []  # pas de commit sur un échec

ARBRES = [{"idbase": 292946, "hauteurenm": 7}, {"idbase": 295763, "hauteurenm": 12}]


def test_lit_l_identifiant_dans_le_champ_demande():
    conn = FakeConn()

    # sans id_field, store chercherait "id" et lèverait KeyError : les arbres n'ont que "idbase"
    assert store.store(conn, ARBRES, "paris-arbres", "https://x/", "run-1", id_field="idbase") == (2, 0)
    assert ("paris-arbres", "292946", store.compute_hash(ARBRES[0])) in conn.lignes


def test_insere_dans_la_table_demandee():
    conn = FakeConn()
    store.store(conn, ARBRES, "paris-arbres", "https://x/", "run-1", table="arbres_raw", id_field="idbase")

    assert all("INSERT INTO arbres_raw " in sql for sql in conn.requetes)


def test_un_nom_de_table_dangereux_est_refuse_avant_toute_insertion():
    conn = FakeConn()

    with pytest.raises(ValueError):
        store.store(conn, ARBRES, "src", "https://x/", "run-1", table="x; DROP TABLE y", id_field="idbase")
    assert conn.requetes == [] and conn.evenements == []  # rien exécuté, pas de commit


REJETS = [({"idbase": 7, "espece": None}, ["espece obligatoire"]), ({"idbase": 8}, ["raison A", "raison B"])]


def test_les_rejets_sont_conserves_et_commites_une_fois():
    conn = FakeConn()

    assert store.store_rejets(conn, REJETS, "src", "https://x/", "run-1") == (2, 0)
    assert conn.evenements == ["commit"]
    assert all("INSERT INTO arbres_rejets " in sql for sql in conn.requetes)


def test_les_raisons_multiples_sont_reunies_dans_une_seule_colonne():
    conn = FakeConn()
    store.store_rejets(conn, REJETS, "src", "https://x/", "run-1")

    raisons = {raison for _id, raison in conn.rejets.values()}
    assert "raison A ; raison B" in raisons


def test_rejeter_deux_fois_le_meme_arbre_est_un_doublon():
    conn = FakeConn()
    store.store_rejets(conn, REJETS, "src", "https://x/", "run-1")

    assert store.store_rejets(conn, REJETS, "src", "https://x/", "run-2") == (0, 2)


def test_un_arbre_sans_identifiant_est_conserve_dans_les_rejets():
    conn = FakeConn()

    assert store.store_rejets(conn, [({"espece": None}, ["idbase absent"])], "src", "https://x/", "run-1") == (1, 0)
    assert [id_ for id_, _raison in conn.rejets.values()] == [None]
