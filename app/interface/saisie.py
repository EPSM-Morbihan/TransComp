"""Page de saisie d'un transport, en quatre étapes guidées.

Le principe : à chaque modification, l'ensemble de la saisie est repassé dans
services.controler_saisie(). Le panneau de droite affiche soit la première
chose à corriger, soit le récapitulatif complet avec la ligne qui sera écrite
dans le fichier ATIH. L'utilisateur voit donc en permanence ce que le
programme a compris de sa saisie.
"""
from __future__ import annotations

import datetime as dt

from nicegui import ui

from .. import atih, sejours, services
from . import commun

MODE_NOM = "nom"
MODE_SEJOUR = "numero_sejour"

OUI = "oui"
NON = "non"

# La question posée pour la distance dépend du motif du déplacement : c'est
# elle qui rend la saisie évidente pour l'utilisateur.
QUESTIONS_DISTANCE = {
    "ST1": "À quelle distance se situe l'établissement qui accueille le patient ?",
    "ST2": "À quelle distance se situe le lieu de la consultation ou de l'acte ?",
    "ST3": "À quelle distance se situe le domicile du patient ?",
}

EXPLICATIONS_FORFAIT = {
    "ST1": (
        "Un transfert est un **trajet simple** : la distance n'est comptée "
        "qu'une fois. Indiquez à l'étape 1 la date à laquelle le patient a été "
        "transporté."
    ),
    "ST2": (
        "Un acte ou une consultation externe est **forcément un aller-retour** : "
        "la distance est comptée deux fois, sans question supplémentaire."
    ),
    "ST3": (
        "Seuls comptent les trajets où le patient était **dans le véhicule** : "
        "aller et retour assurés par le service → distance × 2 ; un seul des "
        "deux → distance × 1 ; aucun des deux → il n'y a rien à déclarer. "
        "Indiquez à l'étape 1 la date du transport aller ; si seul le retour a "
        "été assuré, indiquez la date de ce retour."
    ),
}


