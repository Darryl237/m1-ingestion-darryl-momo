"""Connexion à Oracle (schéma staging) et checkpoints des connecteurs.

La configuration vient de l'environnement (fichier .env, voir .env.example).
"""
import os

import oracledb


def db_settings():
    """Lit la configuration de connexion dans l'environnement."""
    try:
        return {
            "user": os.environ["ORACLE_USER"],
            "password": os.environ["ORACLE_PASSWORD"],
            "dsn": os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
        }
    except KeyError as exc:
        raise RuntimeError(
            f"Variable d'environnement manquante : {exc.args[0]} (voir .env.example)"
        ) from None


def connect():
    """Ouvre une connexion Oracle. L'appelant la ferme (with ... as conn)."""
    return oracledb.connect(**db_settings())


def get_checkpoint(conn, connector):
    """Valeur du checkpoint du connecteur, ou None s'il n'en a pas encore."""
    with conn.cursor() as cur:
        cur.execute("SELECT cursor_value FROM checkpoints WHERE connector = :1", [connector])
        row = cur.fetchone()
    return row[0] if row else None


def set_checkpoint(conn, connector, value):
    """Crée ou met à jour le checkpoint, puis commite (une ligne par connecteur)."""
    with conn.cursor() as cur:
        cur.execute(
            "MERGE INTO checkpoints c "
            "USING (SELECT :1 AS connector, :2 AS cursor_value FROM dual) s "
            "ON (c.connector = s.connector) "
            "WHEN MATCHED THEN UPDATE SET c.cursor_value = s.cursor_value, "
            "c.updated_at = SYSTIMESTAMP "
            "WHEN NOT MATCHED THEN INSERT (connector, cursor_value) "
            "VALUES (s.connector, s.cursor_value)",
            [connector, value],
        )
    conn.commit()