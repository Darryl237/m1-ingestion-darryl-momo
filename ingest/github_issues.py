"""Connecteur GitHub issues vers staging.github_issues_raw.

Ce module ne fait qu'assembler : ingest.http (réseau), ingest.store (insertion)
et ingest.db (connexion Oracle). La table est créée par la migration 006 du dépôt SQL.
"""
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import oracledb
import requests
from dotenv import load_dotenv

from ingest import db, http, store

SOURCE = "github-issues"
PARAMS = {"per_page": 50}
HEADERS = {"Accept": "application/vnd.github+json"}

log = logging.getLogger("ingest.github_issues")


def api_url():
    """URL de départ de l'API, lue dans l'environnement (.env)."""
    try:
        return os.environ["GITHUB_API_URL"]
    except KeyError:
        raise RuntimeError(
            "Variable d'environnement manquante : GITHUB_API_URL (voir .env.example)"
        ) from None


def fetch(url):
    """Appelle l'API et renvoie la liste des objets (une page de 50)."""
    return http.get(url, params=PARAMS, headers=HEADERS).json()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        url = api_url()
        items = fetch(url)
        with db.connect() as conn:
            inserees, doublons = store.store(conn, items, SOURCE, url, run_id)
    except (requests.RequestException, oracledb.Error, RuntimeError):
        log.exception("Échec de l'ingestion (run %s)", run_id)
        return 1
    log.info("run %s : %d insérées, %d doublons", run_id, inserees, doublons)
    return 0


if __name__ == "__main__":
    sys.exit(main())
