# Méthode de travail Git

S'applique aux deux dépôts.

## Principes
- `main` reste toujours fonctionnelle.
- Seul le tout premier commit (README, `.gitignore` et modèle de pull request) va directement sur `main`.
- Ensuite : une tâche = une branche = une pull request.

## Nommage

| Branche | Usage | Exemple de commit |
|---|---|---|
| `feat/…` | nouvelle fonctionnalité | `feat(ingestion): charge la météo dans staging` |
| `fix/…` | correction | `fix(ingestion): ignore generationtime_ms dans l'empreinte` |
| `docs/…` | documentation | `docs(readme): décrit l'installation` |
| `chore/…` | outillage, configuration | `chore(airflow): ajoute le fichier Compose` |

## Cycle d'une tâche

1. Partir d'un `main` à jour : `git switch main`, puis `git pull`.
2. Créer la branche : `git switch -c feat/ma-tache`.
3. Travailler, vérifier : `git status`, `git diff`.
4. Ajouter les fichiers voulus : `git add <fichiers>`, puis `git commit`.
5. Publier : `git push -u origin feat/ma-tache`.
6. Ouvrir la pull request sur GitHub et remplir le modèle.
7. Relire l'onglet « Files changed » et cocher la liste.
8. Fusionner (« Create a merge commit »), puis supprimer la branche sur GitHub.
9. En local : `git switch main`, `git pull`, `git branch -d feat/ma-tache`.

## Protection de `main` sur GitHub
Dans les réglages du dépôt : exiger une pull request avant fusion et interdire les push forcés. En travaillant seul, laisser le nombre d'approbations requises à 0, car on ne peut pas approuver sa propre pull request. Sur un compte gratuit, cette protection n'est disponible que pour les dépôts publics.
