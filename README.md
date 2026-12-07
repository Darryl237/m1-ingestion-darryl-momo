# m1-ingestion-darryl-momo

Ingestion de données météo (API Open-Meteo) vers Oracle, avec orchestration Airflow.
Projet d'apprentissage du module « Collecte et ingestion de données ».

Les scripts SQL sont dans le dépôt séparé [m1-db-darryl-momo](https://github.com/Darryl237/m1-db-darryl-momo).

**Version de base attendue : nécessite les migrations jusqu'à `005`.** Ce dépôt ne crée aucune table : si elle manque, le script échoue.

## État

| Élément | État |
|---|---|
| Oracle Database Free (Docker) | en service |
| Airflow 3.4.0 (Docker) | en service, DAG `ingest_meteo` et `purge_staging` |
| Schémas Oracle | créés et vérifiés (`m1-db-darryl-momo`) |
| Table `staging.meteo_raw` | créée et vérifiée (`m1-db-darryl-momo`) |
| Collecte `ingest/meteo.py` | testée et exécutée en base |
| DAG d'ingestion | fait : horaire, activé, testé |
| Purge de `staging` | faite : 30 jours, DAG quotidien, testé |
| Couche `integration` | faite : `meteo_observation`, chargée après chaque ingestion |
| Couche `mart` | faite : `meteo_quotidienne`, recalculée après chaque ingestion |
| Contrôles de qualité | faits : 7 contrôles, 4e tâche du DAG, testés avec anomalies injectées |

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

Le conteneur lit `ORACLE_USER` et `ORACLE_PASSWORD` dans le `.env` de la racine (étape 5 : le créer **avant** de lancer Airflow). Le DAG `ingest_meteo` est créé **en pause** ; pour le tester une fois sans l'activer :

```powershell
docker exec airflow airflow dags test ingest_meteo
```

Pour le planifier (une exécution par heure), l'activer dans l'interface (interrupteur du DAG).

### 5. Configuration du script

Copier le modèle puis renseigner le mot de passe dans `.env` (ignoré par Git) :

```powershell
Copy-Item .env.example .env
```

## Utilisation

Lancer l'ingestion (une exécution = un appel d'API) :

```powershell
.\.venv\Scripts\python.exe -m ingest.meteo
```

Résultat attendu : `1 ligne insérée` la première fois ; `0 ligne insérée` si la réponse de l'API n'a pas changé depuis.

Recharger `integration` à la main (rejouable sans risque ; nécessite `INTEGRATION_USER` et `INTEGRATION_PASSWORD` dans le `.env`) :

```powershell
.\.venv\Scripts\python.exe -m ingest.integration
```

Recalculer le `mart` à la main (nécessite `MART_USER` et `MART_PASSWORD` dans le `.env`) :

```powershell
.\.venv\Scripts\python.exe -m ingest.mart
```

Contrôler la qualité des trois couches (lecture seule ; code de sortie 1 si un contrôle bloquant échoue) :

```powershell
.\.venv\Scripts\python.exe -m ingest.quality
```

Purger `staging` à la main (lignes de plus de 30 jours, ou du nombre de jours donné) :

```powershell
.\.venv\Scripts\python.exe -m ingest.purge
.\.venv\Scripts\python.exe -m ingest.purge 7
```

Lancer les tests :

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Documentation
- [Feuille de route](docs/feuille-de-route.md)
- [Architecture](docs/architecture.md)
- [Exploitation et dépannage](docs/exploitation.md)
- [Décisions](docs/decisions.md)
- [Méthode de travail Git](docs/workflow-git.md)
