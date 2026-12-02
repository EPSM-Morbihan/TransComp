"""Lecture de l'export des séjours (fichier des patients présents).

L'export est produit par le logiciel de gestion administrative des patients,
deux fois par jour à douze heures d'intervalle. Il doit contenir les colonnes
suivantes :

    IEP (n°) | Patient | Date de naissance | Fin de séjour | Début de séjour

Le lecteur est volontairement tolérant sur la forme du fichier : un export
produit par un autre outil, ou dont le format bouge entre deux versions, reste
exploitable sans modification du programme.

* séparateur tabulation ou point-virgule (détecté automatiquement) ;
* encodage UTF-8 (avec ou sans BOM) ou Windows-1252 ;
* colonne d'identifiant intitulée « IEP » ou « IPP ».

La colonne « Patient » contient le nom et le prénom dans un seul champ, sous la
forme « NOM Prénom » : le nom est en majuscules, le prénom ne porte une
majuscule que sur sa première lettre. Le découpage s'appuie sur cette règle.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import config

SEPARATEURS = ("\t", ";", ",")
ENCODAGES = ("utf-8-sig", "cp1252", "latin-1")

# Valeurs qui remplacent parfois l'identifiant dans l'export et qu'il faut écarter.
IDENTIFIANTS_INVALIDES = {"", "doublon", "doublons", "null", "none", "n/a", "-"}


class ErreurExport(Exception):
    """L'export des séjours est introuvable, illisible ou mal formé."""


# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

