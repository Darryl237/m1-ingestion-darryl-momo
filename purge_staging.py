"""Purge de staging.meteo_raw : supprime les lignes plus anciennes que la durée de rétention.

Durée par défaut : 30 jours (RETENTION_DAYS dans l'environnement pour la changer).
Usage manuel : python purge_staging.py [jours]
"""
import logging
import os
import sys

import oracledb
from dotenv import load_dotenv

from ingest_meteo import db_settings

DEFAULT_RETENTION_DAYS = 30

# NUMTODSINTERVAL(n, 'DAY') : n jours exprimés comme un intervalle, soustrait à l'instant présent.
# La comparaison porte sur ingested_at (date d'arrivée chez nous), pas sur la date de la donnée.
DELETE_SQL = "DELETE FROM meteo_raw WHERE ingested_at < SYSTIMESTAMP - NUMTODSINTERVAL(:days, 'DAY')"
# Taille réelle du schéma : table + colonne JSON (stockée à part) + index.
SIZE_SQL = "SELECT ROUND(NVL(SUM(bytes), 0) / 1024 / 1024, 2) FROM user_segments"
COUNT_SQL = "SELECT count(*) FROM meteo_raw"

log = logging.getLogger("purge_staging")


def retention_days(arg=None):
    """Durée de rétention : argument, sinon RETENTION_DAYS, sinon 30. Doit être un entier > 0."""
    value = arg if arg is not None else os.environ.get("RETENTION_DAYS", DEFAULT_RETENTION_DAYS)
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Durée de rétention invalide : {value!r}") from None
    if days < 1:
        raise ValueError("La durée de rétention doit être d'au moins 1 jour")
    return days


def purge(days):
    """Supprime les lignes de plus de `days` jours. Renvoie (lignes supprimées, lignes restantes, taille en Mo)."""
    with oracledb.connect(**db_settings()) as conn:
        with conn.cursor() as cur:
            cur.execute(DELETE_SQL, {"days": days})
            deleted = cur.rowcount
            conn.commit()
            cur.execute(COUNT_SQL)
            remaining = cur.fetchone()[0]
            cur.execute(SIZE_SQL)
            size_mb = float(cur.fetchone()[0])
    log.info("purge > %d jours : %d supprimée(s), %d restante(s), schéma %.2f Mo", days, deleted, remaining, size_mb)
    return deleted, remaining, size_mb


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        purge(retention_days(argv[1] if len(argv) > 1 else None))
    except (ValueError, RuntimeError, oracledb.Error):
        log.exception("Échec de la purge")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
