"""Extraction incrémentale de PostgreSQL (shop.commandes) vers staging.commandes_raw.

Watermark : on ne lit que les lignes modifiées après la dernière date enregistrée.
Usage : python -m ingest.pg_commandes
"""
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import oracledb
import psycopg
from dotenv import load_dotenv

from ingest import db, store

SOURCE = "pg_shop"
ENDPOINT = "shop.public.commandes"
TABLE = "commandes_raw"
CONNECTOR = "pg_commandes"  # nom de la ligne dans la table checkpoints
DEBUT = "1970-01-01T00:00:00+00:00"  # premier run : tout est plus récent
TAILLE_LOT = 500

# to_jsonb(c) : PostgreSQL construit lui-même le JSON de la ligne complète.
SELECT_SQL = """
SELECT to_jsonb(c), c.updated_at
FROM commandes c
WHERE c.updated_at > %s::timestamptz
ORDER BY c.updated_at, c.id
LIMIT %s
"""

# Intervalle [start, end[ : la borne de fin est exclue, deux jours voisins ne se chevauchent pas.
BETWEEN_SQL = """
SELECT to_jsonb(c)
FROM commandes c
WHERE c.updated_at >= %s::timestamptz AND c.updated_at < %s::timestamptz
ORDER BY c.updated_at, c.id
"""

log = logging.getLogger("ingest.pg_commandes")


def pg_dsn():
    try:
        return os.environ["PG_DSN"]
    except KeyError:
        raise RuntimeError("Variable d'environnement manquante : PG_DSN (voir .env.example)") from None


def fetch_batch(pg, watermark, limit=TAILLE_LOT):
    """Renvoie (commandes, nouveau watermark). Lot vide : le watermark ne change pas."""
    lignes = pg.execute(SELECT_SQL, (watermark, limit)).fetchall()
    if not lignes:
        return [], watermark
    return [commande for commande, _ in lignes], lignes[-1][1].isoformat()


def fetch_between(pg, start, end):
    """Commandes modifiées dans [start, end[. L'appelant choisit les dates : c'est rejouable."""
    lignes = pg.execute(BETWEEN_SQL, (start.isoformat(), end.isoformat())).fetchall()
    return [commande for (commande,) in lignes]


def ingest(pg, conn, run_id, limit=TAILLE_LOT):
    """Lit lot par lot jusqu'à épuisement. Renvoie (lues, insérées, doublons)."""
    watermark = db.get_checkpoint(conn, CONNECTOR) or DEBUT
    lues = inserees = doublons = 0
    while True:
        commandes, watermark_suivant = fetch_batch(pg, watermark, limit)
        if not commandes:
            return lues, inserees, doublons
        ins, dup = store.store(conn, commandes, SOURCE, ENDPOINT, run_id, table=TABLE, id_field="id")
        db.set_checkpoint(conn, CONNECTOR, watermark_suivant)  # toujours APRÈS le commit des lignes
        watermark = watermark_suivant
        lues, inserees, doublons = lues + len(commandes), inserees + ins, doublons + dup
        log.info("lot de %d : %d insérées, %d doublons, watermark %s", len(commandes), ins, dup, watermark)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        # timezone=UTC : les dates du JSON s'écrivent toujours pareil, donc l'empreinte aussi.
        with psycopg.connect(pg_dsn(), options="-c timezone=UTC") as pg, db.connect() as conn:
            lues, inserees, doublons = ingest(pg, conn, run_id)
    except (psycopg.Error, oracledb.Error, RuntimeError):
        log.exception("Échec de l'extraction (run %s)", run_id)
        return 1
    log.info("run %s : %d lues, %d insérées, %d doublons", run_id, lues, inserees, doublons)
    return 0


if __name__ == "__main__":
    sys.exit(main())