def normaliser(texte: str) -> str:
    """Majuscules, sans accent, espaces réduits — pour comparer deux libellés."""
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = texte.upper()
    texte = re.sub(r"[^A-Z0-9]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def _entete(texte: str) -> str:
    return normaliser(texte).replace(" ", "")


def cle_identifiant(texte: str) -> str:
    """Clé de recherche d'un IEP.

    Volontairement peu agressive : l'IEP doit être transmis à l'ATIH exactement
    tel qu'il figure dans le RPS. On se contente donc de supprimer les espaces
    de bordure et de passer en majuscules, sans toucher aux zéros de tête ni
    aux tirets (ex. « HPA-230914001 »).
    """
    return (texte or "").strip().upper()


def separer_nom_prenom(patient: str) -> tuple[str, str]:
    """Découpe « NOM Prénom » en (nom, prénom).

    Les mots entièrement en majuscules forment le nom, le reste le prénom. Cela
    gère les noms composés : « BILLARD DE LA MOTTE Vincent », « AL DOURJ Ibrahim ».
    """
    mots = (patient or "").split()
    nom_mots: list[str] = []
    index = 0
    for index, mot in enumerate(mots):
        lettres = [c for c in unicodedata.normalize("NFKD", mot) if c.isalpha()]
        if lettres and all(c.isupper() for c in lettres):
            nom_mots.append(mot)
        else:
            break
    else:
        index = len(mots)
    return " ".join(nom_mots), " ".join(mots[index:])


def _lire_date(valeur: str) -> dt.datetime | None:
    """Lit une date au format ISO (« 2026-04-30T09:00:00 ») ou JJ/MM/AAAA."""
    brut = (valeur or "").strip()
    if not brut:
        return None
    try:
        return dt.datetime.fromisoformat(brut)
    except ValueError:
        pass
    for motif in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(brut, motif)
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------
# Modèle
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Sejour:
    iep: str
    patient: str
    nom: str
    prenom: str
    identite_normalisee: str
    date_naissance: dt.date | None
    debut: dt.datetime | None
    fin: dt.datetime | None
    ligne: int

    def couvre(self, jour: dt.date) -> bool:
        """Le séjour est-il en cours le jour indiqué ?"""
        if self.debut is None:
            return False
        if self.debut.date() > jour:
            return False
        if self.fin is not None and self.fin.date() < jour:
            return False
        return True

    @property
    def en_cours(self) -> bool:
        return self.debut is not None and self.fin is None

    def libelle_periode(self) -> str:
        if self.debut is None:
            return "séjour sans date de début"
        debut = f"{self.debut:%d/%m/%Y}"
        if self.fin is None:
            return f"séjour commencé le {debut}, toujours en cours"
        return f"séjour du {debut} au {self.fin:%d/%m/%Y}"


@dataclass(frozen=True)
class Patient:
    """Une identité (un IEP) et l'ensemble de ses séjours."""
    iep: str
    nom: str
    prenom: str
    date_naissance: dt.date | None
    sejours: tuple[Sejour, ...]

    @property
    def nom_complet(self) -> str:
        return f"{self.nom} {self.prenom}".strip()

    def libelle(self) -> str:
        ddn = f"{self.date_naissance:%d/%m/%Y}" if self.date_naissance else "date de naissance inconnue"
        return f"{self.nom_complet} — né-e le {ddn} — IEP {self.iep}"

    def sejour_couvrant(self, jour: dt.date) -> Sejour | None:
        candidats = [s for s in self.sejours if s.couvre(jour)]
        if not candidats:
            return None
        # En cas de chevauchement, on retient le séjour commencé le plus tard.
        return max(candidats, key=lambda s: s.debut or dt.datetime.min)


# --------------------------------------------------------------------------
# Résultat d'un contrôle de présence
# --------------------------------------------------------------------------

PATIENT_INCONNU = "patient_inconnu"
NON_PRESENT = "non_present"
PRESENT = "present"


@dataclass(frozen=True)
class Controle:
    statut: str
    message: str
    patient: Patient | None = None
    sejour: Sejour | None = None

    @property
    def ok(self) -> bool:
        return self.statut == PRESENT


# --------------------------------------------------------------------------
# Base chargée en mémoire
# --------------------------------------------------------------------------

@dataclass
class BaseSejours:
    chemin: Path
    horodatage_fichier: dt.datetime
    charge_le: dt.datetime
    colonne_identifiant: str
    separateur: str
    encodage: str
    patients: dict[str, Patient] = field(default_factory=dict)
    lignes_lues: int = 0
    lignes_ignorees: list[str] = field(default_factory=list)

    # -- fraîcheur ---------------------------------------------------------

    @property
    def age(self) -> dt.timedelta:
        return dt.datetime.now() - self.horodatage_fichier

    @property
    def perime(self) -> bool:
        return self.age > dt.timedelta(hours=config.EXPORT_PERIME_HEURES)

    def libelle_fraicheur(self) -> str:
        heures = self.age.total_seconds() / 3600
        horodatage = f"{self.horodatage_fichier:%d/%m/%Y à %H:%M}"
        if heures < 1:
            anciennete = "il y a moins d'une heure"
        elif heures < 48:
            anciennete = f"il y a {int(heures)} h"
        else:
            anciennete = f"il y a {int(heures // 24)} jours"
        return f"Export du {horodatage} ({anciennete})"

    # -- recherche ---------------------------------------------------------

    def par_iep(self, iep: str) -> Patient | None:
        return self.patients.get(cle_identifiant(iep))

    def rechercher(
        self,
        nom: str = "",
        prenom: str = "",
        date_naissance: dt.date | None = None,
    ) -> list[Patient]:
        """Recherche par identité. Tous les mots saisis doivent être retrouvés."""
        mots = [m for m in (normaliser(nom) + " " + normaliser(prenom)).split() if m]
        if not mots and date_naissance is None:
            return []
        resultats: list[Patient] = []
        for patient in self.patients.values():
            if date_naissance is not None and patient.date_naissance != date_naissance:
                continue
            identite = normaliser(f"{patient.nom} {patient.prenom}")
            presents = identite.split()
            if all(any(p.startswith(mot) for p in presents) for mot in mots):
                resultats.append(patient)
        resultats.sort(key=lambda p: (p.nom, p.prenom, p.iep))
        return resultats

    # -- contrôle de présence ---------------------------------------------

    def controler(self, iep: str, jour: dt.date) -> Controle:
        """Vérifie qu'un séjour est en cours pour cet IEP à la date du transport."""
        patient = self.par_iep(iep)
        if patient is None:
            return Controle(
                PATIENT_INCONNU,
                f"Aucun patient ne correspond à l'IEP {iep} dans l'export des séjours.",
            )
        sejour = patient.sejour_couvrant(jour)
        if sejour is None:
            periodes = [s.libelle_periode() for s in patient.sejours if s.debut]
            detail = ""
            if periodes:
                apercu = " ; ".join(periodes[-3:])
                detail = f" Séjours connus : {apercu}."
            return Controle(
                NON_PRESENT,
                f"{patient.nom_complet} n'était pas hospitalisé-e le "
                f"{jour:%d/%m/%Y}.{detail}",
                patient=patient,
            )
        return Controle(
            PRESENT,
            f"{patient.nom_complet} était hospitalisé-e le {jour:%d/%m/%Y} "
            f"({sejour.libelle_periode()}).",
            patient=patient,
            sejour=sejour,
        )


# --------------------------------------------------------------------------
# Chargement du fichier
# --------------------------------------------------------------------------

def _lire_texte(chemin: Path) -> tuple[str, str]:
    donnees = chemin.read_bytes()
    for encodage in ENCODAGES:
        try:
            return donnees.decode(encodage), encodage
        except UnicodeDecodeError:
            continue
    raise ErreurExport(
        "Impossible de lire l'export : encodage non reconnu "
        "(UTF-8 et Windows-1252 ont été essayés)."
    )


def _detecter_separateur(ligne_entete: str) -> str:
    comptes = {sep: ligne_entete.count(sep) for sep in SEPARATEURS}
    meilleur = max(comptes, key=lambda s: comptes[s])
    if comptes[meilleur] == 0:
        raise ErreurExport(
            "La première ligne de l'export ne contient aucun séparateur "
            "(tabulation ou point-virgule attendu)."
        )
    return meilleur


def _reperer_colonnes(entetes: list[str]) -> tuple[dict[str, int], str]:
    """Associe chaque colonne attendue à son indice."""
    normalises = [_entete(e) for e in entetes]
    index: dict[str, int] = {}
    nom_identifiant = ""

    for position, entete in enumerate(normalises):
        if "IEP" in entete and "identifiant" not in index:
            index["identifiant"] = position
            nom_identifiant = "IEP"
    if "identifiant" not in index:
        for position, entete in enumerate(normalises):
            if "IPP" in entete:
                index["identifiant"] = position
                nom_identifiant = "IPP"
                break

    for position, entete in enumerate(normalises):
        if "PATIENT" in entete and "patient" not in index:
            index["patient"] = position
        elif "NAISSANCE" in entete and "naissance" not in index:
            index["naissance"] = position
        elif "FIN" in entete and "SEJOUR" in entete and "fin" not in index:
            index["fin"] = position
        elif "DEBUT" in entete and "SEJOUR" in entete and "debut" not in index:
            index["debut"] = position

    manquantes = [
        libelle
        for cle, libelle in (
            ("identifiant", "IEP (n°)"),
            ("patient", "Patient"),
            ("naissance", "Date de naissance"),
            ("fin", "Fin de séjour"),
            ("debut", "Début de séjour"),
        )
        if cle not in index
    ]
    if manquantes:
        raise ErreurExport(
            "Colonnes absentes de l'export : "
            + ", ".join(manquantes)
            + ". Colonnes trouvées : "
            + ", ".join(e.strip() for e in entetes if e.strip())
            + "."
        )
    return index, nom_identifiant


def charger(chemin: str | Path) -> BaseSejours:
    """Charge l'export des séjours et construit l'index des patients."""
    chemin = Path(chemin).expanduser()
    if not chemin.exists():
        raise ErreurExport(f"Fichier introuvable : {chemin}")
    if not chemin.is_file():
        raise ErreurExport(f"Le chemin indiqué n'est pas un fichier : {chemin}")

    texte, encodage = _lire_texte(chemin)
    lignes = texte.splitlines()
    if not lignes:
        raise ErreurExport("L'export est vide.")

    separateur = _detecter_separateur(lignes[0])
    lecteur = csv.reader(lignes, delimiter=separateur)
    entetes = next(lecteur)
    index, nom_identifiant = _reperer_colonnes(entetes)

    sejours_par_iep: dict[str, list[Sejour]] = {}
    identites: dict[str, tuple[str, str, dt.date | None]] = {}
    ignorees: list[str] = []
    lues = 0
    attendu = max(index.values()) + 1

    for numero, champs in enumerate(lecteur, start=2):
        if not any(c.strip() for c in champs):
            continue
        lues += 1
        if len(champs) < attendu:
            ignorees.append(f"ligne {numero} : {len(champs)} colonnes au lieu de {attendu}")
            continue

        brut = champs[index["identifiant"]].strip()
        cle = cle_identifiant(brut)
        if brut.lower() in IDENTIFIANTS_INVALIDES or not cle:
            ignorees.append(f"ligne {numero} : identifiant inexploitable ({brut!r})")
            continue

        patient = champs[index["patient"]].strip()
        nom, prenom = separer_nom_prenom(patient)
        naissance = _lire_date(champs[index["naissance"]])
        debut = _lire_date(champs[index["debut"]])
        fin = _lire_date(champs[index["fin"]])

        sejours_par_iep.setdefault(cle, []).append(
            Sejour(
                iep=brut,
                patient=patient,
                nom=nom,
                prenom=prenom,
                identite_normalisee=normaliser(patient),
                date_naissance=naissance.date() if naissance else None,
                debut=debut,
                fin=fin,
                ligne=numero,
            )
        )
        identites.setdefault(
            cle, (brut, nom, prenom, naissance.date() if naissance else None)
        )

    if not sejours_par_iep:
        raise ErreurExport(
            "L'export ne contient aucune ligne exploitable "
            f"({lues} ligne(s) lue(s), toutes écartées)."
        )

    patients = {
        cle: Patient(
            iep=identites[cle][0],
            nom=identites[cle][1],
            prenom=identites[cle][2],
            date_naissance=identites[cle][3],
            sejours=tuple(sorted(sejours, key=lambda s: s.debut or dt.datetime.min)),
        )
        for cle, sejours in sejours_par_iep.items()
    }

    return BaseSejours(
        chemin=chemin,
        horodatage_fichier=dt.datetime.fromtimestamp(chemin.stat().st_mtime),
        charge_le=dt.datetime.now(),
        colonne_identifiant=nom_identifiant,
        separateur={"\t": "tabulation", ";": "point-virgule", ",": "virgule"}[separateur],
        encodage=encodage,
        patients=patients,
        lignes_lues=lues,
        lignes_ignorees=ignorees,
    )
