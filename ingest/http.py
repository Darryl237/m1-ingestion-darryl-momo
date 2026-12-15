"""Appels HTTP. Ce module ne connaît ni la base ni le format des données.

get_with_retry() réessaie ce qui peut guérir tout seul (réseau, 429, 5xx) et
s'arrête tout de suite sur le reste (401, 403, 404... : réessayer ne servirait à rien).
"""
import logging
import random
import time

import requests
import truststore

# Utilise les certificats de Windows : nécessaire quand un antivirus inspecte le HTTPS.
# La vérification des certificats reste active.
truststore.inject_into_ssl()

TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 5
BASE_DELAY = 1.0  # secondes ; le délai double à chaque tentative
MAX_DELAY = 60.0  # plafond du délai, et plus longue attente Retry-After acceptée

log = logging.getLogger("ingest.http")


class HttpError(RuntimeError):
    """Échec définitif : erreur non réessayable, ou tentatives épuisées."""


def _is_transient(status):
    """429 (trop de requêtes) et 5xx (panne côté serveur) : ça peut passer plus tard."""
    return status == 429 or 500 <= status <= 599


def _backoff(attempt):
    """Délai exponentiel plafonné, avec jitter : entre la moitié et la totalité du délai.

    Le jitter évite que plusieurs clients réessaient tous exactement au même moment.
    """
    delay = min(MAX_DELAY, BASE_DELAY * 2 ** (attempt - 1))
    return random.uniform(delay / 2, delay)


def _retry_after(resp):
    """Valeur de Retry-After en secondes, ou None (absent, ou date HTTP non gérée)."""
    try:
        return float(resp.headers.get("Retry-After"))
    except (TypeError, ValueError):
        return None


def _api_message(resp):
    """Message d'erreur renvoyé par l'API (champ "message" chez GitHub), sinon le début du corps."""
    try:
        return resp.json()["message"]
    except (ValueError, KeyError, TypeError):
        return resp.text[:200]


def get_with_retry(url, params=None, headers=None):
    """GET avec retry. Renvoie la réponse (2xx) ou lève HttpError."""
    problem = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=TIMEOUT_SECONDS)
        except requests.exceptions.SSLError as exc:
            # Certificat refusé : définitif, on ne contourne jamais la vérification.
            raise HttpError(f"Certificat refusé sur {url} : {exc}") from exc
        except (requests.ConnectionError, requests.Timeout) as exc:
            problem = f"erreur réseau ({type(exc).__name__})"
            wait = _backoff(attempt)
        else:
            if resp.ok:
                return resp
            if not _is_transient(resp.status_code):
                raise HttpError(
                    f"HTTP {resp.status_code} sur {url}, non réessayé : {_api_message(resp)}"
                )
            problem = f"HTTP {resp.status_code}"
            retry_after = _retry_after(resp)
            if retry_after is not None and retry_after > MAX_DELAY:
                raise HttpError(
                    f"HTTP {resp.status_code} sur {url} : l'API demande d'attendre "
                    f"{retry_after:.0f} s (plus que {MAX_DELAY:.0f} s). Relancer plus tard : "
                    "le checkpoint permet de reprendre."
                )
            wait = retry_after if retry_after is not None else _backoff(attempt)
        if attempt == MAX_ATTEMPTS:
            break
        log.warning(
            "%s sur %s : tentative %d/%d, nouvel essai dans %.1f s",
            problem, url, attempt, MAX_ATTEMPTS, wait,
        )
        time.sleep(wait)
    raise HttpError(f"Abandon après {MAX_ATTEMPTS} tentatives sur {url} : {problem}")
