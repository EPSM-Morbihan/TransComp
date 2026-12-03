"""Éléments partagés par toutes les pages : session, en-tête, aides visuelles."""
from __future__ import annotations

import datetime as dt
import os
import string
import threading
from pathlib import Path

from nicegui import app, ui

from .. import config, services

# --------------------------------------------------------------------------
# Thème
# --------------------------------------------------------------------------

COULEURS = {
    "primary": "#1f6f8b",     # bleu ardoise, sobre
    "secondary": "#2e8b7a",   # vert d'eau
    "accent": "#b4654a",
    "positive": "#2e7d52",
    "negative": "#b3261e",
    "warning": "#b26a00",
    "info": "#1f6f8b",
}

CSS = """
.bloc-etape {
    border: 1px solid #d8dee3;
    border-radius: 10px;
    padding: 18px 20px 20px 20px;
    background: #ffffff;
}
.numero-etape {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 26px; height: 26px;
    border-radius: 50%;
    background: #1f6f8b; color: #fff;
    font-weight: 600; font-size: 14px;
    margin-right: 10px; flex: 0 0 auto;
}
.encart-pedago {
    background: #eef5f8;
    border-left: 4px solid #1f6f8b;
    border-radius: 0 8px 8px 0;
    padding: 10px 14px;
    font-size: 13.5px;
    color: #27414c;
}
/* Les encarts citent des chemins de dossier, qui n'ont aucun endroit où se
   couper : sans cela, un chemin réseau un peu long déborde de sa carte. */
.encart-pedago code {
    background: #dcecf3;
    border-radius: 4px;
    padding: 1px 4px;
    overflow-wrap: anywhere;
}
.ligne-atih {
    font-family: "Cascadia Mono", Consolas, "Courier New", monospace;
    font-size: 13px;
    letter-spacing: 0.5px;
    background: #1e2a30; color: #e8f1f5;
    padding: 10px 12px; border-radius: 6px;
    white-space: pre; overflow-x: auto;
}
/* Variante compacte : les 63 caractères tiennent dans le panneau latéral. */
.ligne-atih.etroite {
    font-size: 10.5px;
    letter-spacing: 0;
    padding: 8px 9px;
}
.ligne-atih .vide { color: #6d8794; }
.etiquette-champ { font-size: 12px; color: #5c6b74; text-transform: uppercase;
                   letter-spacing: 0.6px; }

/* Le récapitulatif reste visible pendant qu'on descend dans la saisie.
   Le décalage laisse passer l'en-tête, qui est lui aussi fixe. Si le contenu
   dépasse la hauteur de l'écran, c'est le panneau qui défile, pas la page. */
.colonne-recap {
    position: sticky;
    top: 104px;
    align-self: flex-start;
    max-height: calc(100vh - 124px);
    overflow-y: auto;
}
"""


def appliquer_theme() -> None:
    ui.colors(**COULEURS)
    ui.add_css(CSS)


# --------------------------------------------------------------------------
# Session
# --------------------------------------------------------------------------

CLE_SESSION = "compte"


def ouvrir_session(compte: services.Compte) -> None:
    app.storage.user[CLE_SESSION] = {
        "login": compte.login,
        "est_admin": compte.est_admin,
        "doit_changer_mdp": compte.doit_changer_mdp,
    }


def fermer_session() -> None:
    app.storage.user.pop(CLE_SESSION, None)


def compte_courant() -> services.Compte | None:
    donnees = app.storage.user.get(CLE_SESSION)
    if not donnees:
        return None
    return services.Compte(**donnees)


def marquer_mdp_change() -> None:
    donnees = app.storage.user.get(CLE_SESSION)
    if donnees:
        donnees["doit_changer_mdp"] = False
        app.storage.user[CLE_SESSION] = donnees


def exiger_connexion() -> services.Compte | None:
    """Renvoie le compte connecté, ou redirige vers la page adéquate."""
    if services.probleme_demarrage():
        # Sans base, aucune page ne peut rien afficher : on renvoie vers
        # l'écran qui demande où sont les données.
        ui.navigate.to("/connexion")
        return None
    compte = compte_courant()
    if compte is None:
        ui.navigate.to("/connexion")
        return None
    if compte.doit_changer_mdp:
        ui.navigate.to("/mot-de-passe")
        return None
    return compte


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def date_en_toutes_lettres(jour: dt.date) -> str:
    return f"{JOURS[jour.weekday()]} {jour.day} {MOIS[jour.month - 1]} {jour.year}"


