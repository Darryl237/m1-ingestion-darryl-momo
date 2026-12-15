# Décisions

| N° | Date | Décision | Raison | Conséquence |
|---|---|---|---|---|
| D-01 | 2026-11-27 | Oracle publié sur `127.0.0.1` seulement | mot de passe faible, réseau de l'école partagé | écart avec la fiche, sans effet sur `localhost` |
| D-02 | 2026-11-27 | Airflow 3.4.0 en un conteneur `standalone` | environ 7,6 Go pour Docker, partagés avec Oracle | pas représentatif d'une production |
| D-03 | 2026-11-27 | Interface Airflow sur le port 8090 | 8080 déjà utilisé | |
| D-04 | 2026-11-27 | Réseau Docker `ingest-net` | Airflow joint Oracle par son nom | réseau à créer avant `up` |
| D-05 | 2026-11-27 | Deux dépôts : `meteo-ingestion` et `meteo-sql` | consigne du cours : ne pas mélanger | lien entre les deux à confirmer |
| D-06 | 2026-12-06 | Les deux dépôts sont publics | choix du propriétaire | tout est lisible : aucun secret réel, mots de passe d'exercice seulement, e-mail à masquer, licence à choisir |
| D-07 | 2026-12-06 | L'empreinte anti-doublon exclut `generationtime_ms` | ce champ change à chaque appel (vérifié) : l'empreinte de la fiche ne détectait aucun doublon | le payload reste stocké en entier, seule l'empreinte l'ignore ; testé par des tests unitaires |
| D-08 | 2026-12-06 | Configuration de la connexion par variables d'environnement et `.env` | pas de mot de passe dans le code | ajout de `python-dotenv` (lecture du `.env`) |
| D-09 | 2026-12-06 | Ajout de `truststore` | `requests` échoue sous Avast (inspection HTTPS) ; `truststore` utilise les certificats de Windows sans désactiver la vérification | à installer aussi dans l'image Airflow |
| D-10 | 2026-12-06 | Le DAG `ingest_meteo` appelle `fetch` et `store` du script, au lieu de dupliquer la logique | une seule version du code, testée une fois | le script est monté dans le conteneur ; en échec le DAG lève l'exception et Airflow rejoue (2 reprises) |
| D-11 | 2026-12-06 | DAG horaire, sans rattrapage, créé en pause | l'API ne donne que la météo du moment ; éviter de remplir `staging` avant la purge | à activer à la main quand la rétention est définie |
| D-12 | 2026-12-06 | Identifiants Oracle transmis au conteneur par `env_file` (`.env` ignoré par Git) | simple pour un environnement local d'apprentissage | en production : connexions Airflow ou gestionnaire de secrets |
| D-13 | 2026-12-07 | Rétention de `staging` : 30 jours, mesurée sur `ingested_at` | la donnée brute sert à rejouer la couche suivante ; 30 jours couvrent largement un incident ; volume Open-Meteo très faible | à raccourcir pour Vélib' ; paramétrable par `RETENTION_DAYS` |
| D-14 | 2026-12-07 | Purge par DAG quotidien `purge_staging`, requête dans `purge_staging.py` (dépôt ingestion) | une purge qui tourne seule ne s'oublie pas ; une seule version de la requête | la requête n'est pas dans `meteo-sql` (c'est une opération, pas un schéma) |
| D-15 | 2026-12-07 | `integration` lit `staging` en lecture seule (`GRANT SELECT` sur une seule table) | moindre privilège : la couche suivante ne peut pas modifier la brute | un droit par table, à ajouter pour chaque nouvelle source |
| D-16 | 2026-12-07 | Chargement par `MERGE` depuis `JSON_TABLE`, clé unique (source, lieu, instant) | rejouable sans doublon ; une réponse plus récente corrige la valeur | requête dans `load_integration.py` (opération répétée), table dans `meteo-sql` |
| D-17 | 2026-12-07 | Heure de mesure stockée en UTC (`TIMESTAMP`), coordonnées arrondies à 5 décimales, valeurs à 2 | l'API répond en GMT ; l'arrondi doit être le même dans la requête et la table, sinon le `ON` rate la ligne (bug trouvé au test) | pas de clé étrangère vers `staging`, qui est purgée |
| D-18 | 2026-12-07 | Mart en table (`meteo_quotidienne`, un jour par lieu), recalculée par `MERGE` | les tableaux de bord lisent un résultat prêt ; l'étape reste visible dans Airflow | une vue suffirait à ce volume ; une vue matérialisée serait l'autre option |
| D-19 | 2026-12-07 | `nb_observations` conservé dans le mart ; jour découpé en UTC | une moyenne sur 3 mesures n'a pas la valeur d'une moyenne sur 24 | le tableau de bord doit afficher la complétude ; jour de Paris à traiter si besoin |
| D-20 | 2026-12-07 | Structure alignée sur le modèle de l'enseignant : paquet `ingest/`, scripts SQL dans `migrations/`, dépôts `m1-ingestion-darryl-momo` et `m1-db-darryl-momo` | consigne du module | lancement par `python -m ingest.<module>` ; les lignes plus anciennes de ce tableau gardent les anciens noms de fichiers ; numéros de migration conservés (Vélib' sera la 006) |
| D-21 | 2026-12-07 | Contrôles de qualité en requêtes SQL (`ingest/quality.py`), sans outil dédié | quelques règles sur une seule source ; aucune dépendance ni droit en plus | Great Expectations ou dbt tests à envisager si les sources et les règles se multiplient |
| D-22 | 2026-12-07 | Deux niveaux : bloquant (la tâche échoue) et alerte ; contrôles de valeurs limités aux 24 dernières heures | un trou de collecte ne se répare pas ; une ancienne anomalie ne doit pas bloquer chaque exécution | contrôle après chargement : les données fautives restent visibles jusqu'à correction |
| D-23 | 2026-12-15 | Connecteur GitHub découpé en `http.py`, `store.py`, `db.py` et un assembleur ; `store()` reçoit la connexion | une responsabilité par fichier (consigne du TP 2) ; permet de tester sans réseau ni base avec un faux curseur | `meteo.py` n'est pas touché (DAGs et tests) ; `db_settings()` existe dans `meteo.py` et `db.py`, à fusionner plus tard |
| D-24 | 2026-12-15 | Checkpoint = URL de la prochaine page, une ligne par dépôt (`github-issues:repos/<propriétaire>/<dépôt>/issues`), remis à la première page en fin de run | GitHub renvoie ses pages suivantes sous `/repositories/<id>/` : on ne peut pas comparer à l'URL de départ (bug trouvé à la démonstration) | un `GITHUB_API_URL` différent a son propre checkpoint |
| D-25 | 2026-12-15 | Une page = un commit, puis le checkpoint | un crash entre les deux rejoue une page (doublons rejetés), jamais ne la perd | change le TP 1 (un seul commit par run) : le commit unique reste vrai à l'intérieur d'une page |
| D-26 | 2026-12-15 | Retry : réseau, 429, 5xx seulement ; 5 tentatives, délai 1 s doublé, jitter, plafond 60 s ; `Retry-After` respecté, au-delà de 60 s on abandonne | un 401 ou 404 ne guérit pas en réessayant ; l'abandon laisse le checkpoint pour reprendre plus tard | 403 (quota GitHub épuisé) n'est pas réessayé : message de l'API explicite |
| D-27 | 2026-12-15 | Migration des checkpoints numérotée `007` ; scripts 002 à 004 de l'enseignant non repris tels quels | 002 à 005 sont déjà pris par la chaîne météo ; `github_issues_raw` existe déjà (`006`) ; `commandes_raw` viendra avec la partie 2 | colonnes de `checkpoints` identiques à celles de la fiche (`connector`, `cursor_value`, `updated_at`) |
| D-28 | 2026-12-15 | Démonstration sur `pallets-eco/blinker` (190 objets, 4 pages) avec `state=all` | `apache/airflow` a des milliers de pages ; 60 appels par heure sans token | `GITHUB_API_URL` suffit pour changer de dépôt |
| D-29 | 2026-12-15 | Ajout de `pytest` et `responses` (versions figées) | exigés par le TP 2 : tests sans réseau ; `responses` simule l'API | installés dans le `.venv` du dépôt, jamais sur le Python global |

## En attente
- Lien entre les deux dépôts : sous-module Git ou liens dans les README.
- Licence des dépôts (aucune pour l'instant : tous droits réservés par défaut).
- Adresse e-mail : l'adresse `noreply` de GitHub est configurée localement ; reste à activer « Keep my email addresses private » dans les réglages du compte.
- Rétention de `staging` à revoir avant Vélib'.
- Mots de passe d'exercice (`staging`, `integration`, `mart`) publiés dans `meteo-sql` : sans usage hors de la base locale, à externaliser plus tard.
