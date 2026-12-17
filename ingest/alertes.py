"""Alerte d'échec : une ligne par tâche tombée définitivement, après les nouvelles tentatives."""
from datetime import datetime, timezone
from pathlib import Path


def ligne_alerte(dag, tache, run_id, essai, exception, quand):
    message = " ".join(str(exception).split())[:300]   # une alerte = une seule ligne
    return (f"{quand.isoformat()} ECHEC dag={dag} task={tache} run={run_id} essai={essai} "
            f"erreur={type(exception).__name__}: {message}")


def ecrire_alerte(chemin, dag, tache, run_id, essai, exception):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "a", encoding="utf-8") as fichier:
        fichier.write(ligne_alerte(dag, tache, run_id, essai, exception, datetime.now(timezone.utc)) + "\n")
