# Runbook : « le DAG a échoué cette nuit »

## 1. Constater
- Interface http://localhost:8090, DAG `pipeline_meteo_commandes`, ou :
  `docker exec airflow airflow dags list-runs pipeline_meteo_commandes`
- Lire les alertes : `airflow/data/alertes.log` (date, tâche, run, essai, erreur).
- Ouvrir le journal de la première tâche rouge. Les `upstream_failed` en aval n'en sont que la conséquence.

## 2. Diagnostiquer

| Symptôme | Cause probable | Action |
|---|---|---|
| `attendre_oracle` expire | Oracle arrêté | `docker start oracle-free` |
| `extraire_commandes` : connexion refusée | PostgreSQL arrêté ou hors du réseau | `docker compose -f ..\docker\docker-compose.yml up -d` |
| `extraire_meteo` : erreur réseau ou HTTP 5xx | coupure ou API indisponible | attendre, vérifier la connexion |
| `ORA-01017` | mot de passe | vérifier `.env`, puis recréer le conteneur |
| tout est `skipped`, run `failed`, pas d'alerte | `dagrun_timeout` (1 h) dépassé | chercher la tâche qui a traîné |
| `simulate_failure` | variable d'essai restée à `true` | `docker exec airflow airflow variables set simulate_failure false` |

## 3. Reprendre
Après correction, rejouer le jour concerné (les écritures sont idempotentes) :

`docker exec airflow airflow tasks clear pipeline_meteo_commandes -s AAAA-MM-JJ -e AAAA-MM-JJT23:59:59 -y`

Plusieurs jours : `airflow backfill create ... --reprocess-behavior failed --max-active-runs 1`.

## 4. Vérifier
Run `success`, puis compter les lignes du jour dans `mart`. Limite : la météo n'est disponible que sur environ 90 jours, et PostgreSQL ne garde que la dernière version d'une commande.
