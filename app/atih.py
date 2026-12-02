"""Format FICHCOMP Transports de l'ATIH (psychiatrie, secteur DAF/ex-OQN).

Référence : formats_psy2023.xlsx, onglet « FICHCOMP transports ».

Structure d'un enregistrement — 63 caractères, longueur fixe :

    Libellé                            Taille  Début  Fin
    Numéro FINESS d'inscription ePMSI      9      1     9
    Type de prestation (toujours « 17 »)   2     10    11
    N° administratif de séjour            20     12    31
    filler                                 9     32    40
    Date de transport aller (JJMMAAAA)     8     41    48
    Code forfait (ST1, ST2 ou ST3)         3     49    51
    Classe de distance                     2     52    53
    filler (usage futur)                  10     54    63

Exemple de ligne valide (n° administratif « XXXXXXXX ») :

    12345678917XXXXXXXX                     30042026ST101
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import unicodedata
from dataclasses import dataclass

LONGUEUR_LIGNE = 63
TYPE_PRESTATION = "17"

TAILLE_FINESS = 9
TAILLE_NUM_SEJOUR = 20
TAILLE_FILLER_1 = 9
TAILLE_DATE = 8
TAILLE_FORFAIT = 3
TAILLE_CLASSE = 2
TAILLE_FILLER_2 = 10

# Fin de ligne et encodage attendus par la chaîne de traitement ATIH.
FIN_DE_LIGNE = "\r\n"
ENCODAGE_FICHIER = "ascii"


# --------------------------------------------------------------------------
# Codes forfait
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Forfait:
    code: str
    titre: str
    description: str
    aller_retour: str


FORFAITS: dict[str, Forfait] = {
    "ST1": Forfait(
        code="ST1",
        titre="Transfert",
        description=(
            "Le transport concerne un-e patient-e transféré-e vers un hôpital ou une "
            "clinique pour une hospitalisation."
        ),
        aller_retour="Trajet simple (aller).",
    ),
    "ST2": Forfait(
        code="ST2",
        titre="Acte ou consultation externe",
        description=(
            "Le transport concerne un-e patient-e emmené-e pour une consultation ou un "
            "acte, en ville ou à l'hôpital."
        ),
        aller_retour="Il s'agit forcément d'un aller-retour.",
    ),
    "ST3": Forfait(
        code="ST3",
        titre="Permission",
        description=(
            "Le transport concerne un-e patient-e qui part et/ou revient de permission."
        ),
        aller_retour="Il peut s'agir d'un aller, d'un retour, ou des deux.",
    ),
}


# --------------------------------------------------------------------------
# Classes de distance
# --------------------------------------------------------------------------
# Bornes sous forme d'intervalles semi-ouverts [min, max[ , en kilomètres.
# Le barème €uro est celui de la notice ATIH-75-3-2021 (colonne psychiatrie),
# donné à titre indicatif : il n'intervient pas dans le fichier produit.

@dataclass(frozen=True)
class ClasseDistance:
    code: str
    mini: float
    maxi: float          # borne exclue ; float("inf") pour la dernière classe
    libelle: str
    valeur_psy_2021: float

    def contient(self, km: float) -> bool:
        return self.mini <= km < self.maxi


CLASSES_ST1: tuple[ClasseDistance, ...] = (
    ClasseDistance("01", 0, 25, "moins de 25 km", 64.15),
    ClasseDistance("02", 25, 75, "de 25 à moins de 75 km", 98.30),
    ClasseDistance("03", 75, 150, "de 75 à moins de 150 km", 179.43),
    ClasseDistance("04", 150, 300, "de 150 à moins de 300 km", 343.55),
    ClasseDistance("05", 300, float("inf"), "300 km et plus", 949.10),
)

CLASSES_ST2_ST3: tuple[ClasseDistance, ...] = (
    ClasseDistance("06", 0, 20, "moins de 20 km", 101.03),
    ClasseDistance("07", 20, 50, "de 20 à moins de 50 km", 110.30),
    ClasseDistance("08", 50, 120, "de 50 à moins de 120 km", 120.24),
    ClasseDistance("09", 120, float("inf"), "120 km et plus", 151.70),
)

# Distance maximale acceptée à la saisie (garde-fou contre les fautes de frappe).
KM_MAXI = 2000


class ErreurFormat(ValueError):
    """Donnée incompatible avec le format ATIH."""


def classes_pour(code_forfait: str) -> tuple[ClasseDistance, ...]:
    code = (code_forfait or "").strip().upper()
    if code == "ST1":
        return CLASSES_ST1
    if code in ("ST2", "ST3"):
        return CLASSES_ST2_ST3
    raise ErreurFormat(f"Code forfait inconnu : {code_forfait!r}")


def classe_distance(code_forfait: str, km: float) -> ClasseDistance:
    """Classe de distance ATIH correspondant à un nombre de kilomètres."""
    if km is None:
        raise ErreurFormat("La distance est obligatoire.")
    try:
        km = float(km)
    except (TypeError, ValueError):
        raise ErreurFormat("La distance doit être un nombre.") from None
    if km <= 0:
        raise ErreurFormat("La distance doit être strictement supérieure à 0 km.")
    # Le plafond KM_MAXI est un garde-fou de saisie : il porte sur la distance
    # tapée par l'utilisateur, pas sur le total multiplié par le nombre de
    # trajets. Il est donc contrôlé en amont, dans services.controler_saisie().
    for classe in classes_pour(code_forfait):
        if classe.contient(km):
            return classe
    raise ErreurFormat(f"Aucune classe de distance pour {km} km en {code_forfait}.")


# --------------------------------------------------------------------------
# Normalisation des zones alphanumériques
# --------------------------------------------------------------------------

def sans_accent_majuscules(texte: str) -> str:
    """Majuscules, sans accent ni signe diacritique."""
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return texte.upper().strip()


_NUM_SEJOUR_AUTORISE = re.compile(r"^[A-Z0-9 .*_/-]+$")


def normaliser_finess(finess: str) -> str:
    """Contrôle et met en forme le FINESS d'inscription ePMSI (9 caractères)."""
    brut = re.sub(r"\s+", "", finess or "")
    if not brut:
        raise ErreurFormat("Le numéro FINESS n'est pas renseigné.")
    if not brut.isdigit():
        raise ErreurFormat("Le numéro FINESS ne doit contenir que des chiffres.")
    if len(brut) > TAILLE_FINESS:
        raise ErreurFormat(f"Le numéro FINESS dépasse {TAILLE_FINESS} chiffres.")
    return brut.zfill(TAILLE_FINESS)


