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

Lancer les tests (sans réseau ni base, moins de 5 secondes) :

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## TP 1 : staging et ingestion (issues GitHub)

Auteur : Darryl Momo. Nécessite la migration `006` du dépôt SQL. Cette section décrit l'état du TP 1 (une seule page) ; depuis le TP 2 le connecteur est découpé en modules et pagine jusqu'au bout (voir plus bas).

### API choisie

- URL : `https://api.github.com/repos/apache/airflow/issues?per_page=50` (50 objets par page, sans clé : 60 appels par heure et par adresse).
- La liste est à la racine du JSON (un tableau, pas de clé `data`).
- Le champ qui identifie un objet est `id`, unique dans tout GitHub. `number` n'est unique que dans un dépôt.
- La page suivante est indiquée par l'en-tête HTTP `Link` (`rel="next"`), pas dans le JSON. Cette page seule est récupérée ici.
- L'endpoint mélange issues et pull requests : tout est stocké tel quel, le tri se fera plus tard.

### Commandes

Appliquer le squelette (dépôt `m1-db-darryl-momo`, connexion `oracle-free-staging`, fichier `migrations/006_staging_github_issues_raw.sql`, exécuté avec F5), puis lancer le script depuis la racine de ce dépôt :

```powershell
.\.venv\Scripts\python.exe -m ingest.github_issues
```

### Frontières du schéma

| Connexion | Requête | Résultat obtenu |
|---|---|---|
| `oracle-free-staging` | `SELECT count(*) FROM github_issues_raw;` | `0` |
| `oracle-free-admin` | `SELECT count(*) FROM staging.github_issues_raw;` | `0` |
| `oracle-free-integration` | `SELECT count(*) FROM staging.github_issues_raw;` | `ORA-00942: table or view "STAGING"."GITHUB_ISSUES_RAW" does not exist` |

La table existe, mais `integration` n'a reçu aucun droit dessus : Oracle répond comme si elle n'existait pas.

### Trois lancements

```text
run 20261215T091840-dc8b220e : 50 insérées, 0 doublons
run 20261215T092255-6586eb0e : 2 insérées, 48 doublons
run 20261215T092302-d1a6ca86 : 0 insérées, 50 doublons
```

Le deuxième lancement insère 2 lignes car l'API a changé entre-temps : la page contient les 50 objets les plus récents d'un dépôt très actif, donc un nouvel objet entre dans la page, ou un objet existant change de contenu (commentaire, label, `updated_at`) et obtient un nouveau hash. Le staging accumule ces changements, c'est voulu. Le troisième lancement, 5 secondes plus tard, ne trouve plus rien de nouveau.

```sql
SELECT run_id, count(*) AS lignes, min(ingested_at) AS debut
FROM github_issues_raw
GROUP BY run_id
ORDER BY debut;
```

| RUN_ID | LIGNES | DEBUT |
|---|---|---|
| 20261215T091840-dc8b220e | 50 | 15-DEC-26 09.18.44 GMT |
| 20261215T092255-6586eb0e | 2 | 15-DEC-26 09.22.59 GMT |

Le troisième run n'apparaît pas : il n'a rien inséré, donc aucune ligne ne porte son `run_id`. Total : 52 lignes.

### Casser quelque chose (3.2)

Le réseau a été coupé, puis le script relancé.

