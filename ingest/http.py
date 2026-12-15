"""Appels HTTP. Ce module ne connaît ni la base ni le format des données.

Le retry (étape 1.3) viendra ici.
"""
import requests
import truststore

# Utilise les certificats de Windows : nécessaire quand un antivirus inspecte le HTTPS.
# La vérification des certificats reste active.
truststore.inject_into_ssl()

TIMEOUT_SECONDS = 10


def get(url, params=None, headers=None):
    """Une requête GET. Renvoie la réponse entière, ou lève une exception si 4xx/5xx."""
    resp = requests.get(url, params=params, headers=headers, timeout=TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp