"""Administration : paramétrage de l'établissement et gestion des comptes."""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

from nicegui import ui

from .. import bdd, config, securite, services
from . import commun


@ui.page("/administration")
def page_administration() -> None:
    commun.appliquer_theme()
    compte = commun.exiger_connexion()
    if compte is None:
        return
    if not compte.est_admin:
        ui.navigate.to("/saisie")
        return

    commun.entete(compte, "administration")

    with commun.conteneur():
        _parametres(compte)
        _emplacement(compte)
        _etat_export()
        _utilisateurs(compte)
        _journal()
        commun.pied_de_page()


# --------------------------------------------------------------------------
# Paramètres de l'établissement
# --------------------------------------------------------------------------

def _parametres(compte: services.Compte) -> None:
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("apartment").classes("text-xl").style("color:#1f6f8b")
            ui.label("Paramètres de l'établissement").classes(
                "text-base font-medium text-slate-800"
            )
        commun.encart(
            "Ce programme fonctionne **pour un seul établissement**. Le numéro "
            "FINESS saisi ici est recopié en tête de chaque ligne du fichier "
            "transmis à l'ATIH : c'est le FINESS d'inscription ePMSI, sur "
            "9 chiffres.",
            "badge",
        )

        with ui.row().classes("w-full gap-3 items-start no-wrap"):
            nom = ui.input(
                "Nom de l'établissement (affichage seulement)",
                value=services.etablissement(),
            ).classes("flex-grow").props("outlined dense")
            finess = ui.input(
                "N° FINESS d'inscription ePMSI",
                value=services.finess(),
            ).classes("w-[280px]").props("outlined dense maxlength=9")

        def enregistrer() -> None:
            try:
                services.enregistrer_parametres(finess.value, nom.value, compte.login)
            except services.ErreurSaisie as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            ui.notify("Paramètres enregistrés.", type="positive")
            ui.navigate.to("/administration")

        with ui.row().classes("gap-2"):
            ui.button("Enregistrer", icon="save", on_click=enregistrer).props(
                "no-caps unelevated"
            )


def _relire() -> None:
    etat = services.charger_export(force=True)
    if etat.disponible:
        ui.notify(
            f"Export relu : {len(etat.base.patients)} patients.", type="positive"
        )
    else:
        ui.notify(etat.erreur, type="negative", multi_line=True)
    ui.navigate.to("/administration")


# --------------------------------------------------------------------------
# État de l'export
# --------------------------------------------------------------------------

