"""Les étapes du pipeline quotidien. Le DAG les appelle ; il ne contient aucune règle métier.

Entre deux étapes, les données passent par des fichiers : Airflow ne transporte que des chemins
et des compteurs (XCom).
"""
import json
from datetime import timedelta, timezone
from pathlib import Path

import oracledb
import psycopg

from ingest import commandes, db, integration, mart, meteo, meteo_jour, pg_commandes, store, validation_jour

REGLES = {"meteo": validation_jour.raisons_meteo, "commandes": validation_jour.raisons_commande}


def intervalle(logical_date, run_after):
    """[00:00, 00:00 le lendemain[ UTC : le jour de la date logique du run.

    Planifié ou backfill : la date logique est le jour à traiter. Déclenché à la main : la date
    choisie, sinon (ou si ce jour n'est pas terminé au moment du run) la veille.
    """
    jour = (logical_date or run_after).astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if jour + timedelta(days=1) > run_after:
        jour -= timedelta(days=1)
    return jour, jour + timedelta(days=1)


def _ecrire(dossier, nom, contenu):
    chemin = Path(dossier) / f"{nom}.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
    return str(chemin)


def _lire(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def oracle_disponible():
    try:
        with db.connect():
            return True
    except oracledb.Error:
        return False


PUBLIE = "pipeline_publie"   # checkpoint : jusqu'où le staging a été porté jusqu'au mart


def _position(conn):
    """Derniers identifiants du staging, sous la forme "meteo:commandes"."""
    with conn.cursor() as cur:
        cur.execute("SELECT (SELECT NVL(MAX(id), 0) FROM meteo_raw), "
                    "(SELECT NVL(MAX(id), 0) FROM commandes_raw) FROM dual")
        meteo_max, commandes_max = cur.fetchone()
    return f"{meteo_max}:{commandes_max}"


def extraire_meteo(lieux, jour, dossier):
    items = [item for lieu, (lat, lon) in lieux.items()
             for item in meteo_jour.fetch_day(lieu, lat, lon, jour)]
    return _ecrire(dossier, "meteo", items)


def extraire_commandes(debut, fin, dossier):
    with psycopg.connect(pg_commandes.pg_dsn(), options="-c timezone=UTC", connect_timeout=10) as pg:
        items = pg_commandes.fetch_between(pg, debut, fin)
    return _ecrire(dossier, "commandes", items)


def valider(chemins, dossier):
    """chemins : {"meteo": fichier, "commandes": fichier}. Écrit les valides et les rejets à côté."""
    resultat = {"rejets": 0}
    for nom, chemin in chemins.items():
        valides, rejets = validation_jour.separer(_lire(chemin), REGLES[nom])
        resultat[nom] = _ecrire(dossier, f"{nom}_valides", valides)
        _ecrire(dossier, f"{nom}_rejets", rejets)
        resultat["rejets"] += len(rejets)
    return resultat


def _charger_meteo(conn, items, run_id):
    inserees = 0
    with conn.cursor() as cur:
        for item in items:
            params = [meteo.SOURCE, meteo_jour.URL, run_id, json.dumps(item), meteo.compute_hash(item)]
            inserees += store._inserer(cur, meteo.INSERT_SQL, params)
    conn.commit()
    return inserees


def charger(chemins, run_id):
    """Insère en staging. Renvoie des compteurs ; rejouer la même journée n'insère rien."""
    meteo_items, commandes_items = _lire(chemins["meteo"]), _lire(chemins["commandes"])
    with db.connect() as conn:
        nb_meteo = _charger_meteo(conn, meteo_items, run_id)
        nb_commandes, _ = store.store(conn, commandes_items, pg_commandes.SOURCE, pg_commandes.ENDPOINT,
                                      run_id, table=pg_commandes.TABLE)
        position = _position(conn)
        # Vrai aussi quand un run précédent a chargé le staging puis échoué avant le mart.
        a_publier = position != db.get_checkpoint(conn, PUBLIE)
    lues = len(meteo_items) + len(commandes_items)
    return {"lues": lues, "meteo": nb_meteo, "commandes": nb_commandes,
            "inserees": nb_meteo + nb_commandes, "position": position, "a_publier": a_publier}


def integrer():
    return {"meteo": integration.load()[0], "commandes": commandes.load_integration()}


def publier(position):
    """Charge le mart, puis note que le staging est publié jusqu'à `position`."""
    resultat = {"meteo": mart.load()[0], "commandes": commandes.load_mart()}
    with db.connect() as conn:
        db.set_checkpoint(conn, PUBLIE, position)
    return resultat
