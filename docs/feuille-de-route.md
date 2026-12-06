# Feuille de route

On termine un niveau avant de passer au suivant. Les fiches de cours priment sur ce découpage.

## Niveau 1 : Open-Meteo, de la source au mart

| Étape | Contenu | État |
|---|---|---|
| Socle | Oracle, schémas, table `staging.meteo_raw` | fait |
| Versionnement | deux dépôts GitHub, branches, pull requests | `meteo-sql` fait ; `meteo-ingestion` en cours |
| Ingestion | `ingest_meteo.py`, configuration hors du code, doublons | fait : script testé (6 tests) et exécuté en base (1 ligne insérée, puis 0 au second appel) |
| Orchestration | DAG Airflow, reprises, journaux | fait : `ingest_meteo` (horaire, 2 reprises), testé ; activation en attente de la politique de purge |
| Rétention | politique de purge de `staging` | fait : 30 jours, DAG `purge_staging` quotidien, testé |
| Intégration | typage et déduplication vers `integration` | fait : `meteo_observation`, chargement `MERGE` en 2e tâche du DAG horaire, testé |
| Mart | tables métier pour les tableaux de bord | fait : `meteo_quotidienne`, 3e tâche du DAG, testé |
| Qualité | contrôles et tests | à faire |

## Niveaux suivants

| Niveau | Source | Nouveauté |
|---|---|---|
| 2 | Vélib' | micro-batch, volume, purge indispensable |
| 3 | GTFS-RT (SNCF) | format binaire Protobuf |
| 4 | Wikimedia EventStreams | streaming |

## Rappel : purge et stockage
Oracle Free limite le volume de données stockées. Pour Open-Meteo la purge est en place (30 jours, taille du schéma journalisée à chaque purge). **À refaire avant la collecte Vélib'** : le volume sera bien plus grand, donc durée de conservation plus courte et purge plus fréquente à rediscuter.
