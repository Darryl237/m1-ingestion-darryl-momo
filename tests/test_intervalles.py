"""La date demandée est bien celle envoyée à la source (météo et PostgreSQL). Sans réseau ni base."""
from datetime import date, datetime, timezone
from unittest.mock import MagicMock

from ingest import meteo_jour, pg_commandes


def test_la_meteo_demande_exactement_le_jour_voulu(monkeypatch):
    reponse = MagicMock()
    reponse.json.return_value = {
        "latitude": 48.86, "longitude": 2.36,
        "hourly": {"time": ["2026-12-05T00:00"], "temperature_2m": [7.5], "wind_speed_10m": [12.0]},
    }
    appel = MagicMock(return_value=reponse)
    monkeypatch.setattr(meteo_jour.http, "get_with_retry", appel)

    items = meteo_jour.fetch_day("paris", 48.85, 2.35, date(2026, 12, 5))

    params = appel.call_args.kwargs["params"]
    assert params["start_date"] == params["end_date"] == "2026-12-05"
    assert items[0]["current"] == {"time": "2026-12-05T00:00", "temperature_2m": 7.5, "wind_speed_10m": 12.0}


def test_postgresql_lit_l_intervalle_demande_fin_exclue():
    pg = MagicMock()
    pg.execute.return_value.fetchall.return_value = [({"id": 1},)]
    debut = datetime(2026, 12, 5, tzinfo=timezone.utc)
    fin = datetime(2026, 12, 6, tzinfo=timezone.utc)

    assert pg_commandes.fetch_between(pg, debut, fin) == [{"id": 1}]

    requete, params = pg.execute.call_args.args
    assert params == ("2026-12-05T00:00:00+00:00", "2026-12-06T00:00:00+00:00")
    assert "updated_at >= %s" in requete and "updated_at < %s" in requete
