"""Charge mart.meteo_quotidienne : une synthèse par jour (UTC) et par lieu.

Idempotent : chaque passage recalcule les jours à partir de integration.meteo_observation.
Connexion sous le schéma `mart` (variables MART_USER / MART_PASSWORD).
Usage manuel : python -m ingest.mart
"""
import logging
import os
import sys

import oracledb
from dotenv import load_dotenv

# Étape 1 (sous-requête s) : GROUP BY réduit les observations à une ligne par jour et par lieu.
# TRUNC(observed_at) retire l'heure ; AVG, MIN et MAX ignorent les NULL ; COUNT(*) compte les mesures.
# Étape 2 : MERGE crée le jour s'il manque, sinon le met à jour seulement si un chiffre a changé.
# DECODE et non <> : il traite deux NULL comme égaux.
MERGE_SQL = """
MERGE INTO meteo_quotidienne t
USING (
    SELECT CAST(TRUNC(observed_at) AS DATE)  AS jour,
           source,
           latitude,
           longitude,
           COUNT(*)                          AS nb_observations,
           MIN(temperature_c)                AS temperature_min_c,
           ROUND(AVG(temperature_c), 2)      AS temperature_moy_c,
           MAX(temperature_c)                AS temperature_max_c,
           ROUND(AVG(wind_speed_kmh), 2)     AS vent_moy_kmh,
           MAX(wind_speed_kmh)               AS vent_max_kmh,
           MIN(observed_at)                  AS premiere_mesure,
           MAX(observed_at)                  AS derniere_mesure
    FROM integration.meteo_observation
    GROUP BY CAST(TRUNC(observed_at) AS DATE), source, latitude, longitude
) s
ON (t.jour = s.jour AND t.source = s.source
    AND t.latitude = s.latitude AND t.longitude = s.longitude)
WHEN MATCHED THEN UPDATE SET
    t.nb_observations   = s.nb_observations,
    t.temperature_min_c = s.temperature_min_c,
    t.temperature_moy_c = s.temperature_moy_c,
    t.temperature_max_c = s.temperature_max_c,
    t.vent_moy_kmh      = s.vent_moy_kmh,
    t.vent_max_kmh      = s.vent_max_kmh,
    t.premiere_mesure   = s.premiere_mesure,
    t.derniere_mesure   = s.derniere_mesure,
    t.maj_le            = SYSTIMESTAMP
    WHERE DECODE(t.nb_observations, s.nb_observations, 0, 1) = 1
       OR DECODE(t.temperature_min_c, s.temperature_min_c, 0, 1) = 1
       OR DECODE(t.temperature_moy_c, s.temperature_moy_c, 0, 1) = 1
       OR DECODE(t.temperature_max_c, s.temperature_max_c, 0, 1) = 1
       OR DECODE(t.vent_moy_kmh, s.vent_moy_kmh, 0, 1) = 1
       OR DECODE(t.vent_max_kmh, s.vent_max_kmh, 0, 1) = 1
WHEN NOT MATCHED THEN INSERT (
    jour, source, latitude, longitude, nb_observations,
    temperature_min_c, temperature_moy_c, temperature_max_c,
    vent_moy_kmh, vent_max_kmh, premiere_mesure, derniere_mesure
) VALUES (
    s.jour, s.source, s.latitude, s.longitude, s.nb_observations,
    s.temperature_min_c, s.temperature_moy_c, s.temperature_max_c,
    s.vent_moy_kmh, s.vent_max_kmh, s.premiere_mesure, s.derniere_mesure
)
"""
COUNT_SQL = "SELECT count(*) FROM meteo_quotidienne"

log = logging.getLogger("ingest.mart")


def mart_settings():
    """Connexion au schéma mart, configurée par l'environnement."""
    try:
        return {
            "user": os.environ["MART_USER"],
            "password": os.environ["MART_PASSWORD"],
            "dsn": os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
        }
    except KeyError as exc:
        raise RuntimeError(
            f"Variable d'environnement manquante : {exc.args[0]} (voir .env.example)"
        ) from None


def load():
    """Lance le MERGE. Renvoie (jours créés ou mis à jour, total en table)."""
    with oracledb.connect(**mart_settings()) as conn:
        with conn.cursor() as cur:
            cur.execute(MERGE_SQL)
            touched = cur.rowcount
            conn.commit()
            cur.execute(COUNT_SQL)
            total = cur.fetchone()[0]
    log.info("mart : %d jour(s) créé(s) ou mis à jour, %d au total", touched, total)
    return touched, total


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        load()
    except (RuntimeError, oracledb.Error):
        log.exception("Échec du chargement de la couche mart")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
