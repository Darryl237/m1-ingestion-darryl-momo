"""Règles de validation avant le staging. Des fonctions pures : (objet) -> liste des raisons."""
STATUTS = {"creee", "payee", "expediee", "annulee"}


def _hors(valeur, mini, maxi):
    return not isinstance(valeur, (int, float)) or not mini <= valeur <= maxi


def raisons_meteo(item):
    mesure = item.get("current") or {}
    raisons = []
    if not mesure.get("time"):
        raisons.append("instant absent")
    if _hors(mesure.get("temperature_2m"), -60, 60):
        raisons.append("température absente ou hors bornes")
    if _hors(mesure.get("wind_speed_10m"), 0, 400):
        raisons.append("vent absent ou hors bornes")
    return raisons


def raisons_commande(item):
    raisons = [f"{champ} absent" for champ in ("id", "client_id", "created_at", "updated_at")
               if item.get(champ) is None]
    if _hors(item.get("montant"), 0.01, 10**8):
        raisons.append("montant absent ou non positif")
    if item.get("statut") not in STATUTS:
        raisons.append("statut inconnu")
    return raisons


def separer(items, regle):
    """Renvoie (valides, rejets) ; un rejet garde l'objet et ses raisons."""
    valides, rejets = [], []
    for item in items:
        raisons = regle(item)
        if raisons:
            rejets.append({"objet": item, "raisons": raisons})
        else:
            valides.append(item)
    return valides, rejets
