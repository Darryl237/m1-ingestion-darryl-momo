"""Règles de qualité : un test par règle, bornes incluses, raisons cumulées."""
import pytest

from ingest import arbres, demo_rejets, verifier

BON = {"idbase": 1, "espece": "platanoides", "hauteurenm": 12, "circonferenceencm": 128, "remarquable": "NON"}


def avec(**champs):
    return {**BON, **champs}


def test_un_arbre_conforme_n_a_aucune_raison():
    assert verifier.verifier(BON) == []


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("espece", None), ("espece", "   "),
        ("hauteurenm", 0), ("hauteurenm", 112), ("hauteurenm", "12"), ("hauteurenm", None),
        ("circonferenceencm", 0), ("circonferenceencm", 1198), ("circonferenceencm", None),
        ("remarquable", None), ("remarquable", "oui"),
    ],
)
def test_chaque_regle_rejette_son_defaut(champ, valeur):
    raisons = verifier.verifier(avec(**{champ: valeur}))

    assert len(raisons) == 1 and champ in raisons[0]  # une seule raison, qui nomme le champ


def test_les_bornes_sont_incluses():
    assert verifier.verifier(avec(hauteurenm=1, circonferenceencm=1)) == []
    assert verifier.verifier(avec(hauteurenm=40, circonferenceencm=1000)) == []


def test_plusieurs_defauts_donnent_plusieurs_raisons():
    raisons = verifier.verifier(avec(espece=None, hauteurenm=0))

    assert len(raisons) == 2


def test_un_champ_absent_est_rejete_comme_un_champ_vide():
    arbre = dict(BON)
    del arbre["espece"]

    assert len(verifier.verifier(arbre)) == 1

def test_les_faux_arbres_de_la_demonstration_sont_tous_refuses():
    conformes, refuses = arbres.trier(demo_rejets.FAUX)

    assert conformes == [] and len(refuses) == len(demo_rejets.FAUX)
