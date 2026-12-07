"""Contrôles de qualité des trois couches, en lecture seule.

Chaque contrôle est une requête qui renvoie un nombre d'anomalies : 0 = conforme.
Un contrôle bloquant en échec fait échouer l'exécution ; une alerte est seulement journalisée.
Aucun nouveau droit : `integration` lit staging et sa table, `mart` lit integration et sa table.
Usage manuel : python -m ingest.quality
"""
import logging
import sys
from typing import NamedTuple

import oracledb
from dotenv import load_dotenv

from ingest.integration import integration_settings
from ingest.mart import mart_settings

BLOQUANT = "bloquant"
ALERTE = "alerte"


class Check(NamedTuple):
    name: str
    schema: str    # utilisateur Oracle qui exécute la requête
    severity: str
    sql: str


# observed_at est en UTC : on le compare à l'heure UTC, pas à l'heure locale de la session.
NOW_UTC = "SYS_EXTRACT_UTC(SYSTIMESTAMP)"
# Les contrôles de valeurs portent sur les dernières 24 h : une ancienne anomalie déjà signalée
# ne doit pas bloquer toutes les exécutions suivantes.
RECENT = f"observed_at >= {NOW_UTC} - NUMTODSINTERVAL(24, 'HOUR')"

# Le mart recalculé depuis integration (mêmes expressions que dans mart.py), et le mart stocké.
EXPECTED_DAYS = """
    SELECT CAST(TRUNC(observed_at) AS DATE), source, latitude, longitude, COUNT(*),
           MIN(temperature_c), ROUND(AVG(temperature_c), 2), MAX(temperature_c),
           ROUND(AVG(wind_speed_kmh), 2), MAX(wind_speed_kmh)
    FROM integration.meteo_observation
    GROUP BY CAST(TRUNC(observed_at) AS DATE), source, latitude, longitude
"""
STORED_DAYS = """
    SELECT jour, source, latitude, longitude, nb_observations,
           temperature_min_c, temperature_moy_c, temperature_max_c, vent_moy_kmh, vent_max_kmh
    FROM meteo_quotidienne
"""

CHECKS = (
    # Fraîcheur : MAX d'une table vide vaut NULL, qui tombe dans ELSE (donc anomalie).
    Check("fraicheur", "integration", BLOQUANT, f"""
        SELECT CASE WHEN MAX(observed_at) >= {NOW_UTC} - NUMTODSINTERVAL(3, 'HOUR')
                    THEN 0 ELSE 1 END
        FROM meteo_observation
    """),
    # Contrat avec l'API : une réponse sans $.current.time serait ignorée en silence par integration.
    # JSON_VALUE et non JSON_EXISTS : un champ présent mais à null (ou vide) est aussi ignoré.
    Check("reponses_sans_mesure", "integration", BLOQUANT, """
        SELECT COUNT(*) FROM staging.meteo_raw
        WHERE ingested_at >= SYSTIMESTAMP - NUMTODSINTERVAL(24, 'HOUR')
          AND JSON_VALUE(payload, '$.current.time') IS NULL
    """),
    # Rapprochement : toute mesure présente dans staging doit exister dans integration.
    Check("mesures_perdues", "integration", BLOQUANT, """
        SELECT COUNT(*)
        FROM staging.meteo_raw r,
             JSON_TABLE(r.payload, '$' COLUMNS (
                 latitude    NUMBER       PATH '$.latitude',
                 longitude   NUMBER       PATH '$.longitude',
                 observed_at VARCHAR2(16) PATH '$.current.time'
             )) jt
        WHERE jt.observed_at IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM meteo_observation o
              WHERE o.source = r.source
                AND o.latitude = ROUND(jt.latitude, 5)
                AND o.longitude = ROUND(jt.longitude, 5)
                AND o.observed_at = TO_TIMESTAMP(jt.observed_at, 'YYYY-MM-DD"T"HH24:MI'))
    """),
    # Complétude : les deux valeurs demandées à l'API doivent être renseignées.
    Check("valeurs_manquantes", "integration", BLOQUANT, f"""
        SELECT COUNT(*) FROM meteo_observation
        WHERE {RECENT} AND (temperature_c IS NULL OR wind_speed_kmh IS NULL)
    """),
    # Validité : bornes larges pour Paris, elles visent les erreurs, pas les records.
    Check("valeurs_hors_bornes", "integration", BLOQUANT, f"""
        SELECT COUNT(*) FROM meteo_observation
        WHERE {RECENT}
          AND (temperature_c NOT BETWEEN -30 AND 50 OR wind_speed_kmh NOT BETWEEN 0 AND 250)
    """),
    # Cohérence : MINUS dans les deux sens trouve les jours absents, faux ou en trop.
    # MINUS considère deux NULL comme égaux.
    Check("mart_incoherent", "mart", BLOQUANT, f"""
        SELECT COUNT(*) FROM (
            ({EXPECTED_DAYS} MINUS {STORED_DAYS})
            UNION ALL
            ({STORED_DAYS} MINUS {EXPECTED_DAYS})
        )
    """),
    # Trous de collecte (PC éteint) : on prévient, on ne bloque pas, rien ne peut les combler.
    # Un jour sans aucune mesure n'a pas de ligne dans le mart : on génère donc les 7 derniers jours
    # (CONNECT BY LEVEL), pour chaque lieu depuis son premier jour, puis LEFT JOIN sur le mart.
    Check("jours_incomplets", "mart", ALERTE, f"""
        SELECT COUNT(*)
        FROM (SELECT source, latitude, longitude, MIN(jour) AS debut
              FROM meteo_quotidienne
              GROUP BY source, latitude, longitude) l
        CROSS JOIN (SELECT TRUNC(CAST({NOW_UTC} AS DATE)) - LEVEL AS jour
                    FROM dual CONNECT BY LEVEL <= 7) c
        LEFT JOIN meteo_quotidienne q
               ON q.source = l.source AND q.latitude = l.latitude
              AND q.longitude = l.longitude AND q.jour = c.jour
        WHERE c.jour >= l.debut
          AND NVL(q.nb_observations, 0) < 24
    """),
)

SETTINGS = {"integration": integration_settings, "mart": mart_settings}

log = logging.getLogger("ingest.quality")


class QualityError(RuntimeError):
    """Au moins un contrôle bloquant a échoué."""


def count_anomalies():
    """Exécute les contrôles, une connexion par schéma. Renvoie {nom: nombre d'anomalies}."""
    results = {}
    for schema, settings in SETTINGS.items():
        with oracledb.connect(**settings()) as conn:
            with conn.cursor() as cur:
                for check in CHECKS:
                    if check.schema == schema:
                        cur.execute(check.sql)
                        results[check.name] = cur.fetchone()[0]
    return results


def evaluate(results):
    """Journalise chaque résultat, puis lève QualityError si un contrôle bloquant échoue."""
    failed = []
    for check in CHECKS:
        anomalies = results[check.name]
        if not anomalies:
            log.info("OK       %s", check.name)
        elif check.severity == ALERTE:
            log.warning("ALERTE   %s : %d anomalie(s)", check.name, anomalies)
        else:
            log.error("ECHEC    %s : %d anomalie(s)", check.name, anomalies)
            failed.append(check.name)
    if failed:
        raise QualityError("Contrôles en échec : " + ", ".join(failed))
    return results


def run():
    return evaluate(count_anomalies())


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        run()
    except (RuntimeError, oracledb.Error):
        log.exception("Contrôle de qualité en échec")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
