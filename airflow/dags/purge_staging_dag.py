"""DAG Airflow : purge quotidienne de staging.meteo_raw (rétention de 30 jours par défaut).

La logique (requête, durée) est dans ingest/purge.py.
"""
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="purge_staging",
    schedule="@daily",                     # une fois par jour, à minuit UTC
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,                         # inutile de rejouer les jours manqués : une purge suffit
    max_active_runs=1,
    is_paused_upon_creation=True,          # activé à la main après un test
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["meteo", "purge", "staging"],
)
def purge_staging():
    @task
    def purger():
        from ingest import purge as purge_module

        deleted, remaining, size_mb = purge_module.purge(purge_module.retention_days())
        return {"supprimees": deleted, "restantes": remaining, "taille_mo": size_mb}

    purger()


purge_staging()
