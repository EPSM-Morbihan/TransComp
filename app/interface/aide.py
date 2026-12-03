"""Onglet d'aide : règles de recueil, format du fichier, barème des distances."""
from __future__ import annotations

from nicegui import ui

from .. import atih, config
from . import commun


@ui.page("/aide")
def page_aide() -> None:
    compte = commun.exiger_connexion()
    if compte is None:
        return
    commun.appliquer_theme()
    commun.entete(compte, "aide")

    with commun.conteneur():
        _section_principe()
        _section_forfaits()
        _section_perimetre()
        _section_distances()
        _section_format()
        _section_generation()
        _section_conservation()
        _section_problemes()
        _section_sources()
        commun.pied_de_page()


def _carte(titre: str, icone: str):
    carte = ui.card().classes("w-full gap-3")
    with carte:
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.icon(icone).classes("text-xl").style("color:#1f6f8b")
            ui.label(titre).classes("text-base font-medium text-slate-800")
        ui.separator()
    return carte


def _section_principe() -> None:
    with _carte("À quoi sert ce programme", "info"):
        ui.markdown(
            """
Depuis le 1er octobre 2018, **tout transport d'un patient déjà hospitalisé
n'est plus facturable à l'assurance maladie** : il est pris en charge par
l'établissement prescripteur (article 80 de la LFSS pour 2017).

En psychiatrie, ces transports sont déclarés à l'ATIH sous forme de
**suppléments transport**, dans un fichier complémentaire appelé
**FICHCOMP Transports**, rattaché au séjour par le **numéro administratif de
séjour**.

Ce programme remplace la saisie dans un tableur : il contrôle chaque transport
au moment de la saisie, puis produit directement le fichier `.txt` au format
imposé par l'ATIH.
            """
        ).classes("text-sm leading-relaxed")


def _section_forfaits() -> None:
    with _carte("Les trois types de transport", "directions_car"):
        for code, forfait in atih.FORFAITS.items():
            with ui.row().classes("w-full items-start gap-3 no-wrap pb-2"):
                ui.label(code).classes(
                    "text-base font-bold text-[#1f6f8b] w-[48px] flex-none pt-0.5"
                )
                with ui.column().classes("gap-0"):
                    ui.label(forfait.titre).classes(
                        "text-sm font-medium text-slate-800"
                    )
                    ui.label(forfait.description).classes(
                        "text-sm text-slate-600 leading-snug"
                    )
                    ui.label(forfait.aller_retour).classes(
                        "text-sm italic text-slate-500"
                    )

        ui.separator()
        ui.markdown(
            """
**Précisions de la notice ATIH :**

* **ST1** est facturé par l'établissement d'origine quand le patient est
  transféré vers un autre établissement géographique **pour une durée
  supérieure à deux jours**. Il l'est aussi par l'établissement désigné pour
  une hospitalisation sous contrainte, ou par l'établissement accueillant un
  patient transféré depuis une unité pour malades difficiles.
* **ST2** couvre chaque transfert provisoire pour un acte ou une consultation
  externe réalisé dans un autre établissement géographique ne relevant pas du
  même champ d'activité, dans une unité médicale d'un autre champ au sein du
  même établissement, ou dans un cabinet libéral.
* **ST3** s'applique lorsque le patient bénéficie d'une **permission de
  sortie**.
            """
        ).classes("text-sm leading-relaxed")


def _section_perimetre() -> None:
    with _carte("Ce qui se compte, et ce qui ne se compte pas", "rule"):
        commun.encart(
            "**Règle d'or : seuls comptent les trajets où le patient est "
            "effectivement présent dans le véhicule.** Un trajet à vide, pour "
            "aller chercher ou après avoir déposé le patient, ne donne jamais "
            "lieu à un forfait.",
            "priority_high",
        )
        with ui.row().classes("w-full gap-6 items-start no-wrap pt-2"):
            with ui.column().classes("flex-1 gap-1"):
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("check_circle").classes("text-emerald-600")
                    ui.label("Dans le périmètre").classes(
                        "text-sm font-medium text-slate-800"
                    )
                for texte in [
                    "Transferts provisoires (moins de 48 h) entre deux "
                    "établissements géographiques",
                    "Transferts définitifs entre deux établissements "
                    "géographiques",
                    "Transports liés à une permission de sortie",
                    "Transports vers un acte ou une consultation externe",
                ]:
                    ui.label(f"• {texte}").classes(
                        "text-sm text-slate-600 leading-snug"
                    )
            with ui.column().classes("flex-1 gap-1"):
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("cancel").classes("text-red-600")
                    ui.label("Hors périmètre").classes(
                        "text-sm font-medium text-slate-800"
                    )
                for texte in [
                    "Transports en avion ou en bateau",
                    "Transports de l'aide médicale d'urgence et transports SMUR",
                    "Transports de patients non hospitalisés",
                    "Transports depuis ou vers un EHPAD ou une USLD (sauf "
                    "exception)",
                    "Permissions de sortie des moins de 20 ans hospitalisés plus "
                    "de 14 jours",
                    "Transferts provisoires vers le MCO pour une prestation "
                    "d'hospitalisation (hors chimiothérapie, radiothérapie et "
                    "dialyse)",
                ]:
                    ui.label(f"• {texte}").classes(
                        "text-sm text-slate-600 leading-snug"
                    )


