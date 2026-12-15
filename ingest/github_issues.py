"""Connecteur GitHub issues vers staging.github_issues_raw.

Ce module ne fait qu'assembler : ingest.http (réseau), ingest.store (insertion)
et ingest.db (connexion Oracle, checkpoints). La table est créée par la migration 006
du dépôt SQL, la table des checkpoints par la migration 007.

Pagination : on suit l'en-tête Link (rel="next") jusqu'à ce que l'API n'en indique plus.
Après chaque page : insertion, commit, puis checkpoint (dans cet ordre, jamais l'inverse).
"""
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import oracledb
from dotenv import load_dotenv

from ingest import db, http, store

SOURCE = "github-issues"  # nom de la source (colonne source) et préfixe de la clé du checkpoint
PARAMS = {"per_page": 50, "state": "all"}  # state=all : issues ouvertes ET fermées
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


def request_headers():
    """En-têtes de requête. Le token (facultatif, dans .env) passe de 60 à 5000 appels/heure."""
    headers = dict(HEADERS)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def first_page_url(base_url):
    """URL de la première page, paramètres compris : les pages suivantes sont déjà complètes.

    Les paramètres déjà présents dans l'URL (ex. ?labels=bug) sont conservés ; les nôtres
    (per_page, state) l'emportent en cas de doublon.
    """
    parts = urlparse(base_url)
    query = dict(parse_qsl(parts.query))
    query.update(PARAMS)
    return urlunparse(parts._replace(query=urlencode(query)))


def checkpoint_key(base_url):
    """Clé du checkpoint : un par dépôt suivi (github-issues:repos/<proprietaire>/<depot>/issues).

    On ne compare pas les URL : GitHub renvoie ses pages suivantes sous /repositories/<id>/...,
    qui ne ressemble pas à l'URL de départ.
    """
    parts = urlparse(base_url)
    suffix = f"?{parts.query}" if parts.query else ""  # un filtre différent = un autre checkpoint
    return f"{SOURCE}:{parts.path.strip('/')}{suffix}"


def starting_url(conn, key, start):
    """Où commencer : au checkpoint s'il pointe ailleurs que le début, sinon à la première page."""
    cursor = db.get_checkpoint(conn, key)
    if cursor and cursor != start:
        log.info("Reprise au checkpoint : %s", cursor)
        return cursor
    return start


def ingest(conn, base_url, run_id):
    """Pagine jusqu'au bout. Renvoie (pages, insérées, doublons)."""
    headers = request_headers()
    key = checkpoint_key(base_url)
    start = first_page_url(base_url)
    url = starting_url(conn, key, start)
    pages = inserees = doublons = 0
    while url:
        resp = http.get_with_retry(url, headers=headers)
        items = resp.json()
        ins, dup = store.store(conn, items, SOURCE, url, run_id)  # insère puis COMMIT
        next_url = resp.links.get("next", {}).get("url")  # absent sur la dernière page
        # Le checkpoint vient APRÈS le commit : une panne entre les deux fait rejouer
        # la page (doublons rattrapés par la contrainte), jamais perdre une page.
        # Fin de pagination : on remet le checkpoint au début pour le prochain run.
        db.set_checkpoint(conn, key, next_url or start)
        pages += 1
        inserees += ins
        doublons += dup
        log.info(
            "page %d : %s | %d objets | %d insérées, %d doublons | quota restant : %s",
            pages, url, len(items), ins, dup, resp.headers.get("X-RateLimit-Remaining", "?"),
        )
        url = next_url
    return pages, inserees, doublons


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        base_url = api_url()
        with db.connect() as conn:
            pages, inserees, doublons = ingest(conn, base_url, run_id)
    except (http.HttpError, oracledb.Error, RuntimeError):  # HttpError est un RuntimeError
        log.exception("Échec de l'ingestion (run %s)", run_id)
        return 1
    log.info("run %s : %d pages, %d insérées, %d doublons", run_id, pages, inserees, doublons)
    return 0


if __name__ == "__main__":
    sys.exit(main())
