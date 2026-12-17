"""Insertion en staging. Ce module ne connaît ni l'API ni la configuration.

Les tables sont créées par des migrations du dépôt SQL : ce module ne crée jamais de table.
"""
import hashlib
import json

import oracledb

ORA_UNIQUE_VIOLATION = 1  # ORA-00001


def _nom_de_table(table):
    """Un nom de table ne peut pas être une variable liée : on le valide (lettres, chiffres, _)."""
    if not table.isidentifier():  # garde contre l'injection SQL
        raise ValueError(f"Nom de table invalide : {table!r}")
    return table


def insert_sql(table):
    """Requête d'insertion pour une table de staging."""
    return (
        f"INSERT INTO {_nom_de_table(table)} (source, endpoint, external_id, run_id, payload, payload_hash) "
        "VALUES (:1, :2, :3, :4, :5, :6)"
    )


def insert_rejet_sql(table):
    """Requête d'insertion pour une table de rejets (avec la raison)."""
    return (
        f"INSERT INTO {_nom_de_table(table)} "
        "(source, endpoint, external_id, run_id, reason, payload, payload_hash) "
        "VALUES (:1, :2, :3, :4, :5, :6, :7)"
    )


def compute_hash(item):
    """Empreinte SHA-256 d'UN objet, sous une forme canonique."""
    canonical = json.dumps(item, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _inserer(cur, sql, params):
    """Insère une ligne. Renvoie True si elle est insérée, False si elle existait déjà (ORA-00001)."""
    try:
        cur.execute(sql, params)
        return True
    except oracledb.IntegrityError as exc:
        (error,) = exc.args
        if error.code == ORA_UNIQUE_VIOLATION:  # déjà en base : on compte et on continue
            return False
        raise


def store(conn, items, source, endpoint, run_id, table="github_issues_raw", id_field="id"):
    """Insère un objet par ligne puis commite. Renvoie (insérées, doublons).

    Le commit a lieu ici, avant que l'appelant écrive le checkpoint : si ça plante
    entre les deux, on rejoue la page, et les doublons sont rattrapés par la contrainte.
    """
    sql = insert_sql(table)  # validé une seule fois par page
    inserees = doublons = 0
    with conn.cursor() as cur:  # un seul curseur pour toute la page
        for item in items:
            params = [source, endpoint, str(item[id_field]), run_id, json.dumps(item), compute_hash(item)]
            if _inserer(cur, sql, params):
                inserees += 1
            else:
                doublons += 1
    conn.commit()
    return inserees, doublons


def store_rejets(conn, rejets, source, endpoint, run_id, table="arbres_rejets", id_field="idbase"):
    """Conserve les objets refusés avec leur raison, puis commite. Renvoie (insérés, doublons).

    `rejets` est une liste de couples (objet, [raisons]). On ne jette rien : l'objet est gardé tel quel.
    """
    sql = insert_rejet_sql(table)
    inseres = doublons = 0
    with conn.cursor() as cur:
        for item, raisons in rejets:
            identifiant = item.get(id_field)  # peut manquer : c'est parfois le motif du rejet
            params = [
                source, endpoint, None if identifiant is None else str(identifiant), run_id,
                " ; ".join(raisons)[:1000], json.dumps(item), compute_hash(item),
            ]
            if _inserer(cur, sql, params):
                inseres += 1
            else:
                doublons += 1
    conn.commit()
    return inseres, doublons