def _section_distances() -> None:
    with _carte("Les classes de distance", "straighten"):
        ui.markdown(
            """
La classe de distance est calculée automatiquement à partir des kilomètres
saisis. Les bornes sont des intervalles **fermés à gauche et ouverts à
droite** : 25 km exactement relève donc de la classe 02, pas de la classe 01.
            """
        ).classes("text-sm leading-relaxed")

        with ui.row().classes("w-full gap-6 items-start no-wrap"):
            _tableau_classes(
                "ST1 — transferts", atih.CLASSES_ST1
            )
            _tableau_classes(
                "ST2 et ST3 — actes, consultations et permissions",
                atih.CLASSES_ST2_ST3,
            )

        commun.encart(
            "**Comment saisir les kilomètres.** Vous indiquez une seule fois la "
            "distance qui sépare l'établissement du lieu de destination. Le "
            "programme la multiplie par le nombre de trajets où **le patient "
            "était dans le véhicule**. Vous n'avez donc jamais à additionner "
            "vous-même l'aller et le retour.",
            "calculate",
        )

        with ui.row().classes("w-full gap-6 items-start no-wrap pt-1"):
            with ui.column().classes("flex-1 gap-1"):
                ui.label("ST1 — transfert").classes(
                    "text-sm font-medium text-slate-800"
                )
                ui.label(
                    "Trajet simple : la distance est comptée une fois. Aucune "
                    "question supplémentaire."
                ).classes("text-sm text-slate-600 leading-snug")
                ui.label("ST2 — acte ou consultation externe").classes(
                    "text-sm font-medium text-slate-800 pt-2"
                )
                ui.label(
                    "Le programme demande à quelle distance se situe le lieu de "
                    "la consultation, puis multiplie par deux : un acte externe "
                    "est forcément un aller-retour, il ne peut pas n'y avoir que "
                    "l'aller."
                ).classes("text-sm text-slate-600 leading-snug")
            with ui.column().classes("flex-1 gap-1"):
                ui.label("ST3 — permission").classes(
                    "text-sm font-medium text-slate-800"
                )
                ui.label(
                    "Le programme demande à quelle distance se situe le domicile "
                    "du patient, puis pose deux questions : le patient a-t-il "
                    "bénéficié d'un transport pour rentrer chez lui, et pour en "
                    "revenir ? Le décompte en découle :"
                ).classes("text-sm text-slate-600 leading-snug")
                for texte in (
                    "transport à l'aller **et** au retour → distance × 2",
                    "transport à l'aller **ou** au retour → distance × 1",
                    "les deux par ses propres moyens → **aucun forfait à "
                    "déclarer**",
                ):
                    ui.markdown(f"• {texte}").classes(
                        "text-sm text-slate-600 leading-snug"
                    )

        commun.encart(
            "**Une permission ne se saisit qu'une fois terminée.** Tant que le "
            "patient n'est pas revenu, vous ne pouvez pas savoir si le retour "
            "sera assuré par le service : la saisie serait fausse.",
            "schedule",
        )


def _tableau_classes(titre: str, classes: tuple) -> None:
    with ui.column().classes("flex-1 gap-1"):
        ui.label(titre).classes("text-sm font-medium text-slate-800")
        colonnes = [
            {"name": "code", "label": "Classe", "field": "code", "align": "center"},
            {"name": "bornes", "label": "Distance", "field": "bornes", "align": "left"},
            {"name": "valeur", "label": "Supplément psy (2021)",
             "field": "valeur", "align": "right"},
        ]
        rangs = [
            {
                "code": classe.code,
                "bornes": classe.libelle,
                "valeur": f"{classe.valeur_psy_2021:,.2f} €".replace(",", " ").replace(
                    ".", ","
                ),
            }
            for classe in classes
        ]
        ui.table(columns=colonnes, rows=rangs, row_key="code").classes("w-full").props(
            "dense flat bordered"
        )
        ui.label(
            "Montants de la notice ATIH-75-3-2021, donnés à titre indicatif : "
            "ils n'apparaissent pas dans le fichier."
        ).classes("text-xs text-slate-400")


