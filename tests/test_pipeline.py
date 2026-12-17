"""Intervalle, validation et passage par fichiers. Sans réseau, sans base."""
import json
from datetime import datetime, timezone

from ingest import pipeline, validation_jour


def test_l_intervalle_couvre_la_journee_demandee():
    debut, fin = pipeline.intervalle(datetime(2026, 12, 8, tzinfo=timezone.utc), None)
    assert (debut.day, fin.day) == (8, 9)


def test_un_declenchement_manuel_prend_la_veille_de_run_after():
    debut, _ = pipeline.intervalle(None, datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc))
    assert debut == datetime(2026, 12, 8, tzinfo=timezone.utc)


def test_les_rejets_sont_separes_avec_leur_raison(tmp_path):
    source = tmp_path / "commandes.json"
    bonne = {"id": 1, "client_id": 2, "montant": 10.5, "statut": "payee",
             "created_at": "2026-12-05T10:00:00+00:00", "updated_at": "2026-12-08T10:00:00+00:00"}
    source.write_text(json.dumps([bonne, {**bonne, "montant": -1}]), encoding="utf-8")

    resultat = pipeline.valider({"commandes": str(source)}, tmp_path)

    assert resultat["rejets"] == 1
    assert json.loads((tmp_path / "commandes_valides.json").read_text(encoding="utf-8")) == [bonne]


def test_une_temperature_absente_est_refusee():
    item = {"current": {"time": "2026-12-08T00:00", "temperature_2m": None, "wind_speed_10m": 3}}
    assert validation_jour.raisons_meteo(item) == ["température absente ou hors bornes"]
