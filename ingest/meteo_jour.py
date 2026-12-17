"""Open-Meteo pour UNE journée donnée : la version orchestrable du connecteur météo.

On lui dit quel jour on veut, il ne lit jamais l'heure courante : rejouer un jour redonne ses 24 heures.
Chaque heure est rangée sous la clé "current", comme le connecteur d'origine, pour que
integration.py la lise sans changement. L'API remonte à environ 90 jours.
"""
from datetime import date

import truststore

from ingest import http

truststore.inject_into_ssl()  # certificats de Windows ; la vérification reste active

URL = "https://api.open-meteo.com/v1/forecast"
SOURCE = "open-meteo"


def fetch_day(lieu: str, lat: float, lon: float, day: date) -> list[dict]:
    """Renvoie les observations horaires (UTC) du lieu pour le jour demandé."""
    body = http.get_with_retry(URL, params={
        "latitude": lat, "longitude": lon,
        "hourly": "temperature_2m,wind_speed_10m",
        "start_date": day.isoformat(), "end_date": day.isoformat(),
        "timezone": "UTC",
    }).json()
    hourly = body.get("hourly", {})
    return [
        {
            "lieu": lieu,
            "latitude": body.get("latitude"),
            "longitude": body.get("longitude"),
            "current": {"time": instant, "temperature_2m": temperature, "wind_speed_10m": vent},
        }
        for instant, temperature, vent in zip(
            hourly.get("time", []), hourly.get("temperature_2m", []), hourly.get("wind_speed_10m", [])
        )
    ]