def _etat_export() -> None:
    etat = services.charger_export()
    autres = services.exports_disponibles()[1:]
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("fact_check").classes("text-xl").style("color:#1f6f8b")
                ui.label("Export des séjours").classes(
                    "text-base font-medium text-slate-800"
                )
            ui.button(
                "Relire maintenant", icon="refresh", on_click=_relire
            ).props("flat no-caps dense")

        commun.encart(
            "L'export produit par le logiciel de gestion des patients est à "
            "déposer **dans le dossier de travail**, sous le nom qu'il porte : "
            "c'est le fichier `.csv` le "
            "plus récent qui fait foi. Il doit comporter les colonnes "
            "**IEP (n°)**, **Patient**, **Date de naissance**, **Fin de "
            "séjour** et **Début de séjour** ; le séparateur, tabulation ou "
            "point-virgule, est reconnu tout seul. Le fichier est relu au "
            "lancement, puis avant chaque contrôle s'il a changé entre-temps.",
            "table_view",
        )

        if not etat.disponible:
            with ui.row().classes(
                "w-full items-start gap-2 no-wrap bg-red-50 border "
                "border-red-200 rounded px-3 py-2"
            ):
                ui.icon("error_outline").classes("text-red-700")
                ui.label(etat.erreur).classes("text-sm text-red-900 leading-snug")
            return

        base = etat.base
        with ui.grid(columns=4).classes("w-full gap-x-8 gap-y-2"):
            infos = [
                ("Fichier", base.chemin.name),
                ("Horodatage", f"{base.horodatage_fichier:%d/%m/%Y %H:%M}"),
                ("Séparateur", base.separateur),
                ("Encodage", base.encodage),
                ("Colonne identifiant", base.colonne_identifiant),
                ("Patients distincts", str(len(base.patients))),
                ("Lignes lues", str(base.lignes_lues)),
                ("Lignes écartées", str(len(base.lignes_ignorees))),
            ]
            for etiquette, valeur in infos:
                with ui.column().classes("gap-0"):
                    ui.label(etiquette).classes("etiquette-champ")
                    ui.label(valeur).classes("text-sm text-slate-800 break-all")

        if autres:
            with ui.row().classes(
                "w-full items-start gap-2 no-wrap bg-amber-50 border "
                "border-amber-200 rounded px-3 py-2"
            ):
                ui.icon("filter_alt").classes("text-amber-800")
                ui.label(
                    f"Le dossier de travail contient {len(autres)} autre(s) "
                    f"fichier .csv, ignoré(s) : "
                    + ", ".join(fichier.name for fichier in autres[:5])
                    + (", …" if len(autres) > 5 else "")
                    + ". Seul le plus récent est utilisé ; retirez les anciens "
                    "pour éviter toute confusion."
                ).classes("text-sm text-amber-900 leading-snug")

        if base.colonne_identifiant != "IEP":
            with ui.row().classes(
                "w-full items-start gap-2 no-wrap bg-amber-50 border "
                "border-amber-200 rounded px-3 py-2"
            ):
                ui.icon("warning").classes("text-amber-800")
                ui.label(
                    "L'export fournit une colonne « IPP » et non « IEP ». Le "
                    "fichier ATIH doit contenir le numéro administratif de séjour "
                    "(IEP) : tant que l'export n'est pas corrigé, les lignes "
                    "produites porteront l'identifiant permanent du patient, ce "
                    "qui empêchera le rattachement au RPS."
                ).classes("text-sm text-amber-900 leading-snug")

        if base.perime:
            with ui.row().classes(
                "w-full items-start gap-2 no-wrap bg-amber-50 border "
                "border-amber-200 rounded px-3 py-2"
            ):
                ui.icon("schedule").classes("text-amber-800")
                ui.label(
                    f"Cet export date de plus de {config.EXPORT_PERIME_HEURES} h "
                    f"alors qu'il devrait être renouvelé toutes les "
                    f"{config.EXPORT_INTERVALLE_HEURES} h. Vérifiez que la tâche "
                    "d'export fonctionne toujours."
                ).classes("text-sm text-amber-900 leading-snug")

        if base.lignes_ignorees:
            with ui.expansion(
                f"{len(base.lignes_ignorees)} ligne(s) écartée(s) de l'export"
            ).classes("w-full"):
                ui.label(
                    "Ces lignes n'ont pas d'identifiant exploitable : les patients "
                    "concernés ne pourront pas être retrouvés à la saisie."
                ).classes("text-xs text-slate-500 pb-2")
                with ui.column().classes("gap-0 max-h-[220px] overflow-auto"):
                    for detail in base.lignes_ignorees[:200]:
                        ui.label(detail).classes("text-xs text-slate-600")
                if len(base.lignes_ignorees) > 200:
                    ui.label(
                        f"… et {len(base.lignes_ignorees) - 200} autres."
                    ).classes("text-xs text-slate-500")


# --------------------------------------------------------------------------
# Emplacement des données
# --------------------------------------------------------------------------

def _emplacement(compte: services.Compte) -> None:
    """Le dossier de travail : ce qu'il contient, et comment en changer.

    Sans cette carte, personne ne saurait quoi sauvegarder, ni quoi indiquer au
    service informatique le jour où quelque chose cloche.
    """
    dossier = config.dossier_donnees()
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("folder_open").classes("text-xl").style("color:#1f6f8b")
            ui.label("Dossier de travail").classes(
                "text-base font-medium text-slate-800"
            )
        commun.encart(
            "Tout le recueil tient dans ce dossier : la base, les fichiers déjà "
            "transmis à l'ATIH et l'export des séjours déposé par la DSI. "
            "**C'est lui qu'il faut sauvegarder, et lui seul.** Posé sur un "
            "disque réseau, il survit au remplacement du poste : il suffira de "
            "le désigner à nouveau depuis la nouvelle machine pour retrouver "
            "l'historique entier.",
            "folder_open",
        )
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            champ = ui.input("Chemin du dossier", value=str(dossier))
            champ.classes("grow").props("outlined dense")

            async def parcourir() -> None:
                choix = await commun.choisir_dossier(champ.value)
                if choix:
                    champ.value = choix

            ui.button("Parcourir", icon="folder_open", on_click=parcourir).props(
                "outline no-caps"
            )

        with ui.grid(columns=3).classes("w-full gap-x-8 gap-y-2"):
            contenu = [
                ("La base", config.NOM_BDD),
                ("Les fichiers transmis", f"{config.SOUS_DOSSIER_EXPORTS}/"),
                ("L'export des séjours", "le .csv le plus récent"),
            ]
            for etiquette, valeur in contenu:
                with ui.column().classes("gap-0"):
                    ui.label(etiquette).classes("etiquette-champ")
                    ui.label(valeur).classes("text-sm text-slate-800 break-all")

        ui.label(
            "Ce qui ne concerne que ce poste — sessions ouvertes, secret de "
            f"session et journal des erreurs ({config.NOM_JOURNAL_ERREURS}) — "
            f"reste dans {config.dossier_poste()}."
        ).classes("text-xs text-slate-500 leading-snug")

        with ui.row().classes("gap-2"):
            ui.button(
                "Changer de dossier",
                icon="drive_file_move",
                on_click=lambda: _changer_dossier(champ.value, dossier, compte),
            ).props("no-caps unelevated")
            ui.button(
                "Ouvrir le dossier",
                icon="folder_open",
                on_click=lambda: _ouvrir(dossier),
            ).props("flat no-caps")