def normaliser_num_sejour(numero: str) -> str:
    """Contrôle et met en forme le n° administratif de séjour (IEP)."""
    brut = sans_accent_majuscules(numero)
    brut = re.sub(r"\s+", " ", brut).strip()
    if not brut:
        raise ErreurFormat("Le n° administratif de séjour n'est pas renseigné.")
    if len(brut) > TAILLE_NUM_SEJOUR:
        raise ErreurFormat(
            f"Le n° administratif de séjour dépasse {TAILLE_NUM_SEJOUR} caractères."
        )
    if not _NUM_SEJOUR_AUTORISE.match(brut):
        raise ErreurFormat(
            "Le n° administratif de séjour contient un caractère non autorisé."
        )
    return brut


def normaliser_forfait(code: str) -> str:
    valeur = sans_accent_majuscules(code)
    if valeur not in FORFAITS:
        raise ErreurFormat(f"Le code forfait doit être ST1, ST2 ou ST3 (reçu : {code!r}).")
    return valeur


def normaliser_classe(code: str) -> str:
    valeur = (code or "").strip()
    connues = {c.code for c in CLASSES_ST1} | {c.code for c in CLASSES_ST2_ST3}
    if valeur not in connues:
        raise ErreurFormat(f"Classe de distance inconnue : {code!r}.")
    return valeur


def formater_date(date: dt.date) -> str:
    """Date au format JJMMAAAA attendu par l'ATIH."""
    if isinstance(date, dt.datetime):
        date = date.date()
    if not isinstance(date, dt.date):
        raise ErreurFormat("Date de transport invalide.")
    return f"{date.day:02d}{date.month:02d}{date.year:04d}"


# --------------------------------------------------------------------------
# Construction d'une ligne
# --------------------------------------------------------------------------

