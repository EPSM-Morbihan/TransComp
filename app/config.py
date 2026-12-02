r"""Configuration et emplacement des fichiers.

Trois racines, et la distinction compte :

* le dossier du **programme** (`dossier_base`), qui ne contient que
  l'exécutable et peut très bien être en lecture seule ;
* le dossier du **poste** (`dossier_poste`), sous %LOCALAPPDATA%, où ne vivent
  que les choses propres à cette machine : le pointeur vers le dossier de
  travail, le secret de session, le journal des erreurs et les sessions
  ouvertes ;
* le **dossier de travail** (`dossier_donnees`), choisi par l'administrateur
  au premier lancement, qui contient tout le recueil : la base, les fichiers
  transmis à l'ATIH et l'export des séjours déposé par la DSI.

La séparation a un but précis. Un poste se remplace ; un recueil non. Posé sur
un partage réseau sauvegardé, le dossier de travail survit à la machine : il
suffit de réinstaller le programme ailleurs et de le désigner à nouveau pour
retrouver l'historique entier.

TransComp reste un programme **monoposte** : le dossier de travail n'est pas
prévu pour être ouvert par deux postes à la fois. Le jour où plusieurs
personnes devront saisir en même temps, la réponse ne sera pas un fichier
partagé mais un vrai serveur de base de données.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

APP_NOM = "TransComp"
APP_DESCRIPTION = "Saisie des transports — FICHCOMP Transports ATIH (psychiatrie)"
# Versionnement par millésime : l'année de la campagne ATIH, puis le rang de
# la livraison dans cette année. Un recueil PMSI vit au rythme des campagnes,
# pas à celui des numéros de version.
APP_VERSION = "2026-1"

# Icône de l'application (Material Icons). Un véhicule de transport de
# personnes, pas de marchandises. Le glyphe « ambulance » de Material Symbols
# a été écarté : surchargé d'un gyrophare et d'une pastille, il devient
# illisible à la taille de l'en-tête.
APP_ICONE = "local_taxi"

# Mot de passe attribué aux comptes créés par l'administrateur.
# L'utilisateur est obligé de le changer à sa première connexion.
MDP_PAR_DEFAUT = "transport*26"

# Politique de mot de passe
MDP_LONGUEUR_MIN = 12

# Durée de conservation : 18 mois glissants (mois courant + 17 mois pleins).
CONSERVATION_MOIS = 18

# L'export des séjours est produit 2 fois par jour, à 12 h d'intervalle.
EXPORT_INTERVALLE_HEURES = 12
# Au-delà de ce délai, l'export est signalé comme périmé.
EXPORT_PERIME_HEURES = 14

# Variables d'environnement, pour les tests et les installations particulières.
VARIABLE_DONNEES = "TRANSCOMP_DONNEES"
VARIABLE_POSTE = "TRANSCOMP_POSTE"

NOM_POINTEUR = "emplacement.txt"
NOM_BDD = "transports.sqlite"
NOM_SECRET = "session.key"
NOM_JOURNAL_ERREURS = "erreur.log"
SOUS_DOSSIER_EXPORTS = "exports"
SOUS_DOSSIER_SESSIONS = "sessions"

# L'export des séjours est reconnu à son extension, pas à son nom : la DSI
# dépose le fichier qu'elle produit, le programme retient le plus récent.
MOTIF_EXPORT = "*.csv"


class EmplacementIndisponible(Exception):
    """Le dossier de travail n'est pas choisi, ou n'est pas joignable."""


def dossier_base() -> Path:
    """Dossier du programme (à côté de l'exécutable une fois compilé)."""
    if getattr(sys, "frozen", False):  # PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def dossier_poste() -> Path:
    r"""%LOCALAPPDATA%\TransComp : ce qui ne concerne que cette machine.

    « Local » et non « Roaming » : rien de ce qui est ici n'a de sens sur un
    autre poste, et un profil itinérant recopierait le tout à chaque ouverture
    de session.

    Ce dossier est toujours joignable, même quand le partage réseau ne l'est
    pas. C'est ce qui permet au programme de démarrer malgré tout, d'écrire son
    journal d'erreurs et d'afficher l'écran qui demande où sont les données.
    """
    impose = os.environ.get(VARIABLE_POSTE, "").strip()
    if impose:
        dossier = Path(impose).expanduser()
    else:
        racine = os.environ.get("LOCALAPPDATA")
        dossier = (
            Path(racine) / APP_NOM if racine else Path.home() / f".{APP_NOM.lower()}"
        )
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


# --------------------------------------------------------------------------
# Dossier de travail
# --------------------------------------------------------------------------

def chemin_pointeur() -> Path:
    """Fichier qui mémorise le dossier de travail choisi.

    Il ne peut pas être rangé dans la base, puisqu'il faut le lire pour la
    trouver. D'où ce minuscule fichier texte, écrit par le programme.
    """
    return dossier_poste() / NOM_POINTEUR


def emplacement_choisi() -> Path | None:
    """Dossier de travail demandé, sans vérifier qu'il est joignable.

    La variable d'environnement l'emporte sur le pointeur : on peut ainsi
    essayer un autre emplacement sans toucher à l'installation.
    """
    brut = os.environ.get(VARIABLE_DONNEES, "").strip()
    if brut:
        return Path(brut).expanduser()
    try:
        lignes = chemin_pointeur().read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None
    for ligne in lignes:
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#"):
            return Path(ligne).expanduser()
    return None


def definir_emplacement(dossier: Path) -> None:
    """Mémorise le dossier de travail pour les prochains lancements."""
    chemin_pointeur().write_text(
        f"# Dossier de travail de {APP_NOM} : une seule ligne, un chemin.\n"
        f"{dossier}\n",
        encoding="utf-8",
    )
    oublier_dossier_donnees()


@lru_cache(maxsize=1)
def dossier_donnees() -> Path:
    """Dossier de travail, résolu une fois pour toutes au premier appel.

    Lève EmplacementIndisponible tant qu'il n'a pas été choisi, ou quand il ne
    répond pas — un partage déconnecté, par exemple. L'échec n'est pas mis en
    cache : un nouvel appel retente.
    """
    dossier = emplacement_choisi()
    if dossier is None:
        raise EmplacementIndisponible(
            "Aucun dossier de travail n'a encore été choisi."
        )
    try:
        dossier.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise EmplacementIndisponible(
            f"Le dossier de travail « {dossier} » ne répond pas : {exc}"
        ) from None
    return dossier


def oublier_dossier_donnees() -> None:
    """Annule la résolution mémorisée (changement d'emplacement, tests)."""
    dossier_donnees.cache_clear()


def probleme_emplacement() -> str:
    """Message expliquant pourquoi le dossier de travail est inutilisable.

    Chaîne vide quand tout va bien : c'est le test que font le lancement et la
    page de connexion avant de toucher à la base.
    """
    try:
        dossier_donnees()
    except EmplacementIndisponible as exc:
        return str(exc)
    return ""


# --------------------------------------------------------------------------
# Chemins du dossier de travail
# --------------------------------------------------------------------------

def chemin_bdd() -> Path:
    return dossier_donnees() / NOM_BDD


def dossier_exports() -> Path:
    d = dossier_donnees() / SOUS_DOSSIER_EXPORTS
    d.mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------
# Chemins du poste
# --------------------------------------------------------------------------

def dossier_sessions() -> Path:
    """Sessions NiceGUI : propres au poste, et écrites à chaque interaction."""
    d = dossier_poste() / SOUS_DOSSIER_SESSIONS
    d.mkdir(parents=True, exist_ok=True)
    return d


def chemin_secret_session() -> Path:
    """Secret signant les cookies : un secret n'a rien à faire sur un partage.

    Le perdre ne coûte rien d'autre qu'une reconnexion.
    """
    return dossier_poste() / NOM_SECRET


def chemin_journal_erreurs() -> Path:
    """Journal des échecs de démarrage.

    Sur le poste, délibérément : c'est souvent le dossier de travail qui est en
    cause, et un journal qu'on ne peut pas écrire ne sert à rien.
    """
    return dossier_poste() / NOM_JOURNAL_ERREURS
