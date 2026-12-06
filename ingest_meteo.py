"""Ingestion de la météo courante (Open-Meteo) vers staging.meteo_raw.

Une exécution = un appel d'API = au plus une ligne insérée, telle que reçue.
La connexion à Oracle est configurée par des variables d'environnement
(voir .env.example).
"""
import hashlib
import json
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import oracledb
import requests
import truststore
from dotenv import load_dotenv

# Utilise les certificats de Windows : nécessaire quand un antivirus inspecte le HTTPS.
# La vérification des certificats reste active.
truststore.inject_into_ssl()

SOURCE = "open-meteo"
URL = "https://api.open-meteo.com/v1/forecast"
PARAMS = {"latitude": 48.85, "longitude": 2.35, "current": "temperature_2m,wind_speed_10m"}

# Champs qui changent à chaque appel sans que la donnée météo change.
# Ils sont stockés tels quels, mais exclus de l'empreinte anti-doublon.
VOLATILE_KEYS = frozenset({"generationtime_ms"})

INSERT_SQL = (
    "INSERT INTO meteo_raw (source, endpoint, run_id, payload, payload_hash) "
    "VALUES (:1, :2, :3, :4, :5)"
)
ORA_UNIQUE_VIOLATION = 1  # ORA-00001

log = logging.getLogger("ingest_meteo")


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


def fetch():
    """Appelle l'API. Renvoie la réponse brute (un dict) et l'URL appelée."""
    resp = requests.get(URL, params=PARAMS, timeout=10)
    resp.raise_for_status()  # 4xx / 5xx : exception, on ne stocke pas une erreur
    return resp.json(), resp.url


def compute_hash(payload):
    """Empreinte SHA-256 du contenu stable de la réponse."""
    stable = {k: v for k, v in payload.items() if k not in VOLATILE_KEYS}
    canonical = json.dumps(stable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def store(payload, endpoint, run_id):
    """Insère le payload tel quel dans meteo_raw. Renvoie 1 si inséré, 0 si doublon."""
    raw = json.dumps(payload)
    with oracledb.connect(**db_settings()) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    INSERT_SQL,
                    [SOURCE, endpoint, run_id, raw, compute_hash(payload)],
                )
                conn.commit()
                return 1
            except oracledb.IntegrityError as exc:
                (error,) = exc.args
                if error.code == ORA_UNIQUE_VIOLATION:  # déjà en base : rien à faire
                    return 0
                raise


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    try:
        payload, endpoint = fetch()
        inserted = store(payload, endpoint, run_id)
    except (requests.RequestException, oracledb.Error, RuntimeError):
        log.exception("Échec de l'ingestion (run %s)", run_id)
        return 1
    log.info("run %s : %d ligne insérée", run_id, inserted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