def construire_ligne(
    finess: str,
    num_sejour: str,
    date_transport: dt.date,
    code_forfait: str,
    classe: str,
) -> str:
    """Construit l'enregistrement de 63 caractères correspondant à un transport."""
    forfait = normaliser_forfait(code_forfait)
    classe = normaliser_classe(classe)
    # Cohérence entre le forfait et la plage de classes autorisée
    if classe not in {c.code for c in classes_pour(forfait)}:
        raise ErreurFormat(
            f"La classe {classe} n'est pas autorisée pour un forfait {forfait}."
        )

    ligne = (
        normaliser_finess(finess)
        + TYPE_PRESTATION
        + normaliser_num_sejour(num_sejour).ljust(TAILLE_NUM_SEJOUR)
        + " " * TAILLE_FILLER_1
        + formater_date(date_transport)
        + forfait
        + classe
        + " " * TAILLE_FILLER_2
    )

    if len(ligne) != LONGUEUR_LIGNE:
        raise ErreurFormat(
            f"Ligne de {len(ligne)} caractères au lieu de {LONGUEUR_LIGNE}."
        )
    try:
        ligne.encode(ENCODAGE_FICHIER)
    except UnicodeEncodeError as exc:
        raise ErreurFormat(f"Caractère non autorisé dans la ligne : {exc}") from None
    return ligne


def decouper_ligne(ligne: str) -> dict[str, str]:
    """Inverse de construire_ligne : utile pour les contrôles et les tests."""
    bornes = [
        ("finess", 1, 9),
        ("type_prestation", 10, 11),
        ("num_sejour", 12, 31),
        ("filler_1", 32, 40),
        ("date_transport", 41, 48),
        ("code_forfait", 49, 51),
        ("classe_distance", 52, 53),
        ("filler_2", 54, 63),
    ]
    return {nom: ligne[debut - 1:fin] for nom, debut, fin in bornes}


# --------------------------------------------------------------------------
# Fenêtre d'export
# --------------------------------------------------------------------------

def dernier_jour_du_mois(annee: int, mois: int) -> dt.date:
    if mois == 12:
        return dt.date(annee, 12, 31)
    return dt.date(annee, mois + 1, 1) - dt.timedelta(days=1)


def fenetre_export(date_generation: dt.date) -> tuple[dt.date, dt.date]:
    """Période couverte par un fichier généré à une date donnée.

    Le recueil ATIH est mensuel et cumulatif sur l'année civile : le fichier
    produit un mois M contient tous les transports du 1er janvier au dernier
    jour du mois M-1.

    - Génération en janvier : l'année civile précédente est close, le fichier
      couvre du 1er janvier au 31 décembre de l'année précédente.
    - Génération les autres mois : du 1er janvier de l'année en cours au
      dernier jour du mois précédent.

    Exemples :
        14/10/2026 -> 01/01/2026 … 30/09/2026
        04/01/2027 -> 01/01/2026 … 31/12/2026
        17/02/2027 -> 01/01/2027 … 31/01/2027
    """
    if isinstance(date_generation, dt.datetime):
        date_generation = date_generation.date()
    if date_generation.month == 1:
        annee = date_generation.year - 1
        return dt.date(annee, 1, 1), dt.date(annee, 12, 31)
    annee = date_generation.year
    mois_fin = date_generation.month - 1
    return dt.date(annee, 1, 1), dernier_jour_du_mois(annee, mois_fin)


def nom_fichier(finess: str, debut: dt.date, fin: dt.date) -> str:
    """Nom du fichier .txt produit."""
    return (
        f"FICHCOMP_TRANSPORTS_{normaliser_finess(finess)}"
        f"_{debut.year}_M{fin.month:02d}.txt"
    )


def construire_fichier(lignes: list[str]) -> bytes:
    """Assemble les enregistrements en un fichier texte prêt à être transmis."""
    for numero, ligne in enumerate(lignes, start=1):
        if len(ligne) != LONGUEUR_LIGNE:
            raise ErreurFormat(
                f"Ligne {numero} : {len(ligne)} caractères au lieu de {LONGUEUR_LIGNE}."
            )
    contenu = "".join(ligne + FIN_DE_LIGNE for ligne in lignes)
    return contenu.encode(ENCODAGE_FICHIER)


def empreinte_sha256(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()
