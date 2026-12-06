"""Charge integration.meteo_observation depuis staging.meteo_raw (typage et dédoublonnage).

Idempotent : on peut le relancer autant de fois qu'on veut, le résultat est le même.
Connexion sous le schéma `integration` (variables INTEGRATION_USER / INTEGRATION_PASSWORD).
Usage manuel : python -m ingest.integration
"""
import logging
import os
import sys

import oracledb
from dotenv import load_dotenv

# Étape 1 (sous-requête s) : JSON_TABLE lit chaque payload et en sort des colonnes typées.
# Étape 2 : ROW_NUMBER garde, pour une même mesure (lieu + instant), la réponse la plus récente.
# Les valeurs sont arrondies comme les colonnes de la table (sinon le ON ne retrouve pas la ligne).
# Étape 3 : MERGE insère les mesures nouvelles et met à jour celles que staging a corrigées.
# DECODE et non <> : avec un NULL, <> vaut « inconnu » et la correction serait ignorée.
MERGE_SQL = """
MERGE INTO meteo_observation t
USING (
    SELECT raw_id, source, latitude, longitude, observed_at, temperature_c, wind_speed_kmh
    FROM (
        SELECT r.id AS raw_id,
               r.source,
               ROUND(jt.latitude, 5)  AS latitude,
               ROUND(jt.longitude, 5) AS longitude,
               TO_TIMESTAMP(jt.observed_at, 'YYYY-MM-DD"T"HH24:MI') AS observed_at,
               ROUND(jt.temperature_c, 2)  AS temperature_c,
               ROUND(jt.wind_speed_kmh, 2) AS wind_speed_kmh,
               ROW_NUMBER() OVER (
                   PARTITION BY r.source, ROUND(jt.latitude, 5), ROUND(jt.longitude, 5), jt.observed_at
                   ORDER BY r.id DESC
               ) AS rn
        FROM staging.meteo_raw r,
             JSON_TABLE(r.payload, '$' COLUMNS (
                 latitude       NUMBER        PATH '$.latitude',
                 longitude      NUMBER        PATH '$.longitude',
                 observed_at    VARCHAR2(16)  PATH '$.current.time',
                 temperature_c  NUMBER        PATH '$.current.temperature_2m',
                 wind_speed_kmh NUMBER        PATH '$.current.wind_speed_10m'
             )) jt
        WHERE jt.observed_at IS NOT NULL
    )
    WHERE rn = 1
) s
ON (t.source = s.source AND t.latitude = s.latitude
    AND t.longitude = s.longitude AND t.observed_at = s.observed_at)
WHEN MATCHED THEN UPDATE SET
    t.temperature_c = s.temperature_c,
    t.wind_speed_kmh = s.wind_speed_kmh,
    t.raw_id = s.raw_id
    WHERE t.raw_id < s.raw_id
      AND (DECODE(t.temperature_c, s.temperature_c, 0, 1) = 1
           OR DECODE(t.wind_speed_kmh, s.wind_speed_kmh, 0, 1) = 1)
WHEN NOT MATCHED THEN INSERT (source, latitude, longitude, observed_at, temperature_c, wind_speed_kmh, raw_id)
    VALUES (s.source, s.latitude, s.longitude, s.observed_at, s.temperature_c, s.wind_speed_kmh, s.raw_id)
"""
COUNT_SQL = "SELECT count(*) FROM meteo_observation"

log = logging.getLogger("ingest.integration")


def integration_settings():
    """Connexion au schéma integration, configurée par l'environnement."""
    try:
        return {
            "user": os.environ["INTEGRATION_USER"],
            "password": os.environ["INTEGRATION_PASSWORD"],
            "dsn": os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
        }
    except KeyError as exc:
        raise RuntimeError(
            f"Variable d'environnement manquante : {exc.args[0]} (voir .env.example)"
        ) from None


def load():
    """Lance le MERGE. Renvoie (lignes touchées, total en table)."""
    with oracledb.connect(**integration_settings()) as conn:
        with conn.cursor() as cur:
            cur.execute(MERGE_SQL)
            touched = cur.rowcount
            conn.commit()
            cur.execute(COUNT_SQL)
            total = cur.fetchone()[0]
    log.info("integration : %d ligne(s) insérée(s) ou mise(s) à jour, %d au total", touched, total)
    return touched, total


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        load()
    except (RuntimeError, oracledb.Error):
        log.exception("Échec du chargement de la couche integration")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