def lire_date(valeur: str | None) -> dt.date | None:
    """Accepte AAAA-MM-JJ (champ date) aussi bien que JJ/MM/AAAA ou JJMMAAAA."""
    brut = (valeur or "").strip()
    if not brut:
        return None
    for motif in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d%m%Y"):
        try:
            return dt.datetime.strptime(brut, motif).date()
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------
# Briques d'affichage
# --------------------------------------------------------------------------

def etape(numero: int, titre: str, sous_titre: str = ""):
    """Encadré numéroté : la trame pédagogique de la saisie."""
    bloc = ui.column().classes("bloc-etape w-full gap-3")
    with bloc:
        with ui.row().classes("items-center gap-0 w-full no-wrap"):
            ui.html(f'<span class="numero-etape">{numero}</span>')
            with ui.column().classes("gap-0"):
                ui.label(titre).classes("text-base font-medium text-slate-800")
                if sous_titre:
                    ui.label(sous_titre).classes("text-xs text-slate-500")
    return bloc


def encart(texte: str, icone: str = "school") -> None:
    with ui.row().classes("encart-pedago items-start gap-2 w-full no-wrap"):
        ui.icon(icone).classes("text-base mt-0.5").style("color:#1f6f8b")
        ui.markdown(texte).classes("text-sm leading-snug")


def ligne_atih_coloree(ligne: str, compacte: bool = False) -> None:
    """Affiche la ligne de 63 caractères en rendant les espaces visibles."""
    visible = ligne.replace(" ", "·")
    classe = "ligne-atih etroite" if compacte else "ligne-atih"
    ui.html(f'<div class="{classe}">{visible}</div>').classes("w-full")


def nombre_fr(valeur: float) -> str:
    """Nombre à la française : virgule décimale, pas de zéro inutile."""
    texte = f"{float(valeur):g}"
    return texte.replace(".", ",")


def bandeau_export() -> None:
    """Rappelle en permanence l'état de l'export des séjours (fraîcheur comprise)."""
    etat = services.charger_export()
    if not etat.disponible:
        with ui.row().classes(
            "w-full items-center gap-2 bg-red-50 border border-red-200 "
            "rounded px-3 py-2"
        ):
            ui.icon("error_outline").classes("text-red-700")
            ui.label(f"Fichier des patients indisponible — {etat.erreur}").classes(
                "text-sm text-red-900"
            )
        return

    base = etat.base
    if base.perime:
        fond = "w-full items-center gap-2 bg-amber-50 border border-amber-200 rounded px-3 py-2"
        teinte, icone = "text-amber-900", "schedule"
        message = (
            f"{base.libelle_fraicheur()} — cet export devrait être renouvelé toutes "
            f"les {config.EXPORT_INTERVALLE_HEURES} h. Les admissions récentes "
            "peuvent en être absentes."
        )
    else:
        fond = "w-full items-center gap-2 bg-emerald-50 border border-emerald-200 rounded px-3 py-2"
        teinte, icone = "text-emerald-900", "task_alt"
        message = f"{base.libelle_fraicheur()} — {len(base.patients)} patients connus."
    with ui.row().classes(fond):
        ui.icon(icone).classes(teinte)
        ui.label(message).classes(f"text-sm {teinte}")


def entete(compte: services.Compte, onglet_actif: str) -> None:
    """Barre de navigation commune aux pages de l'application."""
    onglets = [
        ("saisie", "Saisie d'un transport", "add_road"),
        ("transports", "Transports enregistrés", "list_alt"),
        ("generation", "Génération du fichier", "description"),
        ("aide", "Aide", "help_outline"),
    ]
    if compte.est_admin:
        onglets.append(("administration", "Administration", "settings"))

    with ui.header().classes("bg-white text-slate-800 shadow-sm px-4 py-0"):
        with ui.column().classes("w-full max-w-[1180px] mx-auto gap-0"):
            with ui.row().classes("w-full items-center justify-between py-2 no-wrap"):
                with ui.row().classes("items-center gap-3 no-wrap"):
                    ui.icon(config.APP_ICONE).classes("text-2xl").style(
                        "color:#1f6f8b"
                    )
                    with ui.column().classes("gap-0"):
                        with ui.row().classes("items-baseline gap-2 no-wrap"):
                            ui.label(config.APP_NOM).classes(
                                "text-base font-semibold leading-tight"
                            )
                            ui.label("FICHCOMP Transports").classes(
                                "text-xs text-slate-400 leading-tight"
                            )
                        nom = services.etablissement() or "établissement non nommé"
                        numero = services.finess() or "FINESS non renseigné"
                        ui.label(f"{nom} — {numero}").classes(
                            "text-xs text-slate-500 leading-tight"
                        )
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.label(compte.login).classes("text-sm text-slate-600")
                    if compte.est_admin:
                        ui.badge("admin").props("color=primary outline").classes(
                            "text-xs"
                        )
                    ui.button(icon="key", on_click=lambda: ui.navigate.to("/mot-de-passe")) \
                        .props("flat round dense").tooltip("Changer mon mot de passe")
                    ui.button(icon="logout", on_click=_deconnecter) \
                        .props("flat round dense").tooltip("Se déconnecter")
                    ui.button(
                        icon="power_settings_new", on_click=_demander_arret
                    ).props("flat round dense color=negative").tooltip(
                        "Quitter le programme"
                    )

            with ui.row().classes("w-full gap-1 no-wrap"):
                for cle, libelle, icone in onglets:
                    actif = cle == onglet_actif
                    bouton = ui.button(
                        libelle,
                        icon=icone,
                        on_click=lambda c=cle: ui.navigate.to(f"/{c}"),
                    ).props("flat no-caps dense")
                    if actif:
                        bouton.classes(
                            "text-[#1f6f8b] font-semibold "
                            "border-b-2 border-[#1f6f8b] rounded-none"
                        )
                    else:
                        bouton.classes("text-slate-500 rounded-none")


