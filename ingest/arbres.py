"""Connecteur arbres de Paris vers staging.arbres_raw.

Ce module ne fait qu'assembler : ingest.http (réseau), ingest.store (insertion)
et ingest.db (connexion Oracle, checkpoints). La table est créée par la migration 008
du dépôt SQL, la table des checkpoints par la migration 007.

Pagination par clé : l'API refuse offset + limit > 10 000. On demande donc les arbres
triés par idbase, puis « idbase > dernier idbase vu » (le curseur). Un curseur reste
valable malgré les trous dans les identifiants, ce qu'un calcul « +1 » ne permettrait pas.
Après chaque page : insertion, commit, puis checkpoint (dans cet ordre, jamais l'inverse).
"""
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import oracledb
from dotenv import load_dotenv

from ingest import db, http, store, verifier 

SOURCE = "paris-arbres"  # colonne source et clé du checkpoint
TABLE = "arbres_raw"
TABLE_REJETS = "arbres_rejets"
ID_FIELD = "idbase"
PAGE_SIZE = 100  # maximum accepté par l'API

log = logging.getLogger("ingest.arbres")


def page_params(cursor):
    """Paramètres de l'appel pour les arbres dont idbase dépasse le curseur."""
    return {
        "limit": PAGE_SIZE,
        "order_by": ID_FIELD,
        "where": f"{ID_FIELD} > {int(cursor)}",  # int() : seul un nombre entre dans le where
    }

def api_url():
    """URL de l'API, lue dans l'environnement (.env)."""
    try:
        return os.environ["PARIS_ARBRES_URL"]
    except KeyError:
        raise RuntimeError(
            "Variable d'environnement manquante : PARIS_ARBRES_URL (voir .env.example)"
        ) from None


def max_pages():
    """Nombre maximal de pages par exécution (ARBRES_MAX_PAGES). Absent : pas de limite."""
    raw = os.environ.get("ARBRES_MAX_PAGES")
    return int(raw) if raw else None


def trier(items):
    """Sépare une page en (conformes, refusés). Un refusé est un couple (arbre, [raisons])."""
    conformes, refuses = [], []
    for arbre in items:
        raisons = verifier.verifier(arbre)
        if raisons:
            refuses.append((arbre, raisons))
        else:
            conformes.append(arbre)
    return conformes, refuses


def ingest(conn, base_url, run_id, limit_pages=None):
    """Pagine par clé, vérifie, puis range. Renvoie (pages, insérées, doublons, refusés)."""
    cursor = db.get_checkpoint(conn, SOURCE) or "0"
    if cursor != "0":
        log.info("Reprise au checkpoint : idbase > %s", cursor)
    pages = inserees = doublons = rejets = 0
    while limit_pages is None or pages < limit_pages:
        resp = http.get_with_retry(base_url, params=page_params(cursor))
        items = resp.json()["results"]
        if not items:  # plus aucun arbre après le curseur : le jeu est terminé
            db.set_checkpoint(conn, SOURCE, "0")  # le prochain run repartira du début
            break
        conformes, refuses = trier(items)  # les règles AVANT l'entrée en staging
        ins, dup = store.store(
            conn, conformes, SOURCE, resp.url, run_id, table=TABLE, id_field=ID_FIELD
        )
        store.store_rejets(
            conn, refuses, SOURCE, resp.url, run_id, table=TABLE_REJETS, id_field=ID_FIELD
        )
        cursor = str(items[-1][ID_FIELD])  # dernier de la PAGE, refusé ou non
        db.set_checkpoint(conn, SOURCE, cursor)  # APRÈS les deux commits, jamais avant
        pages += 1
        inserees += ins
        doublons += dup
        rejets += len(refuses)
        log.info(
            "page %d : idbase jusqu'à %s | %d objets | %d insérées, %d doublons, %d refusés",
            pages, cursor, len(items), ins, dup, len(refuses),
        )
    return pages, inserees, doublons, rejets

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        base_url = api_url()
        with db.connect() as conn:
          pages, inserees, doublons, rejets = ingest(conn, base_url, run_id, max_pages())
    except (http.HttpError, oracledb.Error, RuntimeError, ValueError):
        log.exception("Échec de l'ingestion (run %s)", run_id)
        return 1
        log.info(
        "run %s : %d pages, %d insérées, %d doublons, %d refusés", run_id, pages, inserees, doublons, rejets
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())