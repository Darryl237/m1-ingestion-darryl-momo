"""Commandes : staging.commandes_raw -> integration.commande -> mart.commandes_par_jour.

Les deux MERGE sont relançables : sans nouveauté, ils ne touchent aucune ligne.
"""
import oracledb

from ingest import integration, mart

# On garde la version la plus récente de chaque commande (date de modification, puis ordre d'arrivée).
# Une version plus ancienne n'écrase jamais une plus récente : WHERE s.modifie_le > t.modifie_le.
INTEGRATION_SQL = """
MERGE INTO commande t
USING (
    SELECT raw_id, commande_id, client_id, montant, statut,
           TO_TIMESTAMP(REGEXP_SUBSTR(cree, '^[^+]+'), 'YYYY-MM-DD"T"HH24:MI:SS.FF')    AS cree_le,
           TO_TIMESTAMP(REGEXP_SUBSTR(modifie, '^[^+]+'), 'YYYY-MM-DD"T"HH24:MI:SS.FF') AS modifie_le
    FROM (
        SELECT r.id AS raw_id, j.*,
               ROW_NUMBER() OVER (PARTITION BY j.commande_id ORDER BY j.modifie DESC, r.id DESC) AS rn
        FROM staging.commandes_raw r,
             JSON_TABLE(r.payload, '$' COLUMNS (
                 commande_id NUMBER       PATH '$.id',
                 client_id   NUMBER       PATH '$.client_id',
                 montant     NUMBER       PATH '$.montant',
                 statut      VARCHAR2(20) PATH '$.statut',
                 cree        VARCHAR2(40) PATH '$.created_at',
                 modifie     VARCHAR2(40) PATH '$.updated_at'
             )) j
    )
    WHERE rn = 1
) s
ON (t.commande_id = s.commande_id)
WHEN MATCHED THEN UPDATE SET
    t.client_id = s.client_id, t.montant = s.montant, t.statut = s.statut,
    t.modifie_le = s.modifie_le, t.raw_id = s.raw_id, t.maj_le = SYSTIMESTAMP
    WHERE s.modifie_le > t.modifie_le
WHEN NOT MATCHED THEN INSERT (commande_id, client_id, montant, statut, cree_le, modifie_le, raw_id)
    VALUES (s.commande_id, s.client_id, s.montant, s.statut, s.cree_le, s.modifie_le, s.raw_id)
"""

MART_SQL = """
MERGE INTO commandes_par_jour t
USING (
    SELECT CAST(TRUNC(cree_le) AS DATE) AS jour,
           COUNT(*)                     AS nb_commandes,
           SUM(montant)                 AS montant_total,
           SUM(CASE WHEN statut = 'annulee' THEN 1 ELSE 0 END) AS nb_annulees
    FROM integration.commande
    GROUP BY CAST(TRUNC(cree_le) AS DATE)
) s
ON (t.jour = s.jour)
WHEN MATCHED THEN UPDATE SET
    t.nb_commandes = s.nb_commandes, t.montant_total = s.montant_total,
    t.nb_annulees = s.nb_annulees, t.maj_le = SYSTIMESTAMP
    WHERE t.nb_commandes <> s.nb_commandes OR t.montant_total <> s.montant_total
       OR t.nb_annulees <> s.nb_annulees
WHEN NOT MATCHED THEN INSERT (jour, nb_commandes, montant_total, nb_annulees)
    VALUES (s.jour, s.nb_commandes, s.montant_total, s.nb_annulees)
"""


def _executer(settings, sql):
    with oracledb.connect(**settings) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            touchees = cur.rowcount
        conn.commit()
    return touchees


def load_integration():
    return _executer(integration.integration_settings(), INTEGRATION_SQL)


def load_mart():
    return _executer(mart.mart_settings(), MART_SQL)