@ui.page("/saisie")
def page_saisie() -> None:
    compte = commun.exiger_connexion()
    if compte is None:
        return
    commun.appliquer_theme()
    commun.entete(compte, "saisie")

    # État de la saisie en cours
    etat: dict = {
        "patient": None,
        "forfait": None,
        "trajets": "",             # déduit du forfait et des réponses ci-dessous
        "aller_transporte": None,  # ST3 : None tant que la question est sans réponse
        "retour_transporte": None,
        "mode": MODE_NOM,
        "distance": "",
        "note": "",
        "resultats": [],
    }

    with commun.conteneur():
        commun.bandeau_export()

        if not services.configuration_complete():
            with ui.card().classes("w-full bg-amber-50 border border-amber-200"):
                with ui.row().classes("items-center gap-3 no-wrap"):
                    ui.icon("settings").classes("text-2xl text-amber-800")
                    with ui.column().classes("gap-0"):
                        ui.label("Le programme n'est pas encore paramétré").classes(
                            "font-medium text-amber-900"
                        )
                        ui.label(
                            "Un administrateur doit renseigner le numéro FINESS "
                            "d'inscription ePMSI avant toute saisie."
                        ).classes("text-sm text-amber-800")
            commun.pied_de_page()
            return

        with ui.row().classes("w-full gap-4 items-start no-wrap"):
            colonne_gauche = ui.column().classes("flex-grow gap-4 min-w-[560px]")
            colonne_droite = ui.column().classes(
                "w-[400px] flex-none gap-3 colonne-recap"
            )

        # ------------------------------------------------------------------
        # Panneau de droite : récapitulatif permanent
        # ------------------------------------------------------------------
        @ui.refreshable
        def recapitulatif() -> None:
            try:
                apercu = services.controler_saisie(
                    numero_sejour=etat["patient"].numero_sejour if etat["patient"] else "",
                    date_transport=commun.lire_date(champ_date.value),
                    code_forfait=etat["forfait"] or "",
                    trajets=etat["trajets"] or "",
                    distance_simple=etat["distance"],
                )
            except services.ErreurSaisie as exc:
                _recap_incomplet(str(exc))
                return
            _recap_complet(apercu)

        def _recap_incomplet(message: str) -> None:
            with ui.card().classes("w-full gap-2"):
                ui.label("Récapitulatif").classes(
                    "text-sm font-semibold text-slate-700 uppercase tracking-wide"
                )
                ui.separator()
                with ui.row().classes("items-start gap-2 no-wrap pt-1"):
                    ui.icon("pending").classes("text-slate-400 mt-0.5")
                    ui.label(message).classes("text-sm text-slate-600 leading-snug")
                ui.button("Enregistrer le transport", icon="save") \
                    .classes("w-full mt-2").props("no-caps unelevated disable")

        def _recap_complet(apercu: services.Apercu) -> None:
            with ui.card().classes("w-full gap-2"):
                ui.label("Récapitulatif").classes(
                    "text-sm font-semibold text-slate-700 uppercase tracking-wide"
                )
                ui.separator()

                def ligne(etiquette: str, valeur: str) -> None:
                    with ui.column().classes("gap-0 w-full"):
                        ui.label(etiquette).classes("etiquette-champ")
                        ui.label(valeur).classes("text-sm text-slate-800 leading-snug")

                ligne("Patient", apercu.patient.nom_complet)
                ligne("N° administratif de séjour", apercu.patient.numero_sejour)
                ligne(
                    "Date du transport",
                    commun.date_en_toutes_lettres(apercu.date_transport),
                )
                forfait = atih.FORFAITS[apercu.code_forfait]
                ligne(
                    "Type de transport",
                    f"{apercu.code_forfait} — {forfait.titre}",
                )
                ligne(
                    "Trajets",
                    f"{services.LIBELLES_TRAJETS[apercu.trajets]} "
                    f"({commun.nombre_fr(apercu.distance_simple)} km × "
                    f"{services.NB_TRAJETS[apercu.trajets]})",
                )
                ligne(
                    "Distance retenue",
                    f"{commun.nombre_fr(apercu.km_total)} km → classe "
                    f"{apercu.classe.code} ({apercu.classe.libelle})",
                )

                ui.separator()
                ui.label("Ligne qui sera écrite dans le fichier").classes(
                    "etiquette-champ"
                )
                commun.ligne_atih_coloree(apercu.ligne_atih, compacte=True)
                ui.label(
                    f"{len(apercu.ligne_atih)} caractères — les points représentent "
                    "les espaces."
                ).classes("text-[11px] text-slate-400")

                if apercu.doublons:
                    with ui.row().classes(
                        "w-full items-start gap-2 no-wrap bg-amber-50 "
                        "border border-amber-200 rounded px-2 py-1.5"
                    ):
                        ui.icon("content_copy").classes("text-amber-800 text-sm mt-0.5")
                        ui.label(
                            f"{len(apercu.doublons)} transport(s) déjà saisi(s) pour "
                            "ce patient, ce jour-là et ce même forfait."
                        ).classes("text-xs text-amber-900 leading-snug")

                ui.button(
                    "Enregistrer le transport",
                    icon="save",
                    on_click=lambda: _enregistrer(apercu),
                ).classes("w-full mt-2").props("no-caps unelevated color=positive")

        def _enregistrer(apercu: services.Apercu) -> None:
            if apercu.doublons:
                _confirmer_doublon(apercu)
            else:
                _valider(apercu)

        def _confirmer_doublon(apercu: services.Apercu) -> None:
            with ui.dialog() as boite, ui.card().classes("gap-3 w-[520px]"):
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("warning").classes("text-amber-700 text-2xl")
                    ui.label("Transport déjà saisi ?").classes(
                        "text-base font-medium"
                    )
                ui.label(
                    f"{len(apercu.doublons)} transport(s) sont déjà enregistrés pour "
                    f"{apercu.patient.nom_complet} le "
                    f"{apercu.date_transport:%d/%m/%Y} en {apercu.code_forfait} :"
                ).classes("text-sm text-slate-700")
                for doublon in apercu.doublons:
                    ui.label(
                        f"• {commun.nombre_fr(doublon['km_total'])} km — classe "
                        f"{doublon['classe_distance']} — saisi par "
                        f"{doublon['cree_par']}"
                    ).classes("text-sm text-slate-600 pl-2")
                ui.label(
                    "Deux transports identiques le même jour sont possibles "
                    "(deux consultations par exemple), mais vérifiez qu'il ne "
                    "s'agit pas d'une double saisie."
                ).classes("text-xs text-slate-500")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Annuler", on_click=boite.close).props("flat no-caps")
                    ui.button(
                        "Enregistrer quand même",
                        on_click=lambda: (boite.close(), _valider(apercu)),
                    ).props("no-caps unelevated color=primary")
            boite.open()

        def _valider(apercu: services.Apercu) -> None:
            try:
                services.enregistrer(
                    apercu, par=compte.login, commentaire=etat["note"]
                )
            except Exception as exc:  # noqa: BLE001
                ui.notify(f"Enregistrement impossible : {exc}", type="negative")
                return
            ui.notify(
                f"Transport enregistré : {apercu.patient.nom_complet}, "
                f"{apercu.date_transport:%d/%m/%Y}, {apercu.code_forfait}, "
                f"classe {apercu.classe.code}.",
                type="positive",
                multi_line=True,
            )
            _reinitialiser()

        def _reinitialiser() -> None:
            """Prépare la saisie suivante en gardant la date (saisies en série)."""
            etat["patient"] = None
            etat["forfait"] = None
            etat["trajets"] = ""
            etat["aller_transporte"] = None
            etat["retour_transporte"] = None
            etat["distance"] = ""
            etat["note"] = ""
            etat["resultats"] = []
            champ_nom.value = ""
            champ_prenom.value = ""
            champ_ddn.value = ""
            champ_sejour.value = ""
            resultats.refresh()
            carte_patient.refresh()
            cartes_forfaits.refresh()
            bloc_distance.refresh()
            recapitulatif.refresh()

        # ------------------------------------------------------------------
        # Étape 1 — date
        # ------------------------------------------------------------------
        with colonne_gauche:
            with commun.etape(
                1, "Date du transport", "Jour où le patient a effectivement été transporté"
            ):
                with ui.row().classes("items-start gap-4 w-full"):
                    champ_date = ui.date_input(
                        "Date", value=dt.date.today().isoformat()
                    ).classes("w-[220px]").props("outlined dense")
                    echo_date = ui.label(
                        commun.date_en_toutes_lettres(dt.date.today())
                    ).classes("text-sm text-slate-600 pt-3")

                def _sur_date() -> None:
                    jour = commun.lire_date(champ_date.value)
                    if jour is None:
                        echo_date.set_text("date non reconnue")
                        echo_date.classes(replace="text-sm text-red-700 pt-3")
                    else:
                        echo_date.set_text(commun.date_en_toutes_lettres(jour))
                        echo_date.classes(replace="text-sm text-slate-600 pt-3")
                    # La recherche ne ramène que les séjours en cours à la date
                    # du transport : changer cette date périme ses résultats.
                    etat["resultats"] = []
                    resultats.refresh()
                    carte_patient.refresh()
                    recapitulatif.refresh()

                champ_date.on_value_change(_sur_date)

            # --------------------------------------------------------------
            # Étape 2 — patient
            # --------------------------------------------------------------
            with commun.etape(
                2,
                "Patient transporté",
                "Le séjour doit être en cours à la date du transport",
            ):
                commun.encart(
                    "Le programme vérifie l'identité dans l'export des séjours. "
                    "**Un transport ne peut être enregistré que si le patient était "
                    "hospitalisé le jour indiqué.** La recherche ne propose donc que "
                    "les séjours en cours à cette date. Accents et majuscules n'ont "
                    "pas d'importance : la recherche les ignore.",
                )

                bascule = ui.toggle(
                    {MODE_NOM: "Par nom et date de naissance", MODE_SEJOUR: "Par n° de séjour"},
                    value=MODE_NOM,
                ).props("no-caps dense unelevated")

                zone_nom = ui.column().classes("w-full gap-2")
                zone_sejour = ui.column().classes("w-full gap-2")

                with zone_nom:
                    with ui.row().classes("w-full gap-3 items-start no-wrap"):
                        champ_nom = ui.input("Nom").classes("flex-grow").props(
                            "outlined dense"
                        )
                        champ_prenom = ui.input("Prénom").classes("flex-grow").props(
                            "outlined dense"
                        )
                        champ_ddn = ui.date_input("Date de naissance").classes(
                            "w-[200px]"
                        ).props("outlined dense")
                    with ui.row().classes("gap-2"):
                        ui.button(
                            "Rechercher", icon="search", on_click=lambda: _rechercher()
                        ).props("no-caps unelevated dense")
                        ui.label(
                            "La date de naissance est facultative mais évite les "
                            "homonymes."
                        ).classes("text-xs text-slate-500 self-center")

                with zone_sejour:
                    with ui.row().classes("w-full gap-3 items-start no-wrap"):
                        champ_sejour = ui.input(
                            "N° de séjour"
                        ).classes("w-[300px]").props("outlined dense")
                        ui.button(
                            "Vérifier", icon="search", on_click=lambda: _chercher_sejour()
                        ).props("no-caps unelevated dense").classes("mt-1")

                zone_sejour.set_visibility(False)

                def _basculer() -> None:
                    etat["mode"] = bascule.value
                    zone_nom.set_visibility(bascule.value == MODE_NOM)
                    zone_sejour.set_visibility(bascule.value == MODE_SEJOUR)
                    etat["patient"] = None
                    # La liste provient de l'autre mode de recherche : la garder
                    # afficherait des résultats sans rapport avec le champ visible.
                    etat["resultats"] = []
                    resultats.refresh()
                    carte_patient.refresh()
                    recapitulatif.refresh()

                bascule.on_value_change(_basculer)

                etat["resultats"] = []

                @ui.refreshable
                def resultats() -> None:
                    liste = etat.get("resultats") or []
                    if not liste or etat["patient"] is not None:
                        return
                    ui.label(
                        f"{len(liste)} séjour(s) en cours — sélectionnez le bon "
                        "dossier :"
                    ).classes("text-sm text-slate-600")
                    with ui.column().classes("w-full gap-1 max-h-[260px] overflow-auto"):
                        for patient in liste[:40]:
                            _carte_resultat(patient)
                    if len(liste) > 40:
                        ui.label(
                            f"… et {len(liste) - 40} autres. Précisez la recherche."
                        ).classes("text-xs text-slate-500")

                def _carte_resultat(patient: sejours.Patient) -> None:
                    # Tout ce qui est listé est un séjour en cours à la date du
                    # transport : la recherche ne ramène plus que ceux-là.
                    jour = commun.lire_date(champ_date.value)
                    sejour = patient.sejour_couvrant(jour) if jour else None
                    with ui.row().classes(
                        "w-full items-center justify-between gap-2 no-wrap "
                        "border border-emerald-200 bg-emerald-50 rounded px-3 py-2"
                    ):
                        with ui.column().classes("gap-0"):
                            ui.label(patient.nom_complet).classes(
                                "text-sm font-medium text-slate-800"
                            )
                            naissance = (
                                f"né-e le {patient.date_naissance:%d/%m/%Y}"
                                if patient.date_naissance
                                else "date de naissance inconnue"
                            )
                            ui.label(f"{naissance} — séjour n° {patient.numero_sejour}").classes(
                                "text-xs text-slate-500"
                            )
                            if sejour is not None:
                                ui.label(
                                    f"hospitalisé-e — {sejour.libelle_periode()}"
                                ).classes("text-xs text-emerald-700")
                        ui.button(
                            "Choisir",
                            on_click=lambda p=patient: _choisir(p),
                        ).props("dense no-caps unelevated")

                def _choisir(patient: sejours.Patient) -> None:
                    # La distance et les réponses ST3 sont propres à un patient :
                    # changer de dossier doit les effacer, sinon les kilomètres du
                    # précédent seraient enregistrés pour le nouveau.
                    precedent = etat["patient"]
                    if precedent is None or precedent.numero_sejour != patient.numero_sejour:
                        etat["distance"] = ""
                        etat["aller_transporte"] = None
                        etat["retour_transporte"] = None
                        etat["trajets"] = services.trajets_effectues(
                            etat["forfait"] or ""
                        )
                    etat["patient"] = patient
                    resultats.refresh()
                    carte_patient.refresh()
                    bloc_distance.refresh()
                    recapitulatif.refresh()

                def _rechercher() -> None:
                    etat_export = services.charger_export()
                    if not etat_export.disponible:
                        ui.notify(etat_export.erreur, type="negative", multi_line=True)
                        return
                    nom = (champ_nom.value or "").strip()
                    prenom = (champ_prenom.value or "").strip()
                    ddn = commun.lire_date(champ_ddn.value)
                    jour = commun.lire_date(champ_date.value)
                    if jour is None:
                        ui.notify(
                            "Indiquez d'abord la date du transport : la recherche "
                            "ne ramène que les séjours en cours à cette date.",
                            type="warning",
                            multi_line=True,
                        )
                        return
                    if not nom and not prenom and ddn is None:
                        ui.notify(
                            "Indiquez au moins un nom, un prénom ou une date de "
                            "naissance.",
                            type="warning",
                        )
                        return
                    etat["patient"] = None
                    trouves = etat_export.base.rechercher(jour, nom, prenom, ddn)
                    etat["resultats"] = trouves
                    if not trouves:
                        ui.notify(
                            f"Pas de séjour en cours le {jour:%d/%m/%Y} pour cette "
                            "identité.",
                            type="warning",
                            multi_line=True,
                        )
                    elif len(trouves) == 1:
                        _choisir(trouves[0])
                        return
                    resultats.refresh()
                    carte_patient.refresh()
                    recapitulatif.refresh()

                def _chercher_sejour() -> None:
                    etat_export = services.charger_export()
                    if not etat_export.disponible:
                        ui.notify(etat_export.erreur, type="negative", multi_line=True)
                        return
                    patient = etat_export.base.par_numero_sejour(champ_sejour.value or "")
                    if patient is None:
                        etat["patient"] = None
                        etat["resultats"] = []
                        ui.notify(
                            f"Aucun séjour ne porte le n° « {champ_sejour.value} » dans "
                            "l'export.",
                            type="warning",
                            multi_line=True,
                        )
                    else:
                        _choisir(patient)
                        return
                    resultats.refresh()
                    carte_patient.refresh()
                    recapitulatif.refresh()

                # La touche Entrée lance la recherche depuis n'importe lequel des
                # champs d'identité : la saisie se fait au clavier, sans reprendre
                # la souris.
                for champ in (champ_nom, champ_prenom, champ_ddn):
                    champ.on("keydown.enter", _rechercher)
                champ_sejour.on("keydown.enter", _chercher_sejour)

                resultats()

                @ui.refreshable
                def carte_patient() -> None:
                    patient = etat["patient"]
                    if patient is None:
                        return
                    jour = commun.lire_date(champ_date.value)
                    etat_export = services.charger_export()
                    controle = None
                    indisponible = ""
                    if not etat_export.disponible:
                        # L'export a pu devenir illisible depuis la sélection du
                        # patient : la carte doit cesser d'affirmer qu'elle contrôle
                        # la présence, pas planter.
                        indisponible = etat_export.erreur
                    elif jour is not None:
                        controle = etat_export.base.controler(patient.numero_sejour, jour)
                    present = controle is not None and controle.ok
                    cadre = (
                        "w-full items-start justify-between gap-3 no-wrap border "
                        "rounded px-3 py-2 "
                        + ("border-emerald-300 bg-emerald-50"
                           if present else "border-red-300 bg-red-50")
                    )
                    with ui.row().classes(cadre):
                        with ui.row().classes("items-start gap-3 no-wrap"):
                            ui.icon(
                                "verified_user" if present else "block"
                            ).classes(
                                "text-2xl "
                                + ("text-emerald-700" if present else "text-red-700")
                            )
                            with ui.column().classes("gap-0"):
                                ui.label(patient.nom_complet).classes(
                                    "text-base font-medium text-slate-800"
                                )
                                naissance = (
                                    f"né-e le {patient.date_naissance:%d/%m/%Y}"
                                    if patient.date_naissance
                                    else "date de naissance inconnue"
                                )
                                ui.label(
                                    f"{naissance} — n° administratif de séjour : "
                                    f"{patient.numero_sejour}"
                                ).classes("text-xs text-slate-600")
                                if controle is not None:
                                    ui.label(controle.message).classes(
                                        "text-xs leading-snug pt-1 "
                                        + ("text-emerald-800" if present else "text-red-800")
                                    )
                                elif indisponible:
                                    ui.label(
                                        "Présence non vérifiable : " + indisponible
                                    ).classes("text-xs leading-snug pt-1 text-red-800")
                        ui.button(
                            icon="close", on_click=lambda: _choisir_aucun()
                        ).props("flat round dense").tooltip("Changer de patient")

                def _choisir_aucun() -> None:
                    etat["patient"] = None
                    resultats.refresh()
                    carte_patient.refresh()
                    recapitulatif.refresh()

                carte_patient()

            # --------------------------------------------------------------
            # Étape 3 — type de transport
            # --------------------------------------------------------------
            with commun.etape(
                3, "Type de transport", "Le forfait dépend du motif du déplacement"
            ):
                commun.encart(
                    "Ne comptabilisez que les transports où **le patient est "
                    "présent dans le véhicule**. Un trajet à vide ne donne jamais "
                    "lieu à un forfait.",
                    "directions_car",
                )

                @ui.refreshable
                def cartes_forfaits() -> None:
                    with ui.row().classes("w-full gap-3 no-wrap"):
                        for code, forfait in atih.FORFAITS.items():
                            choisi = etat["forfait"] == code
                            carte = ui.card().classes(
                                "flex-1 cursor-pointer gap-1 p-3 transition "
                                + ("border-2 border-[#1f6f8b] bg-[#eef5f8]"
                                   if choisi else "border border-slate-200 hover:bg-slate-50")
                            )
                            with carte:
                                with ui.row().classes("items-center gap-2 no-wrap"):
                                    ui.label(code).classes(
                                        "text-base font-bold "
                                        + ("text-[#1f6f8b]" if choisi else "text-slate-700")
                                    )
                                    ui.label(forfait.titre).classes(
                                        "text-sm font-medium text-slate-700"
                                    )
                                ui.label(forfait.description).classes(
                                    "text-xs text-slate-600 leading-snug"
                                )
                                ui.label(forfait.aller_retour).classes(
                                    "text-xs italic text-slate-500"
                                )
                            carte.on("click", lambda c=code: _choisir_forfait(c))

                def _choisir_forfait(code: str) -> None:
                    etat["forfait"] = code
                    # Les réponses de l'étape 4 ne valent que pour un forfait :
                    # changer de forfait les remet à zéro.
                    etat["aller_transporte"] = None
                    etat["retour_transporte"] = None
                    etat["trajets"] = services.trajets_effectues(code)
                    cartes_forfaits.refresh()
                    bloc_distance.refresh()
                    recapitulatif.refresh()

                cartes_forfaits()

            # --------------------------------------------------------------
            # Étape 4 — trajets et distance
            # --------------------------------------------------------------
            with commun.etape(
                4, "Trajets et distance", "Kilomètres parcourus avec le patient à bord"
            ):
                @ui.refreshable
                def bloc_distance() -> None:
                    code = etat["forfait"]
                    if code is None:
                        ui.label(
                            "Choisissez d'abord un type de transport à l'étape 3."
                        ).classes("text-sm text-slate-500")
                        return

                    # Une permission ne peut être déclarée qu'une fois terminée :
                    # avant cela, on ignore si le retour sera assuré par le service.
                    if code == "ST3":
                        with ui.row().classes(
                            "w-full items-start gap-2 no-wrap bg-amber-50 border "
                            "border-amber-200 rounded px-3 py-2"
                        ):
                            ui.icon("schedule").classes("text-amber-800")
                            ui.label(
                                "Une permission ne se saisit qu'une fois terminée : "
                                "il faut savoir si le patient a bénéficié d'un "
                                "transport à l'aller et au retour."
                            ).classes("text-sm text-amber-900 leading-snug")

                    # -- 1re question : la distance ---------------------------
                    ui.label(QUESTIONS_DISTANCE[code]).classes(
                        "text-sm font-medium text-slate-800"
                    )
                    with ui.row().classes("w-full gap-4 items-start no-wrap"):
                        champ_distance = ui.input(
                            "Distance",
                            placeholder="ex. 18 ou 12,5",
                            value=etat["distance"],
                        ).classes("w-[200px]").props("outlined dense suffix=km")
                        apercu_bloc = ui.column().classes("gap-0 pt-1")

                    def _question_trajet(cle: str, titre: str, question: str) -> None:
                        """Une des deux questions oui/non propres au forfait ST3."""
                        with ui.column().classes("w-full gap-1 pt-1"):
                            ui.label(titre).classes("etiquette-champ")
                            ui.label(question).classes(
                                "text-sm text-slate-700 leading-snug"
                            )
                            actuel = etat[cle]
                            choix = ui.radio(
                                {
                                    OUI: "Transporté par le service",
                                    NON: "Par ses propres moyens",
                                },
                                value=(
                                    None if actuel is None else (OUI if actuel else NON)
                                ),
                            ).props("inline dense")

                            def _repondre(c=cle, r=choix) -> None:
                                etat[c] = (
                                    None if r.value is None else (r.value == OUI)
                                )
                                etat["trajets"] = services.trajets_effectues(
                                    etat["forfait"],
                                    etat["aller_transporte"],
                                    etat["retour_transporte"],
                                )
                                apercu_km.refresh()
                                recapitulatif.refresh()

                            choix.on_value_change(_repondre)

                    # -- 2e et 3e questions : les trajets réellement assurés --
                    if code == "ST3":
                        for cle, titre, question in (
                            (
                                "aller_transporte",
                                "Transport aller",
                                "Le patient a-t-il bénéficié d'un transport pour "
                                "retourner à son domicile, ou s'y est-il rendu par "
                                "ses propres moyens ?",
                            ),
                            (
                                "retour_transporte",
                                "Transport retour",
                                "Le patient a-t-il bénéficié d'un transport pour "
                                "revenir dans votre structure, ou s'y est-il rendu "
                                "par ses propres moyens ?",
                            ),
                        ):
                            _question_trajet(cle, titre, question)

                    @ui.refreshable
                    def apercu_km() -> None:
                        trajets = etat["trajets"]

                        if trajets == services.AUCUN:
                            with ui.row().classes(
                                "items-start gap-2 no-wrap bg-slate-100 border "
                                "border-slate-300 rounded px-3 py-2 max-w-[420px]"
                            ):
                                ui.icon("do_not_disturb_on").classes(
                                    "text-slate-600 mt-0.5"
                                )
                                with ui.column().classes("gap-0"):
                                    ui.label("Aucun forfait à déclarer").classes(
                                        "text-sm font-medium text-slate-800"
                                    )
                                    ui.label(
                                        "Le patient est parti et revenu par ses "
                                        "propres moyens : le service n'a réalisé "
                                        "aucun transport."
                                    ).classes("text-xs text-slate-600 leading-snug")
                            return

                        if not trajets:
                            ui.label(
                                "Répondez aux deux questions ci-dessous."
                            ).classes("text-sm text-slate-500")
                            return

                        nombre = services.NB_TRAJETS[trajets]
                        brut = (etat["distance"] or "").strip()
                        if not brut:
                            ui.label(
                                f"La distance sera comptée {nombre} fois."
                            ).classes("text-sm text-slate-500")
                            return
                        try:
                            distance = float(brut.replace(",", "."))
                        except ValueError:
                            ui.label("Distance non reconnue.").classes(
                                "text-sm text-red-700"
                            )
                            return
                        if distance <= 0 or distance > atih.KM_MAXI:
                            ui.label(
                                f"La distance d'un trajet doit être comprise entre "
                                f"0 et {atih.KM_MAXI} km."
                            ).classes("text-sm text-red-700")
                            return
                        total = round(distance * nombre, 2)
                        try:
                            classe = atih.classe_distance(code, total)
                        except atih.ErreurFormat as exc:
                            ui.label(str(exc)).classes("text-sm text-red-700")
                            return
                        ui.label(
                            f"{commun.nombre_fr(distance)} km × {nombre} = "
                            f"{commun.nombre_fr(total)} km retenus"
                        ).classes("text-sm text-slate-800 font-medium")
                        ui.label(
                            f"classe de distance {classe.code} — {classe.libelle}"
                        ).classes("text-sm text-[#1f6f8b]")

                    with apercu_bloc:
                        apercu_km()

                    def _sur_distance() -> None:
                        etat["distance"] = champ_distance.value or ""
                        apercu_km.refresh()
                        recapitulatif.refresh()

                    champ_distance.on_value_change(_sur_distance)

                    champ_note = ui.input(
                        "Note interne (facultatif)",
                        placeholder="précision utile à la relecture, non transmise à l'ATIH",
                        value=etat["note"],
                    ).classes("w-full").props("outlined dense")
                    champ_note.on_value_change(
                        lambda: etat.update(note=champ_note.value or "")
                    )

                    commun.encart(EXPLICATIONS_FORFAIT[code])

                bloc_distance()

        with colonne_droite:
            recapitulatif()

        commun.pied_de_page()