def _changer_dossier(voulu: str, actuel: Path, compte: services.Compte) -> None:
    """Contrôle le nouveau dossier, puis dit franchement ce qui va se passer.

    Rien n'est déplacé automatiquement : un recueil ne se recopie pas dans le
    dos de celui qui en répond. On annonce ce qu'on trouve dans le dossier
    visé, et l'administrateur décide.
    """
    try:
        cible = services.controler_dossier_travail(voulu)
    except services.ErreurSaisie as exc:
        ui.notify(str(exc), type="negative", multi_line=True)
        return
    if cible == actuel:
        ui.notify("C'est déjà le dossier utilisé.", type="warning")
        return

    with ui.dialog() as boite, ui.card().classes("w-[560px] p-6 gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("drive_file_move").classes("text-xl").style("color:#1f6f8b")
            ui.label("Changer de dossier de travail").classes(
                "text-base font-medium text-slate-800"
            )
        ui.label(str(cible)).classes(
            "text-sm font-mono bg-slate-100 rounded px-3 py-2 w-full break-all"
        )
        if services.base_existante(cible):
            commun.encart(
                f"Ce dossier contient déjà une base **{config.NOM_BDD}**. C'est "
                "elle qui sera utilisée au prochain lancement, avec les comptes "
                "et les transports qu'elle contient.",
                "history",
            )
        else:
            commun.encart(
                "Ce dossier ne contient aucune base : TransComp en créera une "
                "neuve et redemandera la création d'un compte administrateur.\n\n"
                "**Les données actuelles ne suivent pas.** Elles restent dans "
                f"`{actuel}` : copiez-en le contenu dans le nouveau dossier "
                "avant de relancer si vous voulez les conserver.",
                "warning",
            )
        ui.label(
            "Le changement prend effet au prochain lancement : le programme va "
            "s'arrêter, à vous de le relancer."
        ).classes("text-sm text-slate-600 leading-snug")
        with ui.row().classes("w-full justify-end gap-2 pt-1"):
            ui.button("Annuler", on_click=boite.close).props("flat no-caps")
            ui.button(
                "Enregistrer et quitter",
                icon="power_settings_new",
                on_click=lambda: _appliquer_dossier(cible, compte),
            ).props("no-caps unelevated color=negative")
    boite.open()


def _appliquer_dossier(cible: Path, compte: services.Compte) -> None:
    # Journaliser d'abord : la trace doit rester dans la base que l'on quitte,
    # puisque c'est elle qui porte l'historique jusqu'à cet instant.
    bdd.journaliser(
        "emplacement", f"Dossier de travail changé pour {cible}.", compte.login
    )
    config.definir_emplacement(cible)
    ui.navigate.to("/arret")


def _ouvrir(dossier) -> None:
    """Ouvre l'explorateur Windows sur le dossier des données.

    Le serveur tourne sur le poste de celui qui regarde la page : ouvrir une
    fenêtre depuis le code côté serveur revient bien à l'ouvrir devant lui.
    """
    try:
        os.startfile(dossier)  # Windows uniquement
    except (OSError, AttributeError) as exc:
        ui.notify(f"Impossible d'ouvrir le dossier : {exc}", type="negative")


# --------------------------------------------------------------------------
# Comptes utilisateurs
# --------------------------------------------------------------------------

def _utilisateurs(compte: services.Compte) -> None:
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("group").classes("text-xl").style("color:#1f6f8b")
            ui.label("Comptes utilisateurs").classes(
                "text-base font-medium text-slate-800"
            )
        commun.encart(
            f"Un compte créé ici reçoit le mot de passe par défaut "
            f"**{config.MDP_PAR_DEFAUT}**. L'utilisateur devra obligatoirement le "
            f"changer à sa première connexion. Règle : {securite.description_politique()}",
            "key",
        )

        with ui.row().classes("w-full gap-3 items-center no-wrap"):
            nouveau = ui.input(
                "Identifiant du nouvel utilisateur"
            ).classes("w-[320px]").props("outlined dense")
            admin = ui.checkbox("Administrateur")

            def creer() -> None:
                try:
                    mdp = services.creer_utilisateur(
                        nouveau.value, par=compte.login, admin=admin.value
                    )
                except services.ErreurAuthentification as exc:
                    ui.notify(str(exc), type="negative", multi_line=True)
                    return
                ui.notify(
                    f"Compte « {securite.nettoyer_login(nouveau.value)} » créé avec "
                    f"le mot de passe {mdp}.",
                    type="positive",
                    multi_line=True,
                    close_button="OK",
                )
                ui.navigate.to("/administration")

            ui.button("Ajouter", icon="person_add", on_click=creer).props(
                "no-caps unelevated"
            )

        ui.separator()

        for utilisateur in bdd.lister_utilisateurs():
            _ligne_utilisateur(utilisateur, compte)


def _ligne_utilisateur(utilisateur, compte: services.Compte) -> None:
    actif = bool(utilisateur["actif"])
    login = utilisateur["login"]
    with ui.row().classes(
        "w-full items-center justify-between gap-3 no-wrap border-b "
        "border-slate-100 py-2"
    ):
        with ui.column().classes("gap-0"):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.label(login).classes(
                    "text-sm font-medium "
                    + ("text-slate-800" if actif else "text-slate-400 line-through")
                )
                if utilisateur["est_admin"]:
                    ui.badge("admin").props("color=primary outline").classes("text-xs")
                if utilisateur["doit_changer_mdp"]:
                    ui.badge("mot de passe à changer").props(
                        "color=orange outline"
                    ).classes("text-xs")
                if not actif:
                    ui.badge("désactivé").props("color=grey outline").classes("text-xs")
            derniere = utilisateur["derniere_connexion"]
            moment = (
                dt.datetime.fromisoformat(derniere).strftime("%d/%m/%Y à %H:%M")
                if derniere
                else "jamais connecté"
            )
            ui.label(
                f"créé le "
                f"{dt.datetime.fromisoformat(utilisateur['cree_le']):%d/%m/%Y} — "
                f"dernière connexion : {moment}"
            ).classes("text-xs text-slate-500")

        with ui.row().classes("items-center gap-1 no-wrap"):
            ui.button(
                "Réinitialiser le mot de passe",
                icon="lock_reset",
                on_click=lambda l=login: _reinitialiser(l, compte),
            ).props("flat no-caps dense")
            if login != compte.login:
                ui.button(
                    "Réactiver" if not actif else "Désactiver",
                    icon="person_off" if actif else "person",
                    on_click=lambda l=login, a=actif: _basculer(l, not a, compte),
                ).props("flat no-caps dense" + ("" if actif else " color=positive"))


def _reinitialiser(login: str, compte: services.Compte) -> None:
    try:
        mdp = services.reinitialiser_mot_de_passe(login, par=compte.login)
    except services.ErreurAuthentification as exc:
        ui.notify(str(exc), type="negative")
        return
    ui.notify(
        f"Mot de passe de « {login} » réinitialisé à {mdp}. "
        "Il devra le changer à sa prochaine connexion.",
        type="positive",
        multi_line=True,
        close_button="OK",
    )
    ui.navigate.to("/administration")


def _basculer(login: str, actif: bool, compte: services.Compte) -> None:
    try:
        services.definir_actif(login, actif, par=compte.login)
    except services.ErreurAuthentification as exc:
        ui.notify(str(exc), type="negative", multi_line=True)
        return
    ui.notify(
        f"Compte « {login} » {'réactivé' if actif else 'désactivé'}.", type="positive"
    )
    ui.navigate.to("/administration")


# --------------------------------------------------------------------------
# Journal
# --------------------------------------------------------------------------

def _journal() -> None:
    with ui.card().classes("w-full gap-2"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon("history").classes("text-xl").style("color:#1f6f8b")
            ui.label("Journal d'activité").classes(
                "text-base font-medium text-slate-800"
            )
        ui.label(
            "Trace des connexions, saisies, suppressions et générations de "
            "fichiers. Conservé dans la base du programme."
        ).classes("text-xs text-slate-500")

        colonnes = [
            {"name": "quand", "label": "Quand", "field": "quand", "align": "left"},
            {"name": "qui", "label": "Qui", "field": "qui", "align": "left"},
            {"name": "action", "label": "Action", "field": "action", "align": "left"},
            {"name": "detail", "label": "Détail", "field": "detail", "align": "left"},
        ]
        rangs = [
            {
                "id": r["id"],
                "quand": dt.datetime.fromisoformat(r["horodatage"]).strftime(
                    "%d/%m/%Y %H:%M:%S"
                ),
                "qui": r["login"] or "—",
                "action": r["action"].replace("_", " "),
                "detail": r["detail"] or "",
            }
            for r in bdd.dernieres_entrees_journal(200)
        ]
        ui.table(
            columns=colonnes, rows=rangs, row_key="id", pagination=15
        ).classes("w-full")
