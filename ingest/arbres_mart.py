"""Charge mart.arbres_par_arrondissement depuis integration.arbre.

Question : quelle est la taille moyenne des arbres dans chaque arrondissement ?
Idempotent : un second passage sans nouvelle donnée ne change aucune ligne.
Connexion sous le schéma `mart` (variables MART_USER / MART_PASSWORD).
Usage manuel : python -m ingest.arbres_mart
"""
import logging
import sys

import oracledb
from dotenv import load_dotenv

from ingest.mart import mart_settings

# Retire les arrondissements qui n'ont plus aucun arbre : MERGE ne supprime pas les réponses périmées.
DELETE_SQL = """
DELETE FROM arbres_par_arrondissement m
WHERE NOT EXISTS (SELECT 1 FROM integration.arbre a WHERE a.arrondissement = m.arrondissement)
"""
# GROUP BY calcule une réponse par arrondissement ; MERGE ne réécrit que les réponses qui ont changé.
MERGE_SQL = """
MERGE INTO arbres_par_arrondissement t
USING (
    SELECT arrondissement,
           ROUND(AVG(hauteur_m), 1)        AS hauteur_moyenne_m,
           ROUND(AVG(circonference_cm), 1) AS circonference_moyenne_cm,
           COUNT(*)                        AS nb_arbres
    FROM integration.arbre
    GROUP BY arrondissement
) s
ON (t.arrondissement = s.arrondissement)
WHEN MATCHED THEN UPDATE SET
    t.hauteur_moyenne_m = s.hauteur_moyenne_m,
    t.circonference_moyenne_cm = s.circonference_moyenne_cm,
    t.nb_arbres = s.nb_arbres,
    t.maj_le = SYSTIMESTAMP
    WHERE DECODE(t.hauteur_moyenne_m, s.hauteur_moyenne_m, 0, 1)
        + DECODE(t.circonference_moyenne_cm, s.circonference_moyenne_cm, 0, 1)
        + DECODE(t.nb_arbres, s.nb_arbres, 0, 1) > 0
WHEN NOT MATCHED THEN INSERT (arrondissement, hauteur_moyenne_m, circonference_moyenne_cm, nb_arbres)
    VALUES (s.arrondissement, s.hauteur_moyenne_m, s.circonference_moyenne_cm, s.nb_arbres)
"""
COUNT_SQL = "SELECT count(*) FROM arbres_par_arrondissement"

log = logging.getLogger("ingest.arbres_mart")


def load():
    """Supprime les réponses périmées puis MERGE. Renvoie (lignes changées, total en table)."""
    with oracledb.connect(**mart_settings()) as conn:
        with conn.cursor() as cur:
            cur.execute(DELETE_SQL)
            touched = cur.rowcount
            cur.execute(MERGE_SQL)
            touched += cur.rowcount
            conn.commit()
            cur.execute(COUNT_SQL)
            total = cur.fetchone()[0]
    log.info("mart.arbres_par_arrondissement : %d ligne(s) changée(s), %d au total", touched, total)
    return touched, total


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        load()
    except (RuntimeError, oracledb.Error):
        log.exception("Échec du chargement de mart.arbres_par_arrondissement")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
