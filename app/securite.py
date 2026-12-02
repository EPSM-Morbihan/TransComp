"""Hachage des mots de passe et politique de complexité.

Utilise uniquement la bibliothèque standard (hashlib.scrypt) : aucune
dépendance externe, ce qui simplifie la compilation PyInstaller.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import string
import unicodedata

from . import config

# Paramètres scrypt (coût mémoire ~16 Mo, rapide mais solide pour un usage local)
_N = 2 ** 14
_R = 8
_P = 1
_LONGUEUR_CLE = 32

# Exactement : !"#$%&'()*+,-./:;<=>?@[]^_`{|}~ et l'antislash
CARACTERES_SPECIAUX = string.punctuation


def hacher(mot_de_passe: str, sel: bytes | None = None) -> tuple[str, str]:
    """Retourne (hash_hex, sel_hex) pour un mot de passe donné."""
    if sel is None:
        sel = os.urandom(16)
    cle = hashlib.scrypt(
        mot_de_passe.encode("utf-8"), salt=sel, n=_N, r=_R, p=_P, dklen=_LONGUEUR_CLE
    )
    return cle.hex(), sel.hex()


def verifier(mot_de_passe: str, hash_hex: str, sel_hex: str) -> bool:
    """Vérifie un mot de passe en temps constant."""
    try:
        sel = bytes.fromhex(sel_hex)
    except ValueError:
        return False
    calcule, _ = hacher(mot_de_passe, sel)
    return hmac.compare_digest(calcule, hash_hex)


def controler_politique(mot_de_passe: str, login: str = "") -> list[str]:
    """Retourne la liste des règles non respectées (vide si le mot de passe est valide).

    Règles demandées : au moins 12 caractères, au moins une majuscule,
    au moins un caractère spécial.
    """
    erreurs: list[str] = []
    if len(mot_de_passe) < config.MDP_LONGUEUR_MIN:
        erreurs.append(f"au moins {config.MDP_LONGUEUR_MIN} caractères")
    if not any(c.isupper() for c in mot_de_passe):
        erreurs.append("au moins une majuscule")
    if not any(c in CARACTERES_SPECIAUX for c in mot_de_passe):
        erreurs.append("au moins un caractère spécial (ex. ! * ? # @)")
    if mot_de_passe == config.MDP_PAR_DEFAUT:
        erreurs.append("un mot de passe différent du mot de passe par défaut")
    if login and mot_de_passe.lower() == login.lower():
        erreurs.append("un mot de passe différent du nom d'utilisateur")
    return erreurs


def description_politique() -> str:
    return (
        f"{config.MDP_LONGUEUR_MIN} caractères minimum, "
        "au moins une majuscule et au moins un caractère spécial."
    )


def nettoyer_login(login: str) -> str:
    """Normalise un identifiant : minuscules, sans accent ni espace superflu."""
    login = unicodedata.normalize("NFKD", login.strip())
    login = "".join(c for c in login if not unicodedata.combining(c))
    return login.lower()


def login_valide(login: str) -> bool:
    autorises = set(string.ascii_lowercase + string.digits + "._-")
    return bool(login) and 3 <= len(login) <= 32 and set(login) <= autorises


def secret_session() -> str:
    """Secret de signature des cookies de session, persistant entre deux lancements."""
    chemin = config.chemin_secret_session()
    if chemin.exists():
        valeur = chemin.read_text(encoding="utf-8").strip()
        if valeur:
            return valeur
    valeur = secrets.token_hex(32)
    chemin.write_text(valeur, encoding="utf-8")
    try:  # best effort : restreindre l'accès au fichier
        os.chmod(chemin, 0o600)
    except OSError:
        pass
    return valeur