- **Le script a-t-il planté ?** Oui, proprement. `requests` lève une `ConnectionError` (`Failed to resolve 'api.github.com'`, panne DNS) dans `fetch()`. `main()` l'attrape, écrit `ERROR Échec de l'ingestion (run 20261215T092829-d8170104)` avec la trace, et sort avec le code 1. Aucun message de succès n'est affiché.
- **Qu'y a-t-il en base pour ce `run_id` ?** Rien : `SELECT count(*) FROM github_issues_raw WHERE run_id = '20261215T092829-d8170104'` renvoie `0`. L'erreur survient dans `fetch()`, avant que `store()` n'ouvre la connexion à la base. Il n'y a donc ni ligne à moitié écrite ni faux doublon.
- **Que ferais-je demain matin en voyant l'erreur ?** Je lirais d'abord la dernière ligne de la trace pour trouver la cause : réseau (`ConnectionError`), quota GitHub (403 ou 429), ou base (`oracledb.Error`). Je vérifierais ensuite cette cause (connexion internet, nombre d'appels restants, conteneur Oracle démarré avec `docker ps`), puis je relancerais le script. Enfin je contrôlerais le nombre de lignes avec la requête `GROUP BY run_id` : comme la panne n'a rien écrit et que les doublons sont rejetés par la contrainte, la relance est sans risque.
- **Après la remise du réseau :** `run 20261215T093449-4f294b11 : 0 insérées, 50 doublons`. Le nombre de lignes reste cohérent (52).

## TP 2, partie 1 : connecteur robuste (issues GitHub)

Nécessite les migrations `006` et `007` du dépôt SQL (`007_staging_checkpoints.sql`, connexion `oracle-free-staging`, F5).

### Organisation du code

| Fichier | Rôle |
|---|---|
| `ingest/http.py` | appels HTTP : `get_with_retry` (timeout, 5 tentatives, backoff, `Retry-After`) |
| `ingest/store.py` | insertion en staging : un objet par ligne, doublons comptés, commit par page |
| `ingest/db.py` | connexion Oracle et checkpoints (`get_checkpoint`, `set_checkpoint`) |
| `ingest/github_issues.py` | assemble les trois : pagination, commit puis checkpoint, reprise |

Configuration dans `.env` (voir `.env.example`) : `GITHUB_API_URL` (URL de départ) et, facultatif, `GITHUB_TOKEN` (60 puis 5 000 appels par heure ; jamais dans Git).

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m ingest.github_issues
.\.venv\Scripts\python.exe -m pytest -q
```

### Source utilisée

`pallets-eco/blinker` : 190 issues et pull requests, soit 4 pages de 50. `apache/airflow` (le dépôt du TP 1) a des milliers de pages : trop pour une démonstration complète avec 60 appels par heure. GitHub répond ici avec une pagination par curseur : seul `rel="next"` existe, pas de `rel="last"`. Les pages suivantes sont sous `/repositories/<id>/issues?...&after=<curseur>`, pas sous l'URL de départ.

### Pagination (1.2)

On suit `resp.links["next"]` jusqu'à ce que l'API n'en indique plus. Chaque page est insérée, commitée, puis checkpointée avant de demander la suivante. À chaque page : URL, nombre d'objets, insérées/doublons et quota restant (`X-RateLimit-Remaining`). Le jeton `after=…` est raccourci ci-dessous pour la lisibilité.

```text
page 1 : …/repos/pallets-eco/blinker/issues?per_page=50&state=all | 50 objets | 50 insérées, 0 doublons | quota restant : 43
page 2 : …/repositories/11147893/issues?per_page=50&state=all&after=…&page=2 | 50 objets | 50 insérées, 0 doublons | quota restant : 42
page 3 : …&after=…&page=3 | 50 objets | 50 insérées, 0 doublons | quota restant : 41
page 4 : …&after=…&page=4 | 40 objets | 40 insérées, 0 doublons | quota restant : 40
run 20261215T111218-6b6073af : 4 pages, 190 insérées, 0 doublons
```

Le run s'arrête parce que la page 4 n'a pas de `rel="next"`, pas à cause d'un compteur. Relancé juste après, il refait les 4 pages et sort `0 insérées, 190 doublons` : le checkpoint était revenu au début.

### Retry (1.3)

`get_with_retry` : timeout 10 s, 5 tentatives au maximum, délai qui double (1, 2, 4, 8 s) avec jitter (entre la moitié et la totalité du délai), plafonné à 60 s.

| Cas | Comportement |
|---|---|
| erreur réseau, timeout | réessayé |
| 429 | réessayé ; `Retry-After` respecté, et si l'API demande plus de 60 s on s'arrête (le checkpoint permet de relancer plus tard) |
| 5xx | réessayé |
| 401, 403, 404 et autres 4xx | jamais réessayé : exception avec le message de l'API (`Bad credentials`…) |
| erreur de certificat | jamais réessayé, la vérification n'est pas contournée |

### Reprise après panne (1.4)

Panne simulée : un script jetable fait échouer `requests.get` (`ConnectionError`) après 2 pages ; le connecteur lui-même est le vrai, avec ses vraies attentes. Base vide pour ce dépôt au départ.

```text
page 1 : … | 50 objets | 50 insérées, 0 doublons
page 2 : … | 50 objets | 50 insérées, 0 doublons
WARNING erreur réseau (ConnectionError) sur …&page=3 : tentative 1/5, nouvel essai dans 0.8 s
WARNING … tentative 2/5, nouvel essai dans 0.8 s
WARNING … tentative 3/5, nouvel essai dans 1.6 s
WARNING … tentative 4/5, nouvel essai dans 2.6 s
ERROR Échec de l'ingestion (run 20261215T111406-3cbafe64)
ingest.http.HttpError: Abandon après 5 tentatives sur …&page=3 : erreur réseau (ConnectionError)
code de sortie : 1
```

