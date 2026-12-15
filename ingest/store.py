"""Insertion en staging. Ce module ne connaît ni l'API ni la configuration.

La table est créée par une migration du dépôt SQL : ce module ne crée jamais de table.
"""
import hashlib
import json

import oracledb

INSERT_SQL = (
    "INSERT INTO github_issues_raw (source, endpoint, external_id, run_id, payload, payload_hash) "
    "VALUES (:1, :2, :3, :4, :5, :6)"
)
ORA_UNIQUE_VIOLATION = 1  # ORA-00001


def compute_hash(item):
    """Empreinte SHA-256 d'UN objet, sous une forme canonique."""
    canonical = json.dumps(item, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def store(conn, items, source, endpoint, run_id):
    """Insère un objet par ligne puis commite. Renvoie (insérées, doublons).

    Le commit a lieu ici, avant que l'appelant écrive le checkpoint : si ça plante
    entre les deux, on rejoue la page, et les doublons sont rattrapés par la contrainte.
    """
    inserees = doublons = 0
    with conn.cursor() as cur:  # un seul curseur pour toute la page
        for item in items:
            try:
                cur.execute(
                    INSERT_SQL,
                    [source, endpoint, str(item["id"]), run_id, json.dumps(item), compute_hash(item)],
                )
                inserees += 1
            except oracledb.IntegrityError as exc:
                (error,) = exc.args
                if error.code == ORA_UNIQUE_VIOLATION:  # déjà en base : on compte et on continue
                    doublons += 1
                else:
                    raise
    conn.commit()
    return inserees, doublons