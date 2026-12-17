"""Règles de qualité des arbres de Paris. Fonction pure : ni réseau, ni base.

verifier(arbre) renvoie la liste des règles non respectées ; vide = arbre conforme.
Un refus n'est jamais une suppression : l'arbre est conservé dans arbres_rejets, avec la raison.
"""
HAUTEUR_MIN, HAUTEUR_MAX = 1, 40  # mètres ; 0 est utilisé à la place de « inconnu » dans la source
CIRCONFERENCE_MIN, CIRCONFERENCE_MAX = 1, 1000  # centimètres
REMARQUABLE_PERMIS = ("OUI", "NON")


def _est_un_nombre(valeur):
    """Vrai pour un entier ou un décimal. Un booléen ou un texte comme "12" n'en est pas un."""
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool)


def verifier(arbre):
    """Renvoie la liste des raisons de rejet de cet arbre ([] s'il est conforme)."""
    raisons = []

    espece = arbre.get("espece")  # règle 1 : champ obligatoire
    if not isinstance(espece, str) or not espece.strip():
        raisons.append("espece obligatoire : vide ou absente")

    hauteur = arbre.get("hauteurenm")  # règle 2 : type et borne
    if not _est_un_nombre(hauteur) or not HAUTEUR_MIN <= hauteur <= HAUTEUR_MAX:
        raisons.append(f"hauteurenm hors borne [{HAUTEUR_MIN}, {HAUTEUR_MAX}] : {hauteur!r}")

    circonference = arbre.get("circonferenceencm")  # règle 3 : type et borne
    if not _est_un_nombre(circonference) or not CIRCONFERENCE_MIN <= circonference <= CIRCONFERENCE_MAX:
        raisons.append(
            f"circonferenceencm hors borne [{CIRCONFERENCE_MIN}, {CIRCONFERENCE_MAX}] : {circonference!r}"
        )

    remarquable = arbre.get("remarquable")  # règle 4 : liste de valeurs permises
    if remarquable not in REMARQUABLE_PERMIS:
        raisons.append(f"remarquable hors liste {REMARQUABLE_PERMIS} : {remarquable!r}")

    return raisons