Contenu de `checkpoints` après la panne, et lignes en base :

```text
CONNECTOR                                        CURSOR_VALUE
github-issues:repos/pallets-eco/blinker/issues   https://api.github.com/repositories/11147893/issues?per_page=50&state=all&after=…&page=3
100 lignes en base (pages 1 et 2)
```

Réseau rétabli, relance :

```text
INFO Reprise au checkpoint : …&page=3
page 1 : …&page=3 | 50 objets | 50 insérées, 0 doublons
page 2 : …&page=4 | 40 objets | 40 insérées, 0 doublons
run 20261215T111432-30b03c0e : 2 pages, 90 insérées, 0 doublons
```

Checkpoint remis au début : `…/repos/pallets-eco/blinker/issues?per_page=50&state=all`. Total : 190 lignes et 190 `external_id` distincts, comme le run sans panne (4 pages, 190 insérées) : pas de doublon, pas de trou. La numérotation « page 1, 2 » du run de reprise compte les pages de ce run ; il a repris aux pages 3 et 4 du dépôt.

**Pourquoi un checkpoint par dépôt.** La première version vérifiait que le checkpoint commençait par l'URL de départ. Or les pages suivantes sont sous `/repositories/<id>/…` : la reprise était refusée et repartait de la page 1 (le total restait juste grâce à la contrainte d'unicité, mais rien n'était repris). La clé `github-issues:repos/<propriétaire>/<dépôt>/issues` donne un checkpoint par dépôt et rend cette vérification inutile.

**Pourquoi « commit puis checkpoint ».** Si le processus meurt entre les deux, la page est rejouée et ses doublons sont rejetés par la contrainte : aucune perte. Dans l'ordre inverse, la page serait marquée faite sans être en base.

### Tests (1.5)

`python -m pytest -q` : 38 tests (19 anciens + 19 nouveaux), moins d'une seconde, sans réseau ni base (`responses` pour l'API, faux curseur dans `tests/fakes.py`, `time.sleep` remplacé).

| Cas | Test |
|---|---|
| pagination sur deux pages | `test_pagination_sur_deux_pages_arret_dicte_par_l_api` |
| 429 puis succès, `Retry-After` respecté | `test_429_puis_succes_respecte_retry_after` |
| 401 jamais réessayé | `test_401_jamais_reessaye_et_message_de_l_api` |
| abandon après le maximum de tentatives | `test_abandon_apres_le_maximum_de_tentatives` |
| comptage des doublons dans `store` | `test_comptage_des_doublons_au_second_appel` |
| commit avant checkpoint, reprise | `test_commit_avant_checkpoint_a_chaque_page`, `test_reprise_depuis_le_checkpoint_sans_refaire_la_page_1` |

Contrôle de la qualité des tests : en introduisant volontairement deux bugs (retry de tout, y compris un 401 ; checkpoint écrit avant le commit), les tests correspondants échouent.

## Arbres de Paris : source sale pour le TP 3

Nécessite les migrations `007` (checkpoints) et `008` (`008_staging_arbres_raw.sql`, connexion `oracle-free-staging`, F5) du dépôt SQL.

### Pourquoi cette source

L'API GitHub est propre : elle ne permet pas d'illustrer la vérification de qualité. Le jeu `les-arbres` de la Ville de Paris (220 276 arbres, API Opendatasoft publique, sans clé) contient de vrais défauts : hauteur ou circonférence à 0 à la place de « inconnu », hauteurs de plus de 100 m, espèce ou stade vides, libellés collés (`Jeune (arbre)Adulte`), `arrondissement` mélangeant arrondissements, départements et bois.

### Pagination par clé

L'API refuse `offset + limit > 10 000` (erreur `InvalidRESTParameterError`). Le connecteur trie donc par `idbase` et demande `where idbase > <curseur>` : le checkpoint (`paris-arbres`) contient le dernier `idbase` traité. Les identifiants ont des trous (arbres supprimés) ; un calcul « dernier + 1 » s'arrêterait au premier trou, pas `>`. La pagination s'arrête sur une page vide, et le checkpoint repart alors à 0.

