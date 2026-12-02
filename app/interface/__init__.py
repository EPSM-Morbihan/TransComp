"""Pages de l'interface web.

Importer ce paquet suffit à enregistrer toutes les routes : chaque module
déclare ses pages avec le décorateur @ui.page.
"""
from nicegui import ui

from . import administration, aide, connexion, generation, liste, saisie  # noqa: F401
from . import commun


@ui.page("/")
def accueil() -> None:
    """Point d'entrée : oriente vers la connexion ou la saisie."""
    compte = commun.compte_courant()
    if compte is None:
        ui.navigate.to("/connexion")
    elif compte.doit_changer_mdp:
        ui.navigate.to("/mot-de-passe")
    else:
        ui.navigate.to("/saisie")


__all__ = [
    "accueil",
    "administration",
    "aide",
    "commun",
    "connexion",
    "generation",
    "liste",
    "saisie",
]
