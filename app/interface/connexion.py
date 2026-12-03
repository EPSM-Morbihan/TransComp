"""Première configuration, connexion et changement de mot de passe."""
from __future__ import annotations

from nicegui import ui

from .. import bdd, config, securite, services
from . import commun


def _cadre(titre: str, sous_titre: str):
    """Carte centrée utilisée par les trois écrans d'authentification."""
    with ui.column().classes("w-full h-screen items-center justify-center bg-slate-100"):
        with ui.card().classes("w-[460px] p-8 gap-4 shadow-md"):
            with ui.row().classes("items-center gap-3 no-wrap"):
                ui.icon(config.APP_ICONE).classes("text-3xl").style("color:#1f6f8b")
                with ui.column().classes("gap-0"):
                    ui.label(titre).classes("text-lg font-semibold text-slate-800")
                    ui.label(sous_titre).classes("text-xs text-slate-500")
            ui.separator()
            conteneur = ui.column().classes("w-full gap-3")
    return conteneur


# --------------------------------------------------------------------------
# /connexion
# --------------------------------------------------------------------------

@ui.page("/connexion")
def page_connexion() -> None:
    commun.appliquer_theme()
    probleme = services.probleme_demarrage()
    if probleme:
        _choix_emplacement(probleme)
        return
    reprise = services.reprise_en_attente()
    if bdd.premier_lancement():
        _premiere_utilisation()
    else:
        _formulaire_connexion(reprise)


# --------------------------------------------------------------------------
# Choix du dossier de travail
# --------------------------------------------------------------------------

def _choix_emplacement(probleme: str) -> None:
    """Écran du tout premier lancement : où ranger le recueil.

    Il réapparaît tel quel le jour où le dossier ne répond plus — partage
    déconnecté, lettre de lecteur disparue. C'est le seul écran accessible sans
    compte, et il ne peut pas en être autrement : sans base, il n'y a personne
    à authentifier. Cela ne découvre rien, puisque la même modification se fait
    dans un fichier texte du profil Windows de celui qui est devant la machine.
    """
    deja_choisi = config.emplacement_choisi()
    cadre = _cadre("Dossier de travail", f"{config.APP_NOM} — où ranger les données")
    with cadre:
        if deja_choisi is not None:
            with ui.row().classes(
                "w-full items-start gap-2 no-wrap bg-red-50 border "
                "border-red-200 rounded px-3 py-2"
            ):
                ui.icon("error_outline").classes("text-red-700")
                ui.label(probleme).classes("text-sm text-red-900 leading-snug")

        commun.encart(
            "Désignez **un seul dossier**. Le programme y rangera sa base et "
            "les fichiers transmis à l'ATIH, et c'est là que devra être déposé "
            "l'export des séjours produit par le logiciel de gestion des "
            "patients.\n\n"
            "**Si ce poste peut être remplacé un jour**, choisissez un dossier "
            "sur un disque réseau sauvegardé : le recueil survivra à la "
            "machine, et il suffira de le redésigner depuis le nouveau poste "
            "pour retrouver tout l'historique.",
            "folder_open",
        )

        # Champ vide au premier lancement, délibérément. Un chemin déjà
        # inscrit est un chemin qu'on valide sans le lire, et le seul que le
        # programme sache deviner est un dossier du poste — précisément ce que
        # l'encart ci-dessus déconseille. Le champ n'est prérempli que pour
        # réparer un dossier devenu injoignable : ce qu'on veut voir alors,
        # c'est justement le chemin qui ne répond plus.
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            champ = ui.input(
                "Chemin du dossier",
                value=str(deja_choisi) if deja_choisi is not None else "",
                placeholder=r"\\serveur\partage\TransComp",
            )
            champ.classes("grow").props("outlined dense autofocus")

            async def parcourir() -> None:
                choix = await commun.choisir_dossier(champ.value)
                if choix:
                    champ.value = choix

            ui.button("Parcourir", icon="folder_open", on_click=parcourir).props(
                "outline no-caps"
            )
        ui.label(
            "Chemin complet, depuis le nom du serveur ou la lettre de lecteur. "
            "Le dossier est créé s'il n'existe pas encore, mais son dossier "
            "parent doit exister."
        ).classes("text-xs text-slate-500 leading-snug")

        def valider() -> None:
            try:
                dossier = services.controler_dossier_travail(champ.value)
            except services.ErreurSaisie as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            # Relevé avant d'ouvrir la base : après, elle existe forcément.
            deja_servi = services.base_existante(dossier)
            services.definir_dossier_travail(str(dossier))
            echec = services.demarrer()
            if echec:
                ui.notify(echec, type="negative", multi_line=True)
                return
            if deja_servi:
                services.noter_reprise()
                bdd.journaliser("reprise", f"Recueil repris dans {dossier}.")
            else:
                bdd.journaliser("emplacement", f"Dossier de travail : {dossier}.")
            ui.navigate.to("/connexion")

        ui.button("Utiliser ce dossier", icon="check", on_click=valider) \
            .classes("w-full").props("no-caps unelevated")
        champ.on("keydown.enter", valider)


