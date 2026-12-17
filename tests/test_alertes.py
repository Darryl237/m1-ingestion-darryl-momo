"""L'alerte contient ce qu'il faut pour diagnostiquer, sur une seule ligne."""
from datetime import datetime, timezone

from ingest import alertes


def test_la_ligne_identifie_la_tache_et_l_erreur():
    ligne = alertes.ligne_alerte("pipeline", "extraire_meteo", "scheduled__x", 4,
                                 RuntimeError("panne\nsur deux lignes"),
                                 datetime(2026, 12, 8, tzinfo=timezone.utc))

    assert "\n" not in ligne
    for morceau in ("2026-12-08", "dag=pipeline", "task=extraire_meteo", "essai=4", "RuntimeError"):
        assert morceau in ligne
