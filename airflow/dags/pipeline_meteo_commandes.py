"""Pipeline quotidien : Open-Meteo et commandes PostgreSQL -> staging -> integration -> mart.

Chaque run traite la journée de son intervalle, jamais « aujourd'hui » : il est donc rejouable.
La logique est dans ingest/pipeline.py ; ici, seulement l'enchaînement et la planification.
"""
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Variable, dag, get_current_context, task
from airflow.timetables.interval import CronDataIntervalTimetable

DONNEES = Path("/opt/airflow/data")


def _alerter(contexte):
    """Appelée quand une tâche échoue pour de bon (toutes les tentatives épuisées)."""
    from ingest import alertes

    ti = contexte["ti"]
    alertes.ecrire_alerte(DONNEES / "alertes.log", ti.dag_id, ti.task_id, contexte["run_id"],
                          ti.try_number, contexte.get("exception"))


def _panne_simulee():
    if Variable.get("simulate_failure", default="false") == "true":
        raise RuntimeError("panne simulée (Variable simulate_failure=true)")


REPRISES = {
    "retries": 3,                                   # 4 essais : une coupure courte se répare seule
    "retry_delay": timedelta(seconds=30),
    "retry_exponential_backoff": True,              # 30 s, puis environ 1 min, puis 2 min
    "max_retry_delay": timedelta(minutes=10),
    "execution_timeout": timedelta(minutes=10),     # une tâche bloquée est tuée
    "on_failure_callback": _alerter,
}


def _run():
    """(début, fin, dossier de travail, run_id) du run en cours."""
    from ingest import pipeline

    contexte = get_current_context()
    debut, fin = pipeline.intervalle(contexte.get("logical_date"), contexte["dag_run"].run_after)
    return debut, fin, DONNEES / contexte["dag"].dag_id / f"{debut:%Y-%m-%d}", contexte["run_id"]


@dag(
    dag_id="pipeline_meteo_commandes",
    schedule=CronDataIntervalTimetable("0 0 * * *", timezone="UTC"),   # un intervalle = une journée
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,                      # deux runs écriraient dans les mêmes tables
    dagrun_timeout=timedelta(hours=1),
    default_args=REPRISES,
    tags=["tp4", "meteo", "commandes"],
)
def pipeline_meteo_commandes():
    @task.sensor(mode="reschedule", poke_interval=30, timeout=600)
    def attendre_oracle():
        from ingest import pipeline

        return pipeline.oracle_disponible()

    @task
    def extraire_meteo():
        from ingest import pipeline

        _panne_simulee()
        debut, _, dossier, _ = _run()
        lieux = Variable.get("meteo_commandes_config", deserialize_json=True)["lieux"]
        return pipeline.extraire_meteo(lieux, debut.date(), dossier)

    @task
    def extraire_commandes():
        from ingest import pipeline

        _panne_simulee()
        debut, fin, dossier, _ = _run()
        return pipeline.extraire_commandes(debut, fin, dossier)

    @task
    def valider(meteo, commandes):
        from ingest import pipeline

        return pipeline.valider({"meteo": meteo, "commandes": commandes}, _run()[2])

    @task
    def charger_staging(chemins):
        from ingest import pipeline

        return pipeline.charger(chemins, _run()[3])

    @task.branch
    def nouvelles_donnees(compteurs):
        return "integrer" if compteurs["a_publier"] else "rien_a_charger"

    @task
    def integrer():
        from ingest import pipeline

        return pipeline.integrer()

    @task
    def publier_mart(compteurs):
        from ingest import pipeline

        return pipeline.publier(compteurs["position"])

    @task
    def rien_a_charger():
        return "aucune ligne nouvelle"

    @task(trigger_rule="none_failed_min_one_success")
    def rapport(compteurs):
        debut, fin, _, run_id = _run()
        print(f"run {run_id}, intervalle {debut} -> {fin} : {compteurs}")
        return compteurs

    extraits = [extraire_meteo(), extraire_commandes()]
    attendre_oracle() >> extraits
    compteurs = charger_staging(valider(*extraits))
    choix = nouvelles_donnees(compteurs)
    integration, vide, fin = integrer(), rien_a_charger(), rapport(compteurs)
    choix >> [integration, vide]
    integration >> publier_mart(compteurs) >> fin
    vide >> fin


pipeline_meteo_commandes()
