# Architecture

## Flux cible (ELT)

```text
API Open-Meteo --> ingest/meteo.py --> Oracle : staging --> integration --> mart
                         ^
                         |
                  Airflow (planification)
```

La chaîne est en place de l'API au mart : le DAG `ingest_meteo` enchaîne les trois chargements puis les contrôles de qualité, chaque heure.

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `ingest/` | `meteo.py` (collecte), `integration.py`, `mart.py`, `quality.py` (contrôles), `purge.py` |
| `tests/` | tests unitaires, un fichier par module |
| `airflow/` | image, compose et DAG |
| `docs/` | documentation |

## Composants

| Composant | Image ou version | Accès depuis le PC |
|---|---|---|
| Oracle Database Free | `gvenzl/oracle-free:slim` | `localhost:1521`, service `FREEPDB1` |
| Airflow | `apache/airflow:3.4.0` + `oracledb`, `python-dotenv`, `truststore` | http://localhost:8090 |

## Adresse de la base

| Depuis | Adresse |
|---|---|
| Le PC (Python, SQL Developer) | `localhost:1521/FREEPDB1` |
| Un conteneur du réseau `ingest-net` | `oracle-free:1521/FREEPDB1` |

Le conteneur Airflow reçoit cette seconde adresse dans la variable `ORACLE_DSN`.

## Schémas

| Schéma | Contenu |
|---|---|
| `staging` | réponses de l'API, sans transformation |
| `integration` | données nettoyées, typées, dédupliquées |
| `mart` | tables métier pour les tableaux de bord |

## Limites connues
- Airflow tourne en mode `standalone` (un seul conteneur) : adapté à l'apprentissage, pas à la production.
- Les données d'Oracle sont liées au conteneur et à son volume anonyme : ne pas supprimer `oracle-free`.
