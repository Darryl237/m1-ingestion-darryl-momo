# Décisions

| N° | Date | Décision | Raison | Conséquence |
|---|---|---|---|---|
| D-01 | 2026-11-27 | Oracle publié sur `127.0.0.1` seulement | mot de passe faible, réseau de l'école partagé | écart avec la fiche, sans effet sur `localhost` |
| D-02 | 2026-11-27 | Airflow 3.4.0 en un conteneur `standalone` | environ 7,6 Go pour Docker, partagés avec Oracle | pas représentatif d'une production |
| D-03 | 2026-11-27 | Interface Airflow sur le port 8090 | 8080 déjà utilisé | |
| D-04 | 2026-11-27 | Réseau Docker `ingest-net` | Airflow joint Oracle par son nom | réseau à créer avant `up` |
| D-05 | 2026-11-27 | Deux dépôts : `meteo-ingestion` et `meteo-sql` | consigne du cours : ne pas mélanger | lien entre les deux à confirmer |

## En attente
- Lien entre les deux dépôts : sous-module Git ou liens dans les README.
- Noms définitifs et visibilité (privé ou public) des dépôts.
- Mots de passe d'exercice présents dans les scripts de la fiche : à externaliser ou à accepter explicitement avant publication.