def _section_format() -> None:
    with _carte("Le format du fichier transmis", "description"):
        ui.markdown(
            """
Chaque transport occupe **une ligne de 63 caractères exactement**, sans
séparateur : chaque information occupe une position fixe. Les zones non
utilisées sont remplies d'espaces.
            """
        ).classes("text-sm leading-relaxed")

        colonnes = [
            {"name": "champ", "label": "Information", "field": "champ", "align": "left"},
            {"name": "taille", "label": "Taille", "field": "taille", "align": "center"},
            {"name": "pos", "label": "Positions", "field": "pos", "align": "center"},
            {"name": "contenu", "label": "Contenu", "field": "contenu", "align": "left"},
        ]
        rangs = [
            {"champ": "N° FINESS d'inscription ePMSI", "taille": 9, "pos": "1 à 9",
             "contenu": "paramétré par l'administrateur"},
            {"champ": "Type de prestation", "taille": 2, "pos": "10 à 11",
             "contenu": "toujours 17"},
            {"champ": "N° administratif de séjour", "taille": 20, "pos": "12 à 31",
             "contenu": "n° de séjour, repris de l'export"},
            {"champ": "Filler", "taille": 9, "pos": "32 à 40", "contenu": "espaces"},
            {"champ": "Date de transport aller", "taille": 8, "pos": "41 à 48",
             "contenu": "JJMMAAAA"},
            {"champ": "Code forfait", "taille": 3, "pos": "49 à 51",
             "contenu": "ST1, ST2 ou ST3"},
            {"champ": "Classe de distance", "taille": 2, "pos": "52 à 53",
             "contenu": "01 à 05 pour ST1, 06 à 09 pour ST2 et ST3"},
            {"champ": "Filler", "taille": 10, "pos": "54 à 63",
             "contenu": "espaces, réservé à un usage futur"},
        ]
        ui.table(columns=colonnes, rows=rangs, row_key="champ").classes(
            "w-full"
        ).props("dense flat bordered")

        ui.label("Exemple de ligne, pour un séjour n° XXXXXXXX :").classes(
            "text-sm text-slate-700 pt-2"
        )
        commun.ligne_atih_coloree(
            "12345678917XXXXXXXX                     30042026ST101          "
        )
        ui.label(
            "Les points représentent les espaces. On lit : FINESS 123456789, "
            "prestation 17, séjour XXXXXXXX, transport du 30 avril 2026, "
            "forfait ST1, classe de distance 01."
        ).classes("text-xs text-slate-500")


def _section_generation() -> None:
    with _carte("Quand générer le fichier", "event_repeat"):
        ui.markdown(
            """
La transmission à l'ARS est **mensuelle et cumulative sur l'année civile** :
les fichiers produits au titre d'un mois sont transmis au cours du mois
suivant, avec le cumul des mois précédents de la même année.

Le programme applique cette règle automatiquement : il n'y a rien à choisir,
le bouton de l'onglet **Génération du fichier** produit toujours la bonne
période.
            """
        ).classes("text-sm leading-relaxed")
        colonnes = [
            {"name": "quand", "label": "Si vous générez le…", "field": "quand",
             "align": "left"},
            {"name": "couvre", "label": "le fichier couvre", "field": "couvre",
             "align": "left"},
        ]
        rangs = [
            {"quand": "14 octobre 2026", "couvre": "du 1er janvier au 30 septembre 2026"},
            {"quand": "4 janvier 2027", "couvre": "du 1er janvier au 31 décembre 2026"},
            {"quand": "17 février 2027", "couvre": "du 1er janvier au 31 janvier 2027"},
        ]
        ui.table(columns=colonnes, rows=rangs, row_key="quand").classes(
            "w-full"
        ).props("dense flat bordered")
        ui.label(
            "Une empreinte SHA-256 est calculée à chaque génération et déposée "
            "dans un fichier .sha256 à côté du .txt : elle permet de vérifier "
            "que le fichier transmis n'a pas été modifié."
        ).classes("text-xs text-slate-500")


