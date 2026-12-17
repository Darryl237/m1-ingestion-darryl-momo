"""Intervalle, validation et passage par fichiers. Sans réseau, sans base."""
import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

from ingest import pipeline, validation_jour


def _jour(j, heure=0):
    return datetime(2026, 12, j, heure, tzinfo=timezone.utc)


def test_un_run_planifie_traite_le_jour_de_sa_date_logique():
    assert pipeline.intervalle(_jour(8), _jour(9)) == (_jour(8), _jour(9))


def test_un_run_manuel_date_traite_la_date_choisie():
    assert pipeline.intervalle(_jour(5), _jour(17, 15))[0] == _jour(5)


def test_sans_date_ou_jour_non_termine_on_prend_la_veille():
    assert pipeline.intervalle(None, _jour(17, 15))[0] == _jour(16)
    assert pipeline.intervalle(_jour(17, 15), _jour(17, 15))[0] == _jour(16)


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


def test_une_reprise_apres_echec_publie_meme_sans_nouvelle_ligne(monkeypatch, tmp_path):
    chemins = {}
    for nom in ("meteo", "commandes"):
        (tmp_path / f"{nom}.json").write_text("[]", encoding="utf-8")
        chemins[nom] = str(tmp_path / f"{nom}.json")
    monkeypatch.setattr(pipeline.db, "connect", MagicMock())
    monkeypatch.setattr(pipeline.store, "store", lambda *a, **k: (0, 0))
    monkeypatch.setattr(pipeline, "_position", lambda conn: "12:8")

    for publie, attendu in (("10:8", True), ("12:8", False)):
        monkeypatch.setattr(pipeline.db, "get_checkpoint", lambda conn, nom: publie)
        assert pipeline.charger(chemins, "run")["a_publier"] is attendu
