"""Extraction incrémentale : watermark et lots. Sans PostgreSQL ni Oracle."""
from datetime import datetime, timezone
from unittest.mock import MagicMock

from ingest import pg_commandes as module

DATE = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


def faux_pg(*lots):
    """Fausse connexion PostgreSQL : chaque appel à execute renvoie le lot suivant."""
    pg = MagicMock()
    pg.execute.return_value.fetchall.side_effect = list(lots)
    return pg


def ligne(numero):
    return ({"id": numero}, DATE.replace(minute=numero))


def test_un_lot_vide_ne_change_pas_le_watermark():
    assert module.fetch_batch(faux_pg([]), "ancien") == ([], "ancien")


def test_le_watermark_devient_la_date_de_la_derniere_ligne():
    pg = faux_pg([ligne(1), ligne(2)])

    commandes, watermark = module.fetch_batch(pg, "ancien")

    assert commandes == [{"id": 1}, {"id": 2}]
    assert watermark == DATE.replace(minute=2).isoformat()
    assert pg.execute.call_args.args[1] == ("ancien", module.TAILLE_LOT)


def test_chaque_lot_est_insere_avant_son_checkpoint(monkeypatch):
    journal = []
    monkeypatch.setattr(module.db, "get_checkpoint", lambda conn, nom: None)
    monkeypatch.setattr(module.db, "set_checkpoint", lambda conn, nom, v: journal.append("checkpoint"))

    def faux_store(conn, items, *args, **kwargs):
        journal.append("insertion")
        return len(items), 0

    monkeypatch.setattr(module.store, "store", faux_store)
    pg = faux_pg([ligne(1)], [ligne(2)], [])

    assert module.ingest(pg, None, "run-test") == (2, 2, 0)
    assert journal == ["insertion", "checkpoint", "insertion", "checkpoint"]
    assert pg.execute.call_args_list[0].args[1][0] == module.DEBUT  # premier run : depuis le début