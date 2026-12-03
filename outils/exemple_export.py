"""Fabrique un export des séjours de démonstration, entièrement inventé.

Le programme lit un export produit par le logiciel de gestion administrative
des patients. Ce fichier-là ne peut évidemment pas être versionné : il contient
l'identité de personnes hospitalisées. Ce module en fabrique un équivalent, de
même forme et de même variété, avec des identités qui n'existent pas.

Il sert à deux choses :

* produire `exemples/export_sejours_exemple.csv`, pour que quiconque récupère
  le programme voie à quoi doit ressembler l'export attendu ;
* fournir aux tests une base de patients dont les dates sont calculées par
  rapport au jour où ils tournent, plutôt que figées dans un fichier qui
  vieillirait et ferait échouer les contrôles au bout de quelques mois.

Usage :

    .venv/Scripts/python.exe outils/exemple_export.py [chemin.csv]
"""
from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

# Date de référence du fichier d'exemple versionné. Figée pour que deux
# régénérations donnent le même fichier, et que le dépôt ne bouge pas pour rien.
REFERENCE = dt.date(2026, 12, 1)

ENTETES = [
    "N° de séjour",
    "Patient",
    "Date de naissance",
    "Début de séjour",
    "Fin de séjour",
]
SEPARATEUR = ";"
ENCODAGE = "cp1252"

# Identités inventées. Le nom est en majuscules, le prénom en capitale
# initiale : c'est la règle sur laquelle s'appuie le découpage « NOM Prénom ».
# La liste couvre volontairement les cas qui cassent un découpage naïf — nom
# composé, particule, prénom composé, accents, nom très court.
IDENTITES = [
    ("MARCHAND Lucien", 1948),
    ("BERTHIER Solange", 1952),
    ("NOGUES Amandine", 1991),
    ("VAILLANT Jean-Baptiste", 1977),
    ("DELORME Édith", 1963),
    ("PASQUIER Maël", 2001),
    ("BRUNEL Josette", 1939),
    ("ESTEVES Rui", 1985),
    ("CHAMPENOIS Marie-Louise", 1944),
    ("GOUACHE Firmin", 1958),
    ("LE GOFF Annick", 1966),
    ("DE SAINT-MARTIN Blandine", 1972),
    ("BILLARD DE LA MOTTE Vincent", 1959),
    ("KOUASSI Adjoua", 1988),
    ("VAN HOUTTE Dirk", 1970),
    ("TRAN Minh", 1994),
    ("OULD SLIMANE Nadia", 1981),
    ("PY Renaud", 1996),
    ("HERVIEU Bérangère", 1975),
    ("CASTAGNE Théodore", 1932),
    ("MOUREAU Ghislaine", 1954),
    ("SENECHAL Anne-Sophie", 1986),
    ("DUBOURG Mathis", 2004),
    ("ROUSSELIER Odette", 1941),
    ("FABRE Noémie", 1999),
    ("GRANDJEAN Hubert", 1961),
    ("LAHAYE Christiane", 1949),
    ("BENKIRANE Youssef", 1983),
    ("POTTIER Maryvonne", 1957),
    ("SZYMANSKI Irena", 1968),
    ("CAVAILLES Gaspard", 1992),
    ("MONNIER Huguette", 1936),
    ("TEIXEIRA Carla", 1979),
    ("ABGRALL Gwenaëlle", 1973),
    ("REMY Côme", 2007),
    ("VILLENEUVE Pascale", 1965),
]


def _horodatage(jour: dt.date, heure: int = 9) -> str:
    """Les dates de l'export portent une heure : on garde ce format."""
    return f"{jour.isoformat()}T{heure:02d}:00:00"


def lignes(reference: dt.date | None = None) -> list[list[str]]:
    """Les lignes de l'export, dates calculées par rapport à `reference`.

    Un séjour ouvert (sans date de fin) couvre la date de référence et toutes
    celles qui suivent : le fichier reste donc exploitable indéfiniment, ce qui
    évite aux tests de dépendre du calendrier.
    """
    reference = reference or dt.date.today()
    rangs: list[list[str]] = []
    numero = 1000

    for rang, (identite, annee) in enumerate(IDENTITES):
        numero += 7
        numero_sejour = str(numero)
        naissance = _horodatage(dt.date(annee, 1 + rang % 12, 1 + rang % 28), 0)

        if rang % 3 == 0:
            # Séjour en cours : commencé il y a quelques jours à quelques mois,
            # sans date de fin. C'est le patient que l'on peut transporter.
            debut = reference - dt.timedelta(days=4 + rang * 9)
            rangs.append([numero_sejour, identite, naissance, _horodatage(debut), ""])
        elif rang % 3 == 1:
            # Séjour terminé, entièrement dans la fenêtre de conservation.
            debut = reference - dt.timedelta(days=210 + rang * 3)
            fin = reference - dt.timedelta(days=150 + rang * 3)
            rangs.append(
                [numero_sejour, identite, naissance, _horodatage(debut), _horodatage(fin, 16)]
            )
        else:
            # Patient connu de l'établissement, mais sans séjour daté : il ne
            # peut pas être transporté tant que l'export ne le situe pas.
            rangs.append([numero_sejour, identite, naissance, "", ""])

    # Un patient réhospitalisé : un séjour clos, puis un séjour en cours. Sert
    # à vérifier que c'est bien le séjour le plus récent qui est retenu.
    revenu = str(numero + 11)
    rangs.append([
        revenu, "QUEMENEUR Soazig", _horodatage(dt.date(1969, 3, 12), 0),
        _horodatage(reference - dt.timedelta(days=140)),
        _horodatage(reference - dt.timedelta(days=90), 11),
    ])
    rangs.append([
        revenu, "QUEMENEUR Soazig", _horodatage(dt.date(1969, 3, 12), 0),
        _horodatage(reference - dt.timedelta(days=12)), "",
    ])

    # Lignes que le programme doit écarter en les dénombrant, parce qu'un export
    # réel en contient toujours quelques-unes.
    rangs.append(["doublon", "ANONYME Inconnu", "", "", ""])
    rangs.append(["", "SANS IDENTIFIANT Personne", "", "", ""])
    rangs.append(["N/A", "NON RENSEIGNE Personne", "", "", ""])

    return rangs


def ecrire(chemin: str | Path, reference: dt.date | None = None) -> Path:
    """Écrit l'export de démonstration et renvoie son chemin."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding=ENCODAGE, newline="", errors="replace") as flux:
        graveur = csv.writer(flux, delimiter=SEPARATEUR, lineterminator="\r\n")
        graveur.writerow(ENTETES)
        graveur.writerows(lignes(reference))
    return chemin


def main() -> None:
    defaut = Path(__file__).resolve().parent.parent / "exemples" / "export_sejours_exemple.csv"
    chemin = Path(sys.argv[1]) if len(sys.argv) > 1 else defaut
    ecrire(chemin, REFERENCE)
    print(f"{chemin} — {len(lignes(REFERENCE))} ligne(s), référence {REFERENCE:%d/%m/%Y}")


if __name__ == "__main__":
    main()
