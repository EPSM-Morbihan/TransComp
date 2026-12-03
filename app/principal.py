"""Lancement du programme : ouvre l'interface dans le navigateur par défaut."""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import socket
import sys
import traceback

from nicegui import app, ui
from nicegui.storage import Storage

from . import config, interface, securite, services  # noqa: F401

PORT_PREFERE = 8137

# Temps laissé au navigateur pour se reconnecter avant que l'on conclue que
# le dernier onglet est bien parti. Un changement de page passe très en
# dessous ; une fermeture d'onglet ne revient jamais.
DELAI_ABANDON = 5.0


def _flux_de_secours() -> None:
    """Donne une sortie et une erreur standard au programme compilé.

    Compilé en mode fenêtré, il n'en a aucune : PyInstaller laisse
    sys.stdout et sys.stderr à None. Plusieurs bibliothèques (uvicorn, le
    module logging) s'attendent pourtant à pouvoir écrire quelque part. On
    leur fournit un puits sans fond plutôt que de les laisser tomber sur None.
    """
    for nom in ("stdout", "stderr"):
        if getattr(sys, nom, None) is None:
            try:
                setattr(sys, nom, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


def _rediriger_stockage_nicegui() -> None:
    """Range les sessions NiceGUI dans le dossier du poste.

    Important une fois le programme compilé : le répertoire courant n'est pas
    forcément celui de l'exécutable, et pas forcément accessible en écriture.
    Sur le poste et non dans le dossier de travail, car NiceGUI y écrit à
    chaque interaction : sur un partage réseau, cela se sentirait.
    """
    Storage.path = config.dossier_sessions()


def _port_libre(prefere: int = PORT_PREFERE) -> int:
    """Renvoie le port préféré s'il est disponible, sinon un port libre."""
    for port in range(prefere, prefere + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test:
            test.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                test.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test:
        test.bind(("127.0.0.1", 0))
        return int(test.getsockname()[1])


def lancer(ouvrir_navigateur: bool = True, port: int | None = None) -> None:
    # Préparatifs effectués une seule fois, avant que le serveur ne démarre :
    # création de la base, purge de la fenêtre glissante, lecture de l'export.
    _flux_de_secours()
    _rediriger_stockage_nicegui()

    # Tant que le dossier de travail n'est pas choisi — ou qu'il ne répond pas
    # — il n'y a pas de base à ouvrir. Le programme démarre tout de même : la
    # page de connexion affichera l'écran qui demande où ranger les données.
    # C'est ce qui évite qu'un partage déconnecté rende le programme muet.
    probleme = services.demarrer()

    @app.on_disconnect
    async def _fermer_si_plus_personne() -> None:
        """Arrête le programme quand le dernier onglet s'en va.

        Le navigateur est la seule fenêtre de ce programme : quand il n'en
        reste aucune, il n'y a plus personne à servir. Sans cela, fermer
        l'onglet laissait derrière soi un processus invisible, que l'on ne
        pouvait plus arrêter que par le gestionnaire des tâches — et qui
        gardait le port occupé.

        Recharger une page ou passer d'un écran à l'autre est aussi une
        déconnexion : on attend que le navigateur ait eu le temps de se
        reconnecter avant d'en tirer une conclusion.
        """
        from .interface import commun

        await asyncio.sleep(DELAI_ABANDON)
        if any(client.has_socket_connection for client in app.clients()):
            return
        commun.arreter_serveur()

    @app.on_startup
    def _journaliser_demarrage() -> None:
        from . import bdd

        if probleme:
            return
        etat = services.etat_export()
        if etat.disponible:
            detail = (
                f"export du {etat.base.horodatage_fichier:%d/%m/%Y %H:%M}, "
                f"{len(etat.base.patients)} patients"
            )
        else:
            detail = f"export indisponible ({etat.erreur})"
        bdd.journaliser(
            "demarrage",
            f"Version {config.APP_VERSION} — données dans "
            f"{config.dossier_donnees()} — {detail}.",
        )

    ui.run(
        title=config.APP_NOM,
        favicon="🚑",
        host="127.0.0.1",
        port=port or _port_libre(),
        show=ouvrir_navigateur,
        reload=False,
        dark=False,
        language="fr",
        storage_secret=securite.secret_session(),
        uvicorn_logging_level="warning",
    )


def _signaler_erreur(trace: str) -> None:
    """Rend visible une erreur de démarrage, même sans fenêtre console.

    Elle est écrite dans un journal rangé sur le poste — jamais dans le
    dossier de travail, qui est souvent la cause du problème — et montrée dans
    une boîte de dialogue Windows quand le programme est compilé : faute de
    quoi l'utilisateur verrait un double-clic sans aucun effet et n'aurait
    rien à rapporter.
    """
    horodatage = dt.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    message = f"{config.APP_NOM} n'a pas pu démarrer."
    try:
        chemin = config.chemin_journal_erreurs()
        with chemin.open("a", encoding="utf-8") as flux:
            flux.write(f"\n===== {horodatage} =====\n{trace}")
        message += f"\n\nLe détail a été écrit dans :\n{chemin}"
    except OSError:
        message += f"\n\n{trace[-800:]}"

    if getattr(sys, "frozen", False) and sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, message, f"{config.APP_NOM} — erreur", 0x10  # MB_ICONERROR
            )
        except Exception:  # une boîte de dialogue ne doit jamais masquer l'erreur
            pass
    print(message, file=sys.stderr)


def lancer_protege() -> None:
    """Point d'entrée de l'exécutable : comme lancer(), mais bavard en cas d'échec."""
    _flux_de_secours()
    try:
        lancer()
    except SystemExit:
        raise
    except BaseException:
        _signaler_erreur(traceback.format_exc())
        raise