def _deconnecter() -> None:
    fermer_session()
    ui.navigate.to("/connexion")


def _demander_arret() -> None:
    """Confirme avant de couper le serveur.

    Quitter n'est pas « fermer la fenêtre » : le programme s'arrête pour tous
    ceux qui l'utilisent au même moment. La question mérite donc d'être posée.
    """
    with ui.dialog() as boite, ui.card().classes("w-[440px] p-6 gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("power_settings_new").classes("text-xl").style("color:#b3261e")
            ui.label(f"Quitter {config.APP_NOM} ?").classes(
                "text-base font-medium text-slate-800"
            )
        ui.label(
            "Le serveur s'arrête : le programme devient inaccessible, y compris "
            "depuis les autres onglets ouverts. Les transports déjà enregistrés "
            "sont conservés."
        ).classes("text-sm text-slate-600 leading-snug")
        with ui.row().classes("w-full justify-end gap-2 pt-1"):
            ui.button("Annuler", on_click=boite.close).props("flat no-caps")
            ui.button(
                "Quitter",
                icon="power_settings_new",
                on_click=lambda: ui.navigate.to("/arret"),
            ).props("no-caps unelevated color=negative")
    boite.open()


def conteneur():
    """Zone centrale de contenu, largeur confortable."""
    return ui.column().classes("w-full max-w-[1180px] mx-auto gap-4 px-4 pb-16")


def pied_de_page() -> None:
    with ui.row().classes("w-full max-w-[1180px] mx-auto px-4 pt-6 pb-4 justify-center"):
        ui.label(
            f"{config.APP_NOM} — {config.APP_DESCRIPTION} — "
            f"version {config.APP_VERSION}"
        ).classes("text-xs text-slate-400 text-center")


# --------------------------------------------------------------------------
# Arrêt du serveur
# --------------------------------------------------------------------------

def arreter_serveur() -> None:
    """Arrête le serveur et s'assure que le processus meurt vraiment.

    app.shutdown() demande à uvicorn une fermeture propre, qui attend la fin
    des connexions en cours. Sous Windows, un onglet fantôme peut faire durer
    cette attente indéfiniment (NiceGUI #5443) ; sans console pour reprendre
    la main, l'utilisateur se retrouverait avec un processus increvable. On
    arme donc une sortie de secours. Si l'arrêt propre aboutit avant, le
    processus est déjà parti et la minuterie disparaît avec lui.
    """
    app.shutdown()
    secours = threading.Timer(3.0, lambda: os._exit(0))
    secours.daemon = True
    secours.start()


# --------------------------------------------------------------------------
# Choix d'un dossier
# --------------------------------------------------------------------------

# Ce que l'explorateur Windows masque lui aussi : $RECYCLE.BIN, System Volume
# Information, et le reste de la plomberie.
_ATTRIBUTS_DISCRETS = 0x2 | 0x4  # FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM


def _lecteurs() -> list[Path]:
    """Les lecteurs montés sur la machine, de A à Z."""
    trouves: list[Path] = []
    for lettre in string.ascii_uppercase:
        racine = Path(f"{lettre}:/")
        try:
            if racine.exists():
                trouves.append(racine)
        except OSError:
            continue
    return trouves


def _discret(entree: Path) -> bool:
    try:
        return bool(entree.stat().st_file_attributes & _ATTRIBUTS_DISCRETS)
    except (OSError, AttributeError):
        return entree.name.startswith(".")


def _sous_dossiers(dossier: Path) -> list[Path]:
    """Les sous-dossiers visibles, dans l'ordre alphabétique."""
    retenus: list[Path] = []
    for entree in dossier.iterdir():
        try:
            if not entree.is_dir() or _discret(entree):
                continue
        except OSError:
            continue  # lien cassé, dossier verrouillé : on passe sans bruit
        retenus.append(entree)
    retenus.sort(key=lambda chemin: chemin.name.lower())
    return retenus


async def choisir_dossier(depart: str = "") -> str | None:
    """Fait désigner un dossier en naviguant, plutôt qu'en tapant un chemin.

    Le serveur tourne sur la machine de celui qui l'utilise : lui lister ses
    dossiers depuis Python revient à lui montrer son propre poste. Personne ne
    connaît par cœur le chemin d'un partage réseau, et le taper sans faute est
    encore une autre affaire.

    Renvoie le chemin retenu, ou None si l'on a renoncé.
    """
    courant: Path | None = None
    debut = depart.strip().strip('"')
    if debut:
        # On ouvre sur le dossier indiqué, ou sur le premier de ses parents qui
        # existe encore : un chemin périmé ne doit pas mener à une liste vide.
        chemin = Path(debut)
        for candidat in (chemin, *chemin.parents):
            try:
                if candidat.is_dir():
                    courant = candidat
                    break
            except OSError:
                break

    with ui.dialog() as fenetre, ui.card().classes("w-[560px] max-w-full p-6 gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("folder_open").classes("text-xl").style("color:#1f6f8b")
            ui.label("Choisir le dossier").classes(
                "text-base font-medium text-slate-800"
            )
        champ = ui.input("Chemin du dossier").props("outlined dense").classes("w-full")
        liste = ui.column().classes(
            "w-full gap-0 h-72 overflow-auto border border-slate-200 rounded"
        )
        ui.label(
            "Cliquez pour entrer dans un dossier. Le chemin ci-dessus reste "
            "modifiable : tapez-le et appuyez sur Entrée pour vous y rendre — "
            "c'est la façon d'atteindre un partage réseau qui n'a pas de lettre "
            "de lecteur. Le dernier dossier sera créé s'il n'existe pas encore."
        ).classes("text-xs text-slate-500 leading-snug")
        with ui.row().classes("w-full justify-end gap-2 pt-1"):
            ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props(
                "flat no-caps"
            )
            ui.button(
                "Utiliser ce dossier",
                icon="check",
                on_click=lambda: fenetre.submit(champ.value),
            ).props("no-caps unelevated")

    def rang(cible: Path | None, libelle: str, icone: str) -> None:
        # Le lambda ne prend aucun paramètre : NiceGUI ne lui passe alors pas
        # l'événement, et « cible » est bien celui de cet appel-ci.
        with ui.row().classes(
            "w-full items-center gap-2 px-3 py-1.5 no-wrap cursor-pointer "
            "hover:bg-slate-100"
        ).on("click", lambda: aller(cible)):
            ui.icon(icone).classes("text-slate-400")
            ui.label(libelle).classes("text-sm text-slate-800 break-all")

    def aller(cible: Path | None) -> None:
        champ.value = str(cible) if cible is not None else ""
        liste.clear()
        with liste:
            if cible is None:
                for lecteur in _lecteurs():
                    rang(lecteur, str(lecteur), "storage")
                return
            parent = cible.parent if cible.parent != cible else None
            rang(
                parent,
                "Dossier parent" if parent is not None else "Ce poste",
                "arrow_upward",
            )
            try:
                enfants = _sous_dossiers(cible)
            except OSError as exc:
                ui.label(f"Dossier illisible : {exc}").classes(
                    "text-sm text-red-700 px-3 py-2"
                )
                return
            if not enfants:
                ui.label("Aucun sous-dossier.").classes(
                    "text-sm text-slate-500 px-3 py-2"
                )
            for enfant in enfants:
                rang(enfant, enfant.name, "folder")

    def saisir() -> None:
        """Se rend au chemin tapé : le seul chemin vers un partage sans lettre."""
        valeur = champ.value.strip().strip('"')
        aller(Path(valeur) if valeur else None)

    champ.on("keydown.enter", saisir)

    aller(courant)
    # Le dialogue est rangé par NiceGUI dans la mise en page du client, qui
    # disparaît avec elle. Le supprimer à la main échoue dès que le navigateur
    # s'est rechargé entre-temps : l'élément n'est alors plus là où on le
    # cherche.
    return await fenetre
