"""Consultation et correction des transports déjà enregistrés."""
from __future__ import annotations

import datetime as dt

from nicegui import ui

from .. import atih, bdd, services
from . import commun

# « date » et « km » sont triés sur une valeur brute (ISO, nombre) et affichés
# via un slot au format français : trier le texte formaté donnerait un ordre
# alphabétique, donc faux (01/12 avant 30/11, « 9 » après « 12,5 »).
COLONNES = [
    {"name": "date", "label": "Date", "field": "tri", "align": "left", "sortable": True},
    {"name": "patient", "label": "Patient", "field": "patient", "align": "left", "sortable": True},
    {"name": "numero_sejour", "label": "N° de séjour", "field": "numero_sejour", "align": "left", "sortable": True},
    {"name": "forfait", "label": "Forfait", "field": "forfait", "align": "left", "sortable": True},
    {"name": "trajets", "label": "Trajets", "field": "trajets", "align": "left"},
    {"name": "km", "label": "Km retenus", "field": "km_tri", "align": "right", "sortable": True},
    {"name": "classe", "label": "Classe", "field": "classe", "align": "center", "sortable": True},
    {"name": "auteur", "label": "Saisi par", "field": "auteur", "align": "left"},
]

PERIODES = {
    "export": "Période du prochain fichier",
    "annee": "Année en cours",
    "tout": "Tout ce qui est conservé",
}


@ui.page("/transports")
def page_transports() -> None:
    compte = commun.exiger_connexion()
    if compte is None:
        return
    commun.appliquer_theme()
    commun.entete(compte, "transports")

    # L'année en cours par défaut : un transport saisi aujourd'hui y figure,
    # alors que la période du prochain fichier s'arrête au mois précédent.
    etat = {"periode": "annee", "recherche": ""}

    def bornes() -> tuple[dt.date | None, dt.date | None]:
        aujourdhui = dt.date.today()
        if etat["periode"] == "export":
            return atih.fenetre_export(aujourdhui)
        if etat["periode"] == "annee":
            return dt.date(aujourdhui.year, 1, 1), dt.date(aujourdhui.year, 12, 31)
        return None, None

    with commun.conteneur():
        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("w-full items-center gap-3 no-wrap"):
                selecteur = ui.select(
                    PERIODES, value=etat["periode"], label="Période"
                ).classes("w-[280px]").props("outlined dense")
                recherche = ui.input(
                    "Rechercher", placeholder="nom, prénom ou n° de séjour"
                ).classes("w-[280px]").props("outlined dense clearable")
                ui.space()
                ui.button(
                    "Actualiser", icon="refresh", on_click=lambda: tableau.refresh()
                ).props("flat no-caps dense")

            legende = ui.label().classes("text-sm text-slate-600")

            def _sur_filtre() -> None:
                etat["periode"] = selecteur.value
                etat["recherche"] = recherche.value or ""
                tableau.refresh()

            selecteur.on_value_change(_sur_filtre)
            recherche.on_value_change(_sur_filtre)

            @ui.refreshable
            def tableau() -> None:
                debut, fin = bornes()
                enregistrements = bdd.lister_transports(
                    debut=debut, fin=fin, recherche=etat["recherche"]
                )
                if debut and fin:
                    legende.set_text(
                        f"{len(enregistrements)} transport(s) du {debut:%d/%m/%Y} "
                        f"au {fin:%d/%m/%Y}."
                    )
                else:
                    limite = bdd.date_limite_conservation()
                    legende.set_text(
                        f"{len(enregistrements)} transport(s) conservé(s) "
                        f"(depuis le {limite:%d/%m/%Y})."
                    )

                if not enregistrements:
                    with ui.column().classes("w-full items-center py-10 gap-2"):
                        ui.icon("inbox").classes("text-4xl text-slate-300")
                        ui.label("Aucun transport sur cette période.").classes(
                            "text-sm text-slate-500"
                        )
                    return

                lignes = [
                    {
                        "id": r["id"],
                        "date": f"{dt.date.fromisoformat(r['date_transport']):%d/%m/%Y}",
                        "tri": r["date_transport"],
                        "patient": f"{r['nom']} {r['prenom']}".strip(),
                        "numero_sejour": r["numero_sejour"],
                        "forfait": r["code_forfait"],
                        "trajets": services.LIBELLES_TRAJETS.get(
                            r["trajets"], r["trajets"]
                        ),
                        "km": commun.nombre_fr(r["km_total"]),
                        "km_tri": float(r["km_total"]),
                        "classe": r["classe_distance"],
                        "auteur": r["cree_par"],
                        "note": r["commentaire"] or "",
                    }
                    for r in enregistrements
                ]

                table = ui.table(
                    columns=COLONNES,
                    rows=lignes,
                    row_key="id",
                    selection="multiple",
                    pagination=25,
                ).classes("w-full")
                # Le tri porte sur les valeurs brutes, l'affichage reste français.
                table.add_slot(
                    "body-cell-date",
                    '<q-td :props="props">{{ props.row.date }}</q-td>',
                )
                table.add_slot(
                    "body-cell-km",
                    '<q-td :props="props" class="text-right">{{ props.row.km }}</q-td>',
                )

                with ui.row().classes("w-full items-center gap-3 pt-2"):
                    bouton = ui.button(
                        "Supprimer la sélection",
                        icon="delete_outline",
                        on_click=lambda: _demander_suppression(table),
                    ).props("flat no-caps dense color=negative")
                    ui.label(
                        "Un transport supprimé ici ne figurera plus dans le fichier "
                        "généré."
                    ).classes("text-xs text-slate-500")
                    bouton.bind_enabled_from(
                        table, "selected", backward=lambda s: bool(s)
                    )

            def _demander_suppression(table) -> None:
                selection = list(table.selected or [])
                if not selection:
                    ui.notify("Aucune ligne sélectionnée.", type="warning")
                    return
                with ui.dialog() as boite, ui.card().classes("gap-3 w-[480px]"):
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        ui.icon("delete_forever").classes("text-red-700 text-2xl")
                        ui.label("Supprimer définitivement ?").classes(
                            "text-base font-medium"
                        )
                    ui.label(
                        f"{len(selection)} transport(s) vont être supprimés de la "
                        "base. Cette action est irréversible."
                    ).classes("text-sm text-slate-700")
                    with ui.column().classes("gap-0 max-h-[200px] overflow-auto"):
                        for ligne in selection[:10]:
                            ui.label(
                                f"• {ligne['date']} — {ligne['patient']} — "
                                f"{ligne['forfait']} — {ligne['km']} km"
                            ).classes("text-xs text-slate-600")
                        if len(selection) > 10:
                            ui.label(f"… et {len(selection) - 10} autres.").classes(
                                "text-xs text-slate-500"
                            )
                    with ui.row().classes("w-full justify-end gap-2"):
                        ui.button("Annuler", on_click=boite.close).props("flat no-caps")
                        ui.button(
                            "Supprimer",
                            on_click=lambda: (boite.close(), _supprimer(selection)),
                        ).props("no-caps unelevated color=negative")
                boite.open()

            def _supprimer(selection: list[dict]) -> None:
                for ligne in selection:
                    try:
                        services.supprimer(ligne["id"], par=compte.login)
                    except services.ErreurSaisie:
                        pass
                ui.notify(
                    f"{len(selection)} transport(s) supprimé(s).", type="positive"
                )
                tableau.refresh()

            tableau()

        commun.pied_de_page()