def _section_conservation() -> None:
    with _carte("Conservation des données", "inventory"):
        ui.markdown(
            f"""
Le programme conserve **{config.CONSERVATION_MOIS} mois glissants** de
transports : le mois en cours et les {config.CONSERVATION_MOIS - 1} mois
pleins qui le précèdent. Pendant les {config.CONSERVATION_MOIS} premiers mois
d'utilisation, rien n'est effacé ; ensuite, à chaque nouveau mois, le mois le
plus ancien sort de la base.

Cette fenêtre couvre toujours largement la période d'un fichier à générer,
même en janvier lorsque le fichier porte sur l'année civile précédente.

Les fichiers `.txt` déjà produits, eux, restent dans le sous-dossier
`{config.SOUS_DOSSIER_EXPORTS}` du dossier de travail et ne sont jamais
supprimés par le programme.
            """
        ).classes("text-sm leading-relaxed")


def _section_problemes() -> None:
    with _carte("Que faire si…", "quiz"):
        questions = [
            (
                "le patient n'apparaît pas dans la recherche",
                "L'export des séjours est produit deux fois par jour. Une "
                "admission de la journée peut ne pas encore y figurer : "
                "attendez l'export suivant. Vérifiez aussi l'orthographe du nom, "
                "et essayez la recherche par n° de séjour.",
            ),
            (
                "le programme refuse d'enregistrer un transport",
                "Le message indique la cause exacte : patient inconnu, séjour "
                "non en cours à cette date, date dans le futur, distance "
                "invalide. Un transport ne peut être enregistré que si le "
                "patient était hospitalisé le jour du transport.",
            ),
            (
                "le patient a changé de numéro de séjour",
                "Chaque séjour a son propre numéro. Sélectionnez bien le dossier "
                "correspondant à la période du transport : la carte du patient "
                "affiche les dates du séjour retenu.",
            ),
            (
                "une permission n'a comporté qu'un seul trajet",
                "Choisissez ST3 : le programme demande séparément si le patient "
                "a bénéficié d'un transport pour rentrer chez lui, puis pour en "
                "revenir. Répondez « par ses propres moyens » pour le trajet "
                "que le service n'a pas assuré ; la distance ne sera comptée "
                "qu'une fois.",
            ),
            (
                "le patient est parti et revenu par ses propres moyens",
                "Il n'y a rien à déclarer : aucun transport n'a été réalisé, "
                "donc aucun forfait. Le programme refuse l'enregistrement et "
                "vous l'indique dès que vous répondez « par ses propres "
                "moyens » aux deux questions.",
            ),
            (
                "la permission n'est pas encore terminée",
                "Attendez le retour du patient pour la saisir. Avant cela, vous "
                "ne pouvez pas savoir si le retour sera assuré par le service, "
                "et le nombre de kilomètres serait faux.",
            ),
            (
                "un transport a été saisi deux fois",
                "Ouvrez l'onglet « Transports enregistrés », sélectionnez la "
                "ligne en trop et supprimez-la. Le fichier généré ensuite n'en "
                "tiendra plus compte.",
            ),
            (
                "le bandeau signale un export périmé",
                "L'export a plus de "
                f"{config.EXPORT_PERIME_HEURES} h alors qu'il devrait être "
                "renouvelé toutes les "
                f"{config.EXPORT_INTERVALLE_HEURES} h. Prévenez la DSI : la "
                "tâche d'export est probablement arrêtée.",
            ),
        ]
        for question, reponse in questions:
            with ui.expansion(question).classes("w-full"):
                ui.label(reponse).classes(
                    "text-sm text-slate-600 leading-relaxed pb-2"
                )


def _section_sources() -> None:
    with _carte("Références", "menu_book"):
        for titre, detail in [
            ("Guide méthodologique de production du recueil d'informations "
             "médicalisé en psychiatrie",
             "Version applicable au 1er janvier 2026 — chapitre sur les fichiers "
             "complémentaires FICHCOMP."),
            ("Formats des fichiers en psychiatrie",
             "Onglet « FICHCOMP transports » — structure des 63 caractères et "
             "codage des classes de distance."),
            ("Notice technique ATIH-75-3-2021 du 27 janvier 2021",
             "Financement des transports intra et inter établissement — annexe 3 "
             "pour le SSR et la psychiatrie."),
        ]:
            with ui.column().classes("gap-0 pb-2"):
                ui.label(titre).classes("text-sm font-medium text-slate-800")
                ui.label(detail).classes("text-sm text-slate-600 leading-snug")
        ui.label(
            "Ces documents sont publiés par l'ATIH. Vérifiez chaque année qu'une "
            "nouvelle version ne modifie pas le format ou les classes de distance."
        ).classes("text-xs text-slate-500")
