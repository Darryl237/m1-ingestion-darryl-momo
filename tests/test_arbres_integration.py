"""Chargement de integration.arbre : commit, comptage et règles clés de la requête. Sans base."""
from unittest.mock import MagicMock, patch

from ingest import arbres_integration as module


def fausse_connexion(touchees, total):
    cur = MagicMock()
    cur.rowcount = touchees
    cur.fetchone.return_value = (total,)
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cur
    return conn, cur


def test_load_lance_le_merge_commite_et_compte():
    conn, cur = fausse_connexion(3, 10)

    with patch.object(module, "integration_settings", return_value={}), \
            patch.object(module.oracledb, "connect", return_value=conn):
        assert module.load() == (3, 10)

    assert cur.execute.call_args_list[0].args == (module.MERGE_SQL,)
    conn.commit.assert_called_once()


def test_la_requete_garde_la_derniere_version_des_seuls_vrais_arbres():
    assert "PARTITION BY jt.idbase ORDER BY r.id DESC" in module.MERGE_SQL
    assert "r.source = 'paris-arbres'" in module.MERGE_SQL  # les fausses données n'entrent pas
    assert "arbres_rejets" not in module.MERGE_SQL
