"""Fait passer de FAUX arbres devant les règles, pour montrer qu'ils sont refusés (TP 3, tâche 1).

Les faux arbres portent la source « fausses-donnees » : ils ne se mélangent pas aux vrais
(source « paris-arbres »), et la couche integration ne lit que les vrais.
Relançable : la contrainte UNIQUE des rejets compte un second passage comme des doublons.
Usage : python -m ingest.demo_rejets
"""
import logging
import sys

import oracledb
from dotenv import load_dotenv

from ingest import arbres, db, store

SOURCE = "fausses-donnees"
ENDPOINT = "script:ingest/demo_rejets.py"
BON = {"espece": "platanoides", "hauteurenm": 12, "circonferenceencm": 100, "remarquable": "NON"}

FAUX = [
    {**BON, "idbase": 900000001, "espece": None},
    {**BON, "idbase": 900000002, "hauteurenm": 0},
    {**BON, "idbase": 900000003, "hauteurenm": 112},
    {**BON, "idbase": 900000004, "circonferenceencm": 5000},
    {**BON, "idbase": 900000005, "remarquable": "peut-etre"},
    {**BON, "idbase": 900000006, "espece": "  ", "hauteurenm": "douze"},  # deux défauts
]

log = logging.getLogger("ingest.demo_rejets")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    conformes, refuses = arbres.trier(FAUX)
    for arbre, raisons in refuses:
        log.info("refusé %s : %s", arbre["idbase"], " ; ".join(raisons))
    if conformes:  # un faux arbre accepté voudrait dire qu'une règle est cassée : on n'écrit rien
        log.error("%d faux arbre(s) accepté(s) : règles à vérifier", len(conformes))
        return 1
    try:
        with db.connect() as conn:
            inseres, doublons = store.store_rejets(conn, refuses, SOURCE, ENDPOINT, "demo")
    except (RuntimeError, oracledb.Error):
        log.exception("Échec de l'écriture des faux rejets")
        return 1
    log.info("%d faux arbres : %d ajoutés aux rejets, %d déjà présents", len(FAUX), inseres, doublons)
    return 0


if __name__ == "__main__":
    sys.exit(main())
