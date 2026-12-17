"""Chargement de mart.arbres_par_arrondissement : ordre, commit et comptage. Sans base."""
from unittest.mock import MagicMock, patch

from ingest import arbres_mart as module


def test_load_supprime_les_reponses_perimees_puis_merge_et_commite():
    cur = MagicMock()
    cur.rowcount = 2  # même valeur pour le DELETE et le MERGE : 4 lignes changées
    cur.fetchone.return_value = (17,)
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cur

    with patch.object(module, "mart_settings", return_value={}), \
            patch.object(module.oracledb, "connect", return_value=conn):
        assert module.load() == (4, 17)

    requetes = [appel.args[0] for appel in cur.execute.call_args_list]
    assert requetes == [module.DELETE_SQL, module.MERGE_SQL, module.COUNT_SQL]
    conn.commit.assert_called_once()


def test_la_reponse_dit_sur_combien_d_arbres_elle_porte():
    assert "COUNT(*)                        AS nb_arbres" in module.MERGE_SQL
    assert "FROM integration.arbre" in module.MERGE_SQL
    assert "staging" not in module.MERGE_SQL
