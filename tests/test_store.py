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
