"""Charge integration.arbre depuis staging.arbres_raw (typage, nettoyage, dédoublonnage).

Idempotent : un second passage sans nouvelle donnée ne change aucune ligne.
Connexion sous le schéma `integration` (variables INTEGRATION_USER / INTEGRATION_PASSWORD).
Usage manuel : python -m ingest.arbres_integration
"""
import logging
import sys

import oracledb
from dotenv import load_dotenv

from ingest.integration import integration_settings

# 1. JSON_TABLE sort des colonnes typées de chaque payload.
# 2. ROW_NUMBER garde, pour chaque arbre (idbase), la version la plus récente (plus grand id).
# 3. Nettoyage de la variété : la source double les apostrophes ('') ; on les simplifie, puis on
#    retire celles qui encadrent toute la valeur. Libellés de stade rendus lisibles.
# 4. MERGE crée l'arbre s'il manque ; sinon le met à jour seulement si une valeur a changé.
#    DECODE et non <> : avec un NULL, <> vaut « inconnu » et le changement serait ignoré.
MERGE_SQL = """
MERGE INTO arbre t
USING (
    SELECT idbase, espece, genre, libelle, variete, arrondissement, adresse, domanialite,
           hauteur_m, circonference_cm, stade, remarquable, longitude, latitude, raw_id
    FROM (
        SELECT r.id AS raw_id,
               jt.idbase,
               TRIM(jt.espece)              AS espece,
               jt.genre,
               jt.libelle,
               CASE WHEN REPLACE(jt.variete, '''''', '''') LIKE '''%'''
                    THEN TRIM('''' FROM REPLACE(jt.variete, '''''', ''''))
                    ELSE REPLACE(jt.variete, '''''', '''')
               END                          AS variete,
               jt.arrondissement,
               jt.adresse,
               jt.domanialite,
               ROUND(jt.hauteur_m)          AS hauteur_m,
               ROUND(jt.circonference_cm)   AS circonference_cm,
               CASE jt.stade
                   WHEN 'Jeune (arbre)'       THEN 'Jeune'
                   WHEN 'Jeune (arbre)Adulte' THEN 'Jeune adulte'
                   ELSE jt.stade
               END                          AS stade,
               jt.remarquable,
               ROUND(jt.longitude, 6)       AS longitude,
               ROUND(jt.latitude, 6)        AS latitude,
               ROW_NUMBER() OVER (PARTITION BY jt.idbase ORDER BY r.id DESC) AS rn
        FROM staging.arbres_raw r,
             JSON_TABLE(r.payload, '$' COLUMNS (
                 idbase           NUMBER         PATH '$.idbase',
                 espece           VARCHAR2(100)  PATH '$.espece',
                 genre            VARCHAR2(100)  PATH '$.genre',
                 libelle          VARCHAR2(100)  PATH '$.libellefrancais',
                 variete          VARCHAR2(100)  PATH '$.varieteoucultivar',
                 arrondissement   VARCHAR2(50)   PATH '$.arrondissement',
                 adresse          VARCHAR2(200)  PATH '$.adresse',
                 domanialite      VARCHAR2(50)   PATH '$.domanialite',
                 hauteur_m        NUMBER         PATH '$.hauteurenm',
                 circonference_cm NUMBER         PATH '$.circonferenceencm',
                 stade            VARCHAR2(30)   PATH '$.stadedeveloppement',
                 remarquable      VARCHAR2(3)    PATH '$.remarquable',
                 longitude        NUMBER         PATH '$.geo_point_2d.lon',
                 latitude         NUMBER         PATH '$.geo_point_2d.lat'
             )) jt
        WHERE r.source = 'paris-arbres'
    )
    WHERE rn = 1
) s
ON (t.idbase = s.idbase)
WHEN MATCHED THEN UPDATE SET
    t.espece = s.espece, t.genre = s.genre, t.libelle = s.libelle, t.variete = s.variete,
    t.arrondissement = s.arrondissement, t.adresse = s.adresse, t.domanialite = s.domanialite,
    t.hauteur_m = s.hauteur_m, t.circonference_cm = s.circonference_cm, t.stade = s.stade,
    t.remarquable = s.remarquable, t.longitude = s.longitude, t.latitude = s.latitude,
    t.raw_id = s.raw_id, t.loaded_at = SYSTIMESTAMP
    WHERE t.raw_id <= s.raw_id   -- <= : une règle de nettoyage corrigée est aussi répercutée
      AND DECODE(t.espece, s.espece, 0, 1) + DECODE(t.genre, s.genre, 0, 1)
        + DECODE(t.libelle, s.libelle, 0, 1) + DECODE(t.variete, s.variete, 0, 1)
        + DECODE(t.arrondissement, s.arrondissement, 0, 1) + DECODE(t.adresse, s.adresse, 0, 1)
        + DECODE(t.domanialite, s.domanialite, 0, 1) + DECODE(t.hauteur_m, s.hauteur_m, 0, 1)
        + DECODE(t.circonference_cm, s.circonference_cm, 0, 1) + DECODE(t.stade, s.stade, 0, 1)
        + DECODE(t.remarquable, s.remarquable, 0, 1) + DECODE(t.longitude, s.longitude, 0, 1)
        + DECODE(t.latitude, s.latitude, 0, 1) > 0
WHEN NOT MATCHED THEN INSERT (
    idbase, espece, genre, libelle, variete, arrondissement, adresse, domanialite,
    hauteur_m, circonference_cm, stade, remarquable, longitude, latitude, raw_id
) VALUES (
    s.idbase, s.espece, s.genre, s.libelle, s.variete, s.arrondissement, s.adresse, s.domanialite,
    s.hauteur_m, s.circonference_cm, s.stade, s.remarquable, s.longitude, s.latitude, s.raw_id
)
"""
COUNT_SQL = "SELECT count(*) FROM arbre"

log = logging.getLogger("ingest.arbres_integration")


def load():
    """Lance le MERGE. Renvoie (lignes créées ou mises à jour, total en table)."""
    with oracledb.connect(**integration_settings()) as conn:
        with conn.cursor() as cur:
            cur.execute(MERGE_SQL)
            touched = cur.rowcount
            conn.commit()
            cur.execute(COUNT_SQL)
            total = cur.fetchone()[0]
    log.info("integration.arbre : %d ligne(s) créée(s) ou mise(s) à jour, %d au total", touched, total)
    return touched, total


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    try:
        load()
    except (RuntimeError, oracledb.Error):
        log.exception("Échec du chargement de integration.arbre")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