def _premiere_utilisation() -> None:
    cadre = _cadre(
        "Première utilisation",
        f"{config.APP_NOM} — création du compte administrateur",
    )
    with cadre:
        commun.encart(
            "Le dossier de travail est en place : **le compte que vous créez "
            "ici sera l'administrateur**. Il pourra ensuite ajouter les autres "
            "utilisateurs et renseigner le numéro FINESS de l'établissement.",
            "flag",
        )
        login = ui.input("Identifiant").classes("w-full")
        login.props("outlined dense autofocus")
        mdp = ui.input("Mot de passe", password=True, password_toggle_button=True)
        mdp.classes("w-full").props("outlined dense")
        confirmation = ui.input(
            "Confirmation du mot de passe", password=True, password_toggle_button=True
        ).classes("w-full").props("outlined dense")

        regles = ui.column().classes("w-full gap-1")

        def rafraichir_regles() -> None:
            regles.clear()
            valeur = mdp.value or ""
            controles = [
                (f"{config.MDP_LONGUEUR_MIN} caractères minimum",
                 len(valeur) >= config.MDP_LONGUEUR_MIN),
                ("au moins une majuscule", any(c.isupper() for c in valeur)),
                ("au moins un caractère spécial",
                 any(c in securite.CARACTERES_SPECIAUX for c in valeur)),
            ]
            with regles:
                for libelle, satisfait in controles:
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        ui.icon(
                            "check_circle" if satisfait else "radio_button_unchecked"
                        ).classes(
                            "text-sm " + ("text-emerald-600" if satisfait else "text-slate-400")
                        )
                        ui.label(libelle).classes(
                            "text-xs " + ("text-emerald-700" if satisfait else "text-slate-500")
                        )

        mdp.on_value_change(rafraichir_regles)
        rafraichir_regles()

        def creer() -> None:
            if (mdp.value or "") != (confirmation.value or ""):
                ui.notify("Les deux mots de passe ne sont pas identiques.", type="negative")
                return
            try:
                compte = services.creer_administrateur_initial(login.value, mdp.value)
            except services.ErreurAuthentification as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            commun.ouvrir_session(compte)
            ui.notify(
                f"Compte administrateur « {compte.login} » créé.", type="positive"
            )
            ui.navigate.to("/administration")

        ui.button("Créer le compte administrateur", icon="person_add", on_click=creer) \
            .classes("w-full").props("no-caps unelevated")
        confirmation.on("keydown.enter", creer)


def _encart_reprise(reprise: services.Reprise) -> None:
    """Annonce ce qui a été retrouvé dans le dossier de travail.

    Le message n'apparaît qu'une fois, au retour de l'écran qui a désigné le
    dossier. C'est le moment où l'utilisateur se demande si son historique a
    survécu — poste remplacé, programme réinstallé — et la seule réponse qui
    vaille est un décompte.
    """
    morceaux = [f"**{reprise.comptes} compte(s)**"]
    if reprise.transports:
        periode = ""
        if reprise.debut and reprise.fin:
            periode = f" du {reprise.debut:%d/%m/%Y} au {reprise.fin:%d/%m/%Y}"
        morceaux.append(f"**{reprise.transports} transport(s)**{periode}")
    if reprise.generations:
        morceaux.append(f"**{reprise.generations} fichier(s) déjà généré(s)**")
    etablissement = reprise.etablissement or "établissement non nommé"
    finess = reprise.finess or "non renseigné"
    commun.encart(
        "**Données reprises.** Ce dossier de travail contenait déjà un "
        f"recueil : {', '.join(morceaux)}. Le paramétrage suit également "
        f"({etablissement}, FINESS {finess}). Connectez-vous avec vos "
        "identifiants habituels.",
        "history",
    )