| Fichier | Rôle |
|---|---|
| `ingest/arbres.py` | assemble `http`, `store`, `db` : page par clé, commit puis checkpoint, reprise |
| `ingest/store.py` | rendu réutilisable : paramètres `table` et `id_field` (nom de table validé contre l'injection SQL) |

Configuration dans `.env` (voir `.env.example`) : `PARIS_ARBRES_URL` et `ARBRES_MAX_PAGES` (pages par exécution, 200 = 20 000 arbres).

```powershell
.\.venv\Scripts\python.exe -m ingest.arbres
```

### Vérifié sur la vraie base

- Run de 3 pages : 300 insérées, checkpoint = 100383 = dernier `idbase`.
- Second run : `Reprise au checkpoint : idbase > 100383`, 300 insérées, 0 doublons, 600 lignes pour 600 arbres.
- Chargement avant les règles de qualité : 20 600 lignes pour 20 600 arbres distincts (purgées puis rechargées au TP 3, voir ci-dessous).

| Défaut (échantillon de 20 600) | Lignes | Part | Jeu complet |
|---|---|---|---|
| hauteur à 0 | 949 | 4,6 % | 9,1 % |
| circonférence à 0 | 291 | 1,4 % | 7,7 % |
| espèce vide | 436 | 2,1 % | 2,2 % |
| stade vide | 4 048 | 19,6 % | 16,5 % |

L'échantillon est formé des 20 600 plus petits `idbase`, pas d'un tirage au hasard : ses proportions ne se généralisent pas à tout Paris.

Tests : `python -m pytest -q`, 49 tests sans réseau ni base (8 pour `arbres.py`, 3 pour `store`).

## TP 3 : du staging au mart

Source : les arbres de Paris (section précédente). Une branche par tâche : `feature/verifier`, `feature/ranger`, `feature/repondre`.

### Tâche 1 : vérifier

Chaque arbre passe devant quatre règles (`ingest/verifier.py`) **avant** d'entrer en staging. Conforme : `arbres_raw`. Refusé : `arbres_rejets`, entier, avec toutes ses raisons (migrations `008` et `009`). On ne jette rien.

| Règle | Type | Refus observés |
|---|---|---|
| `espece` non vide | champ obligatoire | 432 |
| `hauteurenm` entre 1 et 40 | type et borne (la source écrit 0 pour « inconnu ») | 927 |
| `circonferenceencm` entre 1 et 1 000 | type et borne | 273 |
| `remarquable` dans OUI, NON | liste de valeurs permises | 1 383 |

Sur 20 000 arbres : **17 893 conformes, 2 107 refusés** (10,5 %), dont 760 avec plusieurs défauts. Contrôle indépendant en SQL : 0 défaut dans `arbres_raw`. `stadedeveloppement` n'est pas une règle : vide pour environ un arbre sur cinq, il aurait écarté trop de données pour un champ sans effet sur la question posée.

```powershell
.\.venv\Scripts\python.exe -m ingest.arbres        # charge et trie ARBRES_MAX_PAGES pages
.\.venv\Scripts\python.exe -m ingest.demo_rejets   # 6 faux arbres, tous refusés (source « fausses-donnees »)
```

### Tâche 2 : ranger

**Clé métier : l'arbre**, identifié par `idbase`. Il n'existe qu'une fois dans `integration.arbre` (contrainte `UNIQUE`). `idemplacement` a été écarté : il désigne l'emplacement, où plusieurs arbres peuvent se succéder.

`integration.arbre` (migration `011`) a des colonnes typées, des `NOT NULL` et des `CHECK` qui répètent les règles de la tâche 1. `integration` lit `staging.arbres_raw` (migration `010`), pas les rejets.

`ingest/arbres_integration.py` : `JSON_TABLE` type les champs, `ROW_NUMBER` garde la dernière version de chaque `idbase`, `MERGE` n'écrit que ce qui a changé. Nettoyage : apostrophes doublées de la variété simplifiées ; stade `Jeune (arbre)` en `Jeune` et `Jeune (arbre)Adulte` en `Jeune adulte` (interprétation du libellé accolé).

```powershell
.\.venv\Scripts\python.exe -m ingest.arbres_integration
```

Vérifié : premier passage 17 893 lignes créées, second passage 0. Un arbre d'essai en deux versions (hauteur 5 puis 9) a donné une seule ligne, avec 9 ; il a ensuite été retiré.

### Tâche 3 : répondre

**Question : quelle est la taille moyenne des arbres dans chaque arrondissement ?**

`mart.arbres_par_arrondissement` a une ligne par réponse : hauteur moyenne (m), circonférence moyenne (cm) et `nb_arbres`, le nombre d'arbres sur lequel les moyennes sont calculées. `mart` lit `integration.arbre` (migration `012`), pas le staging.

`ingest/arbres_mart.py` retire d'abord les arrondissements qui n'ont plus d'arbre, puis `MERGE` le résultat du `GROUP BY` et ne réécrit que les réponses qui ont changé.

```powershell
.\.venv\Scripts\python.exe -m ingest.arbres_mart
```

Vérifié : premier passage 17 lignes, second passage 0 ; la somme de `nb_arbres` vaut 17 893, le nombre d'arbres en `integration` ; aucun faux arbre ni arbre refusé n'y entre.

**Limites de la réponse :**

- Seuls les 20 000 premiers arbres (dans l'ordre d'`idbase`) sont chargés, sur environ 220 000 : ce n'est pas un échantillon aléatoire.
- Les 8e, 9e et 10e arrondissements n'y figurent pas, et le 2e ne compte que 24 arbres.
- Les arbres refusés (environ 10 %) sont exclus des moyennes.

### Rejouer toute la chaîne, dans l'ordre

1. Une seule fois, exécuter dans `m1-db` les migrations `000` (schémas), `007` (points de reprise) puis `008` à `013`, chacune avec la connexion indiquée dans son README.
2. Renseigner `.env` (voir `.env.example`), puis :

```powershell
.\.venv\Scripts\python.exe -m ingest.arbres
```
```powershell
.\.venv\Scripts\python.exe -m ingest.demo_rejets
```
```powershell
.\.venv\Scripts\python.exe -m ingest.arbres_integration
```
```powershell
.\.venv\Scripts\python.exe -m ingest.arbres_mart
```

Un second passage de `demo_rejets`, `arbres_integration` et `arbres_mart` ne change rien. `ingest.arbres`, lui, est incrémental : relancé, il reprend au point de reprise et charge les 20 000 arbres suivants. Pour comparer deux passages identiques, ne pas le relancer entre les deux.

## TP 2, partie 2 : commandes PostgreSQL (extraction incrémentale)

La base `shop` est décrite dans le dossier `docker/`, à côté des deux dépôts (port 5433). Elle demande la migration `014` de `m1-db` et la variable `PG_DSN`.

```powershell
docker compose up -d      # dans le dossier docker/
.\.venv\Scripts\python.exe -m ingest.pg_commandes
```

`ingest/pg_commandes.py` lit par lots de 500 les commandes dont `updated_at` dépasse le watermark, les insère dans `staging.commandes_raw`, puis enregistre le watermark (`checkpoints`, connecteur `pg_commandes`).

| Passage | Résultat |
|---|---|
| Premier | 2 000 lues, 2 000 insérées, 0 doublons |
| Après `simulate_activity()` | 25 lues, 25 insérées, 0 doublons |
| Sans nouveauté | 0 lues, 0 insérées, 0 doublons |

Après le deuxième passage : 2 025 lignes pour 2 005 commandes (une ligne par version).

**Suppressions :** après `DELETE FROM commandes WHERE id = 1`, le passage lit 0 ligne et la commande 1 reste dans `commandes_raw`. Le watermark ne voit que les lignes existantes. Pour détecter une suppression : une suppression logique (colonne `deleted_at`, qui change `updated_at`), un trigger qui trace l'identifiant supprimé, une capture des changements (CDC, par exemple Debezium) ou une comparaison périodique des identifiants.

## TP 4 : connecteurs par intervalle

Un connecteur orchestrable reçoit sa date et ne lit jamais l'heure courante.

| Source | Fonction | Rejouable ? |
|---|---|---|
| Open-Meteo | `meteo_jour.fetch_day(lieu, lat, lon, jour)` | oui, sur environ 90 jours |
| PostgreSQL | `pg_commandes.fetch_between(pg, debut, fin)` | en partie : la table ne garde que la dernière version d'une commande |
| Arbres de Paris | aucune | non : le jeu n'a pas de date, on ne peut rejouer que ce qui est en staging |

Le watermark (`python -m ingest.pg_commandes`) reste disponible pour l'exécution à la main.

### Pipeline `pipeline_meteo_commandes`

```
attendre_oracle -> extraire_meteo, extraire_commandes -> valider -> charger_staging
  -> nouvelles_donnees -> integrer -> publier_mart -> rapport
                       -> rien_a_charger ----------> rapport
```

- Planification : une fois par jour à 00:00 UTC, chaque run traite la journée de son intervalle.
- Lancer : copier `airflow/.env.example` en `airflow/.env`, `docker network create ingest-net` (une fois), puis `docker compose up -d --build` dans `airflow/`. Interface : http://localhost:8090.
- Lieux météo : Variable `meteo_commandes_config` (JSON). Adresse de PostgreSQL : `PG_DSN` de `airflow/.env`.
- Entre les tâches : des fichiers dans `airflow/data/<dag>/<jour>/` ; XCom ne porte que des chemins et des compteurs.
- Tables commandes : migrations 015 à 018 du dépôt SQL.

### Fiabilité

| Réglage | Valeur | Pourquoi |
|---|---|---|
| `retries` | 3 | une coupure réseau courte se répare sans intervention |
| `retry_delay` + recul exponentiel | 30 s, ~1 min, ~2 min (10 min au plus) | laisse à la source le temps de revenir |
| `execution_timeout` | 10 min | une tâche bloquée est tuée, elle ne reste pas « running » |
| `dagrun_timeout` | 1 h | un run entier ne dépasse pas sa fenêtre |
| `max_active_runs` | 1 | pas d'écritures concurrentes |
| capteur Oracle | `reschedule`, toutes les 30 s, 10 min au plus | libère le worker pendant l'attente |
| `on_failure_callback` | `airflow/data/alertes.log` | une ligne par échec définitif |

Panne d'essai : `docker exec airflow airflow variables set simulate_failure true`, puis remettre `false`.

### Démonstrations (exécutées le 2026-12-17)

**Run normal, puis relance.** Run planifié : 138 lignes lues, 72 mesures météo insérées. Après un Clear sans nouveauté : 0 insérée, branche `rien_a_charger`.

**Panne.** `simulate_failure=true` : 4 essais, puis `extraire_meteo` et `extraire_commandes` en `failed`, le reste en `upstream_failed`, une ligne par tâche dans `alertes.log`. Variable remise à `false`, puis Clear : le run réussit sur le même intervalle. Une vraie coupure réseau s'est aussi produite : les essais ont échoué et `dagrun_timeout` a fermé le run au bout d'une heure.

**Backfill de 7 jours.**

```
docker exec airflow airflow backfill create --dag-id pipeline_meteo_commandes --from-date 2026-12-10 --to-date 2026-12-16 --reprocess-behavior completed --max-active-runs 1
```

| Table | Avant | Après le 1er | Après le 2e |
|---|---|---|---|
| `staging.meteo_raw` | 180 | 540 | 540 |
| `staging.commandes_raw` | 2025 | 2025 | 2025 |
| `integration.meteo_observation` | 177 | 529 | 529 |
| `integration.commande` | 2005 | 2005 | 2005 |
| `mart.meteo_quotidienne` | 11 | 25 | 25 |

`--max-active-runs 1` est nécessaire : un backfill a sa propre limite et ignore le `max_active_runs` du DAG (constaté : 7 runs démarrés à la même seconde).

### Question : commande créée le 5 décembre, modifiée le 8

- **Quel run la prend ?** Celui du **8** (intervalle du 8 à 00:00 au 9 à 00:00) : l'extraction filtre sur `updated_at`. Vérifié : absente de l'intervalle du 5, présente dans celui du 8.
- **Combien de lignes dans `integration.commande` ?** **Une** : la clé primaire est l'identifiant de commande, et le `MERGE` garde la version la plus récente.
- **Et en staging ?** Une version (celle du 8), ou deux si la version du 5 avait été captée avant la modification. Un backfill du 5 ne peut plus la retrouver : la source ne garde que la dernière version.

### Graphe du DAG

```mermaid
graph LR
  attendre_oracle --> extraire_meteo & extraire_commandes --> valider --> charger_staging --> nouvelles_donnees
  nouvelles_donnees --> integrer --> publier_mart --> rapport
  nouvelles_donnees --> rien_a_charger --> rapport
```

## Documentation
- [Feuille de route](docs/feuille-de-route.md)
- [Architecture](docs/architecture.md)
- [Exploitation et dépannage](docs/exploitation.md)
- [Runbook : le DAG a échoué](docs/runbook-panne.md)
- [Décisions](docs/decisions.md)
- [Méthode de travail Git](docs/workflow-git.md)
