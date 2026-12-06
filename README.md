# meteo-ingestion

Ingestion de données météo (API Open-Meteo) vers Oracle, avec orchestration Airflow.
Projet d'apprentissage du module « Collecte et ingestion de données ».

Les scripts SQL sont dans le dépôt séparé `meteo-sql`.

## État

| Élément | État |
|---|---|
| Oracle Database Free (Docker) | en service |
| Airflow 3.4.0 (Docker) | en service, aucun DAG |
| Schémas Oracle | créés et vérifiés (`meteo-sql`) |
| Table `staging.meteo_raw` | créée et vérifiée (`meteo-sql`) |
| Script `ingest_meteo.py` | à faire |
| DAG d'ingestion | à faire |

## Prérequis
Windows 11, Docker Desktop (au moins 6 Go de mémoire conseillés), Python 3.11, Git, SQL Developer.

## Installation

Toutes les commandes se lancent depuis la racine de ce dépôt.

### 1. Environnement Python

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Oracle

Remplacer les valeurs entre chevrons par des mots de passe locaux. Ne jamais les versionner.

```powershell
docker run -d --name oracle-free -p 127.0.0.1:1521:1521 -e ORACLE_PASSWORD=<mot_de_passe_admin> -e APP_USER=app -e APP_USER_PASSWORD=<mot_de_passe_app> gvenzl/oracle-free:slim
```

Attendre `DATABASE IS READY TO USE!` dans `docker logs -f oracle-free`.

### 3. Réseau partagé

```powershell
docker network create ingest-net
```

```powershell
docker network connect ingest-net oracle-free
```

### 4. Airflow

```powershell
docker compose -f airflow\docker-compose.yml up -d --build
```

Interface : http://localhost:8090

## Documentation
- [Feuille de route](docs/feuille-de-route.md)
- [Architecture](docs/architecture.md)
- [Exploitation et dépannage](docs/exploitation.md)
- [Décisions](docs/decisions.md)
- [Méthode de travail Git](docs/workflow-git.md)