def _formulaire_connexion(reprise: services.Reprise | None = None) -> None:
    cadre = _cadre(config.APP_NOM, "Saisie des transports — identification")
    with cadre:
        if reprise is not None:
            _encart_reprise(reprise)
        login = ui.input("Identifiant").classes("w-full").props("outlined dense autofocus")
        mdp = ui.input("Mot de passe", password=True, password_toggle_button=True) \
            .classes("w-full").props("outlined dense")

        def connecter() -> None:
            try:
                compte = services.authentifier(login.value, mdp.value)
            except services.ErreurAuthentification as exc:
                ui.notify(str(exc), type="negative")
                mdp.value = ""
                return
            commun.ouvrir_session(compte)
            if compte.doit_changer_mdp:
                ui.navigate.to("/mot-de-passe")
            else:
                ui.navigate.to("/saisie")

        ui.button("Se connecter", icon="login", on_click=connecter) \
            .classes("w-full").props("no-caps unelevated")
        mdp.on("keydown.enter", connecter)
        login.on("keydown.enter", connecter)


# --------------------------------------------------------------------------
# /mot-de-passe
# --------------------------------------------------------------------------

@ui.page("/mot-de-passe")
def page_mot_de_passe() -> None:
    commun.appliquer_theme()
    compte = commun.compte_courant()
    if compte is None:
        ui.navigate.to("/connexion")
        return

    impose = compte.doit_changer_mdp
    cadre = _cadre(
        "Changement de mot de passe",
        f"Compte « {compte.login} »",
    )
    with cadre:
        if impose:
            commun.encart(
                "Vous vous connectez pour la première fois avec le mot de passe "
                "par défaut. **Vous devez choisir votre propre mot de passe** avant "
                "d'accéder au programme.",
                "lock_reset",
            )
        ancien = ui.input(
            "Mot de passe actuel", password=True, password_toggle_button=True
        ).classes("w-full").props("outlined dense autofocus")
        nouveau = ui.input(
            "Nouveau mot de passe", password=True, password_toggle_button=True
        ).classes("w-full").props("outlined dense")
        confirmation = ui.input(
            "Confirmation", password=True, password_toggle_button=True
        ).classes("w-full").props("outlined dense")

        regles = ui.column().classes("w-full gap-1")

        def rafraichir() -> None:
            regles.clear()
            valeur = nouveau.value or ""
            controles = [
                (f"{config.MDP_LONGUEUR_MIN} caractères minimum",
                 len(valeur) >= config.MDP_LONGUEUR_MIN),
                ("au moins une majuscule", any(c.isupper() for c in valeur)),
                ("au moins un caractère spécial",
                 any(c in securite.CARACTERES_SPECIAUX for c in valeur)),
                ("différent du mot de passe par défaut",
                 bool(valeur) and valeur != config.MDP_PAR_DEFAUT),
            ]
            with regles:
                for libelle, satisfait in controles:
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        ui.icon(
                            "check_circle" if satisfait else "radio_button_unchecked"
                        ).classes(
                            "text-sm " + ("text-emerald-600" if satisfait else "text-slate-400")
                        )
                        ui.label(libelle).classes(
                            "text-xs " + ("text-emerald-700" if satisfait else "text-slate-500")
                        )

        nouveau.on_value_change(rafraichir)
        rafraichir()

        def valider() -> None:
            try:
                services.changer_mot_de_passe(
                    compte.login, ancien.value, nouveau.value, confirmation.value
                )
            except services.ErreurAuthentification as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            commun.marquer_mdp_change()
            ui.notify("Mot de passe modifié.", type="positive")
            ui.navigate.to("/saisie")

        with ui.row().classes("w-full gap-2 no-wrap"):
            ui.button("Enregistrer", icon="check", on_click=valider) \
                .classes("flex-grow").props("no-caps unelevated")
            if not impose:
                ui.button("Annuler", on_click=lambda: ui.navigate.to("/saisie")) \
                    .props("flat no-caps")
        confirmation.on("keydown.enter", valider)


# --------------------------------------------------------------------------
# /arret
# --------------------------------------------------------------------------

@ui.page("/arret")
def page_arret() -> None:
    commun.appliquer_theme()
    if commun.compte_courant() is None:
        ui.navigate.to("/connexion")
        return
    cadre = _cadre(f"{config.APP_NOM} est arrêté", "Vous pouvez fermer cet onglet")
    with cadre:
        commun.encart(
            "Le serveur vient de s'arrêter et vos données sont enregistrées. "
            "Pour revenir, relancez le programme depuis son raccourci.",
            "power_settings_new",
        )
    # La page doit être arrivée au navigateur avant que l'on coupe le serveur :
    # la minuterie ne démarre qu'une fois le client connecté.
    ui.timer(1.0, commun.arreter_serveur, once=True)
