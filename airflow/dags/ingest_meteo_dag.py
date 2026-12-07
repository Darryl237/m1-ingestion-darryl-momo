"""DAG Airflow : ingestion horaire de la météo courante (Open-Meteo), puis chargement et contrôle de integration et mart.

1. ingerer  : appel d'API, insertion dans staging.meteo_raw (ingest/meteo.py)
2. integrer : typage et dédoublonnage vers integration.meteo_observation (ingest/integration.py)
3. agreger  : synthèse quotidienne dans mart.meteo_quotidienne (ingest/mart.py)
4. controler : contrôles de qualité des trois couches (ingest/quality.py)
Le DAG ne fait que planifier, rejouer en cas d'échec et garder la trace.
"""
import logging
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task, get_current_context

log = logging.getLogger(__name__)


@dag(
    dag_id="ingest_meteo",
    schedule="@hourly",                    # une exécution par heure (l'API se met à jour toutes les 15 min)
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,                         # pas de rattrapage : l'API ne donne que la météo « maintenant »
    max_active_runs=1,                     # jamais deux ingestions en même temps
    is_paused_upon_creation=True,          # on l'active nous-mêmes après un test manuel
    default_args={
        "retries": 2,                      # 2 nouvelles tentatives si l'API ou la base échoue
        "retry_delay": timedelta(minutes=2),
    },
    tags=["meteo", "ingestion", "staging"],
)
def ingest_meteo():
    @task
    def ingerer():
        # Import tardif : le module n'est chargé qu'à l'exécution, pas à chaque lecture du DAG.
        from ingest import meteo as ingestion

        run_id = get_current_context()["run_id"]
        payload, endpoint = ingestion.fetch()          # lève une exception si l'API échoue
        inserted = ingestion.store(payload, endpoint, run_id)
        log.info("run %s : %d ligne insérée", run_id, inserted)
        return inserted

    @task
    def integrer():
        from ingest import integration

        touched, total = integration.load()
        return {"touchees": touched, "total": total}

    @task
    def agreger():
        from ingest import mart

        touched, total = mart.load()
        return {"jours_touches": touched, "total": total}

    # Pas de reprise : relire les mêmes données donnerait le même résultat.
    @task(retries=0)
    def controler():
        from ingest import quality

        return quality.run()    # lève QualityError : la tâche passe en échec

    ingerer() >> integrer() >> agreger() >> controler()


ingest_meteo()
