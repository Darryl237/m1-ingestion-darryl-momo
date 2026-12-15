"""Connexion à Oracle (schéma staging). Les checkpoints viendront ici (étape 1.4).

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