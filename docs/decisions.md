# Décisions

| N° | Date | Décision | Raison | Conséquence |
|---|---|---|---|---|
| D-01 | 2026-11-27 | Oracle publié sur `127.0.0.1` seulement | mot de passe faible, réseau de l'école partagé | écart avec la fiche, sans effet sur `localhost` |
| D-02 | 2026-11-27 | Airflow 3.4.0 en un conteneur `standalone` | environ 7,6 Go pour Docker, partagés avec Oracle | pas représentatif d'une production |
| D-03 | 2026-11-27 | Interface Airflow sur le port 8090 | 8080 déjà utilisé | |
| D-04 | 2026-11-27 | Réseau Docker `ingest-net` | Airflow joint Oracle par son nom | réseau à créer avant `up` |
| D-05 | 2026-11-27 | Deux dépôts : `meteo-ingestion` et `meteo-sql` | consigne du cours : ne pas mélanger | lien entre les deux à confirmer |
| D-06 | 2026-12-06 | Les deux dépôts sont publics | choix du propriétaire | tout est lisible : aucun secret réel, mots de passe d'exercice seulement, e-mail à masquer, licence à choisir |

## En attente
- Lien entre les deux dépôts : sous-module Git ou liens dans les README.
- Licence des dépôts (aucune pour l'instant : tous droits réservés par défaut).
- Adresse e-mail : passer à l'adresse `noreply` de GitHub pour les prochains commits.
- Protection de `main` (pull request obligatoire, push forcés interdits), possible sur un dépôt public.
- Mots de passe d'exercice (`staging`, `integration`, `mart`) publiés dans `meteo-sql` : sans usage hors de la base locale, à externaliser plus tard.
