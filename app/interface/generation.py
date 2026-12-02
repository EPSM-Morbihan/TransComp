"""Génération du fichier FICHCOMP Transports au format ATIH."""
from __future__ import annotations

import datetime as dt

from nicegui import ui

from .. import atih, bdd, config, services
from . import commun


@ui.page("/generation")
def page_generation() -> None:
    compte = commun.exiger_connexion()
    if compte is None:
        return
    commun.appliquer_theme()
    commun.entete(compte, "generation")

    dernier: dict = {"fichier": None}

    with commun.conteneur():
        # ------------------------------------------------------------------
        # Rappel de la règle
        # ------------------------------------------------------------------
        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("rule").classes("text-xl").style("color:#1f6f8b")
                ui.label("Ce que contient le fichier").classes(
                    "text-base font-medium text-slate-800"
                )
            commun.encart(
                "Le recueil ATIH est **mensuel et cumulatif sur l'année civile** : "
                "le fichier transmis un mois donné reprend tous les transports "
                "depuis le 1er janvier jusqu'au dernier jour du mois précédent. "
                "En janvier, l'année civile précédente est close : le fichier "
                "couvre alors du 1er janvier au 31 décembre de l'année passée.",
                "calendar_month",
            )
            with ui.row().classes("w-full gap-6 no-wrap pt-1"):
                for genere, couvre in [
                    ("14/10/2026", "01/01/2026 → 30/09/2026"),
                    ("04/01/2027", "01/01/2026 → 31/12/2026"),
                    ("17/02/2027", "01/01/2027 → 31/01/2027"),
                ]:
                    with ui.column().classes("gap-0"):
                        ui.label(f"Génération le {genere}").classes(
                            "text-xs text-slate-500"
                        )
                        ui.label(couvre).classes("text-sm text-slate-800 font-medium")

        # ------------------------------------------------------------------
        # Aperçu et bouton
        # ------------------------------------------------------------------
        @ui.refreshable
        def bloc_generation() -> None:
            aujourdhui = dt.date.today()
            debut, fin, nombre = services.apercu_generation(aujourdhui)
            pret = services.configuration_complete() and nombre > 0

            with ui.card().classes("w-full gap-3"):
                with ui.row().classes("w-full items-start justify-between gap-4 no-wrap"):
                    with ui.column().classes("gap-1"):
                        ui.label("Prochain fichier").classes(
                            "text-sm font-semibold text-slate-700 uppercase "
                            "tracking-wide"
                        )
                        ui.label(
                            f"Du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}"
                        ).classes("text-xl text-slate-900 font-medium")
                        ui.label(
                            f"{nombre} transport(s) enregistré(s) sur cette période"
                        ).classes("text-sm text-slate-600")
                        if services.finess():
                            ui.label(
                                "Nom du fichier : "
                                + atih.nom_fichier(services.finess(), debut, fin)
                            ).classes("text-xs text-slate-500")
                    with ui.column().classes("items-end gap-1"):
                        bouton = ui.button(
                            "Générer le fichier",
                            icon="description",
                            on_click=_generer,
                        ).props("no-caps unelevated size=lg")
                        if not pret:
                            bouton.props("disable")
                        if not services.configuration_complete():
                            ui.label("FINESS non renseigné.").classes(
                                "text-xs text-red-700"
                            )
                        elif nombre == 0:
                            ui.label("Aucun transport à transmettre.").classes(
                                "text-xs text-slate-500"
                            )

        def _generer() -> None:
            try:
                fichier = services.generer_fichier(compte.login)
            except services.ErreurSaisie as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            except atih.ErreurFormat as exc:
                ui.notify(
                    f"Le fichier n'a pas pu être construit : {exc}",
                    type="negative",
                    multi_line=True,
                )
                return
            dernier["fichier"] = fichier
            ui.notify(
                f"{fichier.nom} généré — {fichier.nb_lignes} ligne(s).",
                type="positive",
            )
            resultat.refresh()
            historique.refresh()

        bloc_generation()

        # ------------------------------------------------------------------
        # Résultat de la dernière génération
        # ------------------------------------------------------------------
        @ui.refreshable
        def resultat() -> None:
            fichier: services.Fichier | None = dernier["fichier"]
            if fichier is None:
                return
            with ui.card().classes(
                "w-full gap-3 border border-emerald-300 bg-emerald-50"
            ):
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("task_alt").classes("text-2xl text-emerald-700")
                    ui.label("Fichier généré").classes(
                        "text-base font-medium text-emerald-900"
                    )

                with ui.grid(columns=2).classes("w-full gap-x-8 gap-y-2"):
                    for etiquette, valeur in [
                        ("Nom du fichier", fichier.nom),
                        ("Période couverte",
                         f"du {fichier.debut:%d/%m/%Y} au {fichier.fin:%d/%m/%Y}"),
                        ("Nombre de lignes", str(fichier.nb_lignes)),
                        ("Taille", f"{len(fichier.contenu)} octets"),
                    ]:
                        with ui.column().classes("gap-0"):
                            ui.label(etiquette).classes("etiquette-champ")
                            ui.label(valeur).classes("text-sm text-slate-800")

                with ui.column().classes("w-full gap-0"):
                    ui.label("Empreinte SHA-256").classes("etiquette-champ")
                    with ui.row().classes("items-center gap-2 no-wrap w-full"):
                        ui.label(fichier.sha256).classes(
                            "text-xs font-mono text-slate-700 break-all"
                        )
                        ui.button(
                            icon="content_copy",
                            on_click=lambda: _copier(fichier.sha256),
                        ).props("flat round dense").tooltip("Copier l'empreinte")

                with ui.column().classes("w-full gap-0"):
                    ui.label("Enregistré sur le disque").classes("etiquette-champ")
                    ui.label(str(fichier.chemin)).classes(
                        "text-xs text-slate-600 break-all"
                    )
                    ui.label(
                        "Un fichier .sha256 est déposé à côté pour le contrôle "
                        "d'intégrité."
                    ).classes("text-xs text-slate-500")

                with ui.row().classes("gap-2"):
                    ui.button(
                        "Télécharger le .txt",
                        icon="download",
                        on_click=lambda: ui.download.content(
                            fichier.contenu, fichier.nom, "text/plain"
                        ),
                    ).props("no-caps unelevated")
                    ui.button(
                        "Voir les premières lignes",
                        icon="visibility",
                        on_click=lambda: _apercu(fichier),
                    ).props("flat no-caps")

        def _copier(texte: str) -> None:
            ui.clipboard.write(texte)
            ui.notify("Empreinte copiée.", type="positive")

        def _apercu(fichier: services.Fichier) -> None:
            lignes = fichier.contenu.decode("ascii").split("\r\n")
            lignes = [ligne for ligne in lignes if ligne][:20]
            with ui.dialog() as boite, ui.card().classes("gap-3 w-[760px] max-w-full"):
                ui.label(f"{fichier.nom} — {fichier.nb_lignes} ligne(s)").classes(
                    "text-base font-medium"
                )
                ui.label(
                    "Chaque ligne fait exactement 63 caractères. Les points "
                    "remplacent ici les espaces, pour les rendre visibles."
                ).classes("text-xs text-slate-500")
                with ui.column().classes("w-full gap-1 max-h-[340px] overflow-auto"):
                    for ligne in lignes:
                        commun.ligne_atih_coloree(ligne)
                if fichier.nb_lignes > len(lignes):
                    ui.label(
                        f"… et {fichier.nb_lignes - len(lignes)} autres lignes."
                    ).classes("text-xs text-slate-500")
                with ui.row().classes("w-full justify-end"):
                    ui.button("Fermer", on_click=boite.close).props("flat no-caps")
            boite.open()

        resultat()

        # ------------------------------------------------------------------
        # Historique
        # ------------------------------------------------------------------
        @ui.refreshable
        def historique() -> None:
            lignes = bdd.lister_generations(limite=15)
            if not lignes:
                return
            with ui.card().classes("w-full gap-2"):
                ui.label("Fichiers déjà générés").classes(
                    "text-sm font-semibold text-slate-700 uppercase tracking-wide"
                )
                colonnes = [
                    {"name": "quand", "label": "Généré le", "field": "quand", "align": "left"},
                    {"name": "qui", "label": "Par", "field": "qui", "align": "left"},
                    {"name": "periode", "label": "Période", "field": "periode", "align": "left"},
                    {"name": "nb", "label": "Lignes", "field": "nb", "align": "right"},
                    {"name": "nom", "label": "Fichier", "field": "nom", "align": "left"},
                    {"name": "sha", "label": "SHA-256 (début)", "field": "sha", "align": "left"},
                ]
                rangs = [
                    {
                        "quand": dt.datetime.fromisoformat(r["genere_le"]).strftime(
                            "%d/%m/%Y %H:%M"
                        ),
                        "qui": r["genere_par"],
                        "periode": (
                            f"{dt.date.fromisoformat(r['debut']):%d/%m/%Y} → "
                            f"{dt.date.fromisoformat(r['fin']):%d/%m/%Y}"
                        ),
                        "nb": r["nb_lignes"],
                        "nom": r["nom_fichier"],
                        "sha": r["sha256"][:16] + "…",
                    }
                    for r in lignes
                ]
                ui.table(columns=colonnes, rows=rangs, row_key="nom").classes("w-full")
                ui.label(
                    f"Les fichiers produits sont conservés dans "
                    f"{config.dossier_exports()}"
                ).classes("text-xs text-slate-500")

        historique()
        commun.pied_de_page()
