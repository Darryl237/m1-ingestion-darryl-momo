"""Ingestion des issues et pull requests GitHub (apache/airflow) vers staging.github_issues_raw.

Une ligne par objet renvoyé par l'API. La table est créée par la migration 006 du dépôt
SQL : ce script ne crée jamais de table.
"""
import hashlib
import json
import logging
import sys
import uuid
from datetime import datetime, timezone

import oracledb
import requests
import truststore
from dotenv import load_dotenv

from ingest.meteo import db_settings

# Utilise les certificats de Windows (antivirus qui inspecte le HTTPS).
# La vérification des certificats reste active.
truststore.inject_into_ssl()

SOURCE = "github-issues"
URL = "https://api.github.com/repos/apache/airflow/issues"
PARAMS = {"per_page": 50}
HEADERS = {"Accept": "application/vnd.github+json"}

INSERT_SQL = (
    "INSERT INTO github_issues_raw (source, endpoint, external_id, run_id, payload, payload_hash) "
    "VALUES (:1, :2, :3, :4, :5, :6)"
)
ORA_UNIQUE_VIOLATION = 1  # ORA-00001

log = logging.getLogger("ingest.github_issues")


def fetch():
    """Appelle l'API et renvoie la liste des objets (une page de 50)."""
    resp = requests.get(URL, params=PARAMS, headers=HEADERS, timeout=10)
    resp.raise_for_status()  # 403 / 429 / 5xx : exception, on ne stocke pas une erreur
    return resp.json()  # la liste est à la racine du JSON


def compute_hash(item):
    """Empreinte SHA-256 d'UN objet, sous une forme canonique."""
    canonical = json.dumps(item, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def store(items, run_id):
    """Insère un objet par ligne. Renvoie (insérées, doublons)."""
    inserees = doublons = 0
    with oracledb.connect(**db_settings()) as conn:
        with conn.cursor() as cur:  # un seul curseur pour toute la boucle
            for item in items:
                try:
                    cur.execute(
                        INSERT_SQL,
                        [SOURCE, URL, str(item["id"]), run_id, json.dumps(item), compute_hash(item)],
                    )
                    inserees += 1
                except oracledb.IntegrityError as exc:
                    (error,) = exc.args
                    if error.code == ORA_UNIQUE_VIOLATION:  # déjà en base : on compte et on continue
                        doublons += 1
                    else:
                        raise
        conn.commit()  # un seul commit, à la fin
    return inserees, doublons


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        items = fetch()
        inserees, doublons = store(items, run_id)
    except (requests.RequestException, oracledb.Error, RuntimeError):
        log.exception("Échec de l'ingestion (run %s)", run_id)
        return 1
    log.info("run %s : %d insérées, %d doublons", run_id, inserees, doublons)
    return 0


if __name__ == "__main__":
    sys.exit(main())