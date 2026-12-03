"""Couche applicative : authentification, saisie contrôlée, génération du fichier.

C'est ici que se croisent les trois autres modules : la base SQLite (bdd),
l'export des séjours (sejours) et le format ATIH (atih). L'interface NiceGUI ne
qu'appeler ces fonctions.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from . import atih, bdd, config, sejours, securite

# --------------------------------------------------------------------------
# Trajets effectués
# --------------------------------------------------------------------------

ALLER = "aller"
RETOUR = "retour"
ALLER_RETOUR = "aller_retour"
AUCUN = "aucun"          # aucun trajet avec le patient : rien à déclarer
INCOMPLET = ""           # l'utilisateur n'a pas encore répondu

LIBELLES_TRAJETS = {
    ALLER: "Aller seul",
    RETOUR: "Retour seul",
    ALLER_RETOUR: "Aller et retour",
    AUCUN: "Aucun transport",
}

# Nombre de fois où la distance est comptée. Seuls comptent les trajets où le
# patient est effectivement présent dans le véhicule.
NB_TRAJETS = {ALLER: 1, RETOUR: 1, ALLER_RETOUR: 2, AUCUN: 0}

# Trajets pouvant être enregistrés, selon le forfait.
TRAJETS_AUTORISES = {
    "ST1": (ALLER,),                       # un transfert est un trajet simple
    "ST2": (ALLER_RETOUR,),                # forcément un aller-retour
    "ST3": (ALLER, RETOUR, ALLER_RETOUR),  # aller, retour, ou les deux
}


def trajets_effectues(
    code_forfait: str,
    aller_transporte: bool | None = None,
    retour_transporte: bool | None = None,
) -> str:
    """Déduit les trajets à facturer à partir des réponses de l'utilisateur.

    ST1 est un trajet simple et ST2 forcément un aller-retour : les réponses ne
    sont pas demandées. Pour ST3, on compte uniquement les trajets que le
    service a réellement assurés — si le patient est parti et revenu par ses
    propres moyens, il n'y a aucun forfait à déclarer.
    """
    code = (code_forfait or "").strip().upper()
    if code == "ST1":
        return ALLER
    if code == "ST2":
        return ALLER_RETOUR
    if code != "ST3":
        return INCOMPLET
    if aller_transporte is None or retour_transporte is None:
        return INCOMPLET
    if aller_transporte and retour_transporte:
        return ALLER_RETOUR
    if aller_transporte:
        return ALLER
    if retour_transporte:
        return RETOUR
    return AUCUN


class ErreurSaisie(Exception):
    """Donnée saisie refusée par les contrôles de cohérence."""


# --------------------------------------------------------------------------
# Export des séjours : chargement et mise en cache
# --------------------------------------------------------------------------

@dataclass
class EtatExport:
    base: sejours.BaseSejours | None = None
    erreur: str = ""
    chemin: Path | None = None

    @property
    def disponible(self) -> bool:
        return self.base is not None

    @property
    def perime(self) -> bool:
        return self.base is not None and self.base.perime


_etat = EtatExport()
_mtime_charge: float | None = None


def exports_disponibles() -> list[Path]:
    """Les exports de séjours présents dans le dossier de travail.

    Du plus récent au plus ancien. Aucun nom n'est imposé : la DSI dépose le
    fichier qu'elle produit, et c'est sa date de modification qui fait foi. Les
    fichiers produits par le programme étant rangés dans un sous-dossier, ils
    ne peuvent pas être pris pour un export.
    """
    try:
        dossier = config.dossier_donnees()
    except config.EmplacementIndisponible:
        return []
    trouves: list[tuple[float, Path]] = []
    try:
        for fichier in dossier.glob(config.MOTIF_EXPORT):
            try:
                trouves.append((fichier.stat().st_mtime, fichier))
            except OSError:  # fichier disparu entre le parcours et la lecture
                continue
    except OSError:
        return []
    trouves.sort(key=lambda trouve: (trouve[0], trouve[1].name), reverse=True)
    return [fichier for _, fichier in trouves]


def fichier_export() -> Path | None:
    """L'export retenu : le plus récent du dossier de travail."""
    disponibles = exports_disponibles()
    return disponibles[0] if disponibles else None


def finess() -> str:
    return bdd.lire_parametre(bdd.CLE_FINESS)


def etablissement() -> str:
    return bdd.lire_parametre(bdd.CLE_ETABLISSEMENT)


def configuration_complete() -> bool:
    """Le seul paramètre indispensable est désormais le FINESS.

    L'export n'est plus un réglage : il est dans le dossier de travail ou il
    n'y est pas. Son absence est signalée à part, au moment précis où elle
    empêche un contrôle.
    """
    return bool(finess())


def charger_export(force: bool = False) -> EtatExport:
    """Charge l'export des séjours, en le rechargeant s'il a été remplacé.

    L'export étant produit deux fois par jour, cette fonction est appelée au
    lancement du programme puis avant chaque contrôle de présence : le
    programme travaille ainsi toujours sur la version la plus récente du
    fichier présente dans le dossier de travail.
    """
    global _etat, _mtime_charge

    try:
        dossier = config.dossier_donnees()
    except config.EmplacementIndisponible as exc:
        _etat = EtatExport(erreur=str(exc))
        _mtime_charge = None
        return _etat

    fichier = fichier_export()
    if fichier is None:
        _etat = EtatExport(
            erreur=(
                "Aucun export des séjours dans le dossier de travail. Le fichier "
                f".csv produit par le logiciel de gestion des patients doit être "
                f"déposé dans {dossier}."
            )
        )
        _mtime_charge = None
        return _etat

    try:
        mtime = fichier.stat().st_mtime
    except OSError as exc:
        _etat = EtatExport(erreur=f"Export illisible : {exc}", chemin=fichier)
        _mtime_charge = None
        return _etat

    inchange = (
        not force
        and _etat.base is not None
        and _mtime_charge == mtime
        and _etat.base.chemin == fichier
    )
    if inchange:
        return _etat

    try:
        base = sejours.charger(fichier)
    except sejours.ErreurExport as exc:
        _etat = EtatExport(erreur=str(exc), chemin=fichier)
        _mtime_charge = None
        return _etat

    _etat = EtatExport(base=base, chemin=fichier)
    _mtime_charge = mtime
    bdd.journaliser(
        "export_charge",
        f"{len(base.patients)} patient(s), {base.lignes_lues} ligne(s), "
        f"fichier du {base.horodatage_fichier:%d/%m/%Y %H:%M}",
    )
    return _etat


def etat_export() -> EtatExport:
    return _etat


# --------------------------------------------------------------------------
# Authentification
# --------------------------------------------------------------------------

@dataclass
class Compte:
    login: str
    est_admin: bool
    doit_changer_mdp: bool


class ErreurAuthentification(Exception):
    pass


def creer_administrateur_initial(login: str, mot_de_passe: str) -> Compte:
    """Premier lancement : le compte créé est l'administrateur."""
    if not bdd.premier_lancement():
        raise ErreurAuthentification("Un compte existe déjà.")
    login = securite.nettoyer_login(login)
    if not securite.login_valide(login):
        raise ErreurAuthentification(
            "Identifiant invalide : 3 à 32 caractères, lettres, chiffres, point, "
            "tiret ou tiret bas."
        )
    erreurs = securite.controler_politique(mot_de_passe, login)
    if erreurs:
        raise ErreurAuthentification("Le mot de passe doit comporter " + ", ".join(erreurs) + ".")
    mdp_hash, sel = securite.hacher(mot_de_passe)
    bdd.creer_utilisateur(login, mdp_hash, sel, est_admin=True, doit_changer_mdp=False)
    bdd.journaliser("creation_admin", f"Compte administrateur « {login} » créé.", login)
    return Compte(login=login, est_admin=True, doit_changer_mdp=False)


def authentifier(login: str, mot_de_passe: str) -> Compte:
    login = securite.nettoyer_login(login)
    utilisateur = bdd.utilisateur_par_login(login)
    message = "Identifiant ou mot de passe incorrect."
    if utilisateur is None:
        raise ErreurAuthentification(message)
    if not securite.verifier(mot_de_passe, utilisateur["mdp_hash"], utilisateur["sel"]):
        bdd.journaliser("connexion_refusee", "Mot de passe incorrect.", login)
        raise ErreurAuthentification(message)
    if not utilisateur["actif"]:
        raise ErreurAuthentification("Ce compte a été désactivé par l'administrateur.")
    bdd.enregistrer_connexion(login)
    bdd.journaliser("connexion", "Connexion réussie.", login)
    return Compte(
        login=login,
        est_admin=bool(utilisateur["est_admin"]),
        doit_changer_mdp=bool(utilisateur["doit_changer_mdp"]),
    )


def changer_mot_de_passe(login: str, ancien: str, nouveau: str, confirmation: str) -> None:
    utilisateur = bdd.utilisateur_par_login(login)
    if utilisateur is None:
        raise ErreurAuthentification("Compte introuvable.")
    if not securite.verifier(ancien, utilisateur["mdp_hash"], utilisateur["sel"]):
        raise ErreurAuthentification("Le mot de passe actuel est incorrect.")
    if nouveau != confirmation:
        raise ErreurAuthentification("Les deux nouveaux mots de passe ne sont pas identiques.")
    if nouveau == ancien:
        raise ErreurAuthentification("Le nouveau mot de passe doit être différent de l'ancien.")
    erreurs = securite.controler_politique(nouveau, login)
    if erreurs:
        raise ErreurAuthentification("Le mot de passe doit comporter " + ", ".join(erreurs) + ".")
    mdp_hash, sel = securite.hacher(nouveau)
    bdd.changer_mot_de_passe(login, mdp_hash, sel)
    bdd.journaliser("changement_mdp", "Mot de passe modifié.", login)


def creer_utilisateur(login: str, par: str, admin: bool = False) -> str:
    """Crée un compte avec le mot de passe par défaut. Renvoie ce mot de passe."""
    login = securite.nettoyer_login(login)
    if not securite.login_valide(login):
        raise ErreurAuthentification(
            "Identifiant invalide : 3 à 32 caractères, lettres, chiffres, point, "
            "tiret ou tiret bas."
        )
    if bdd.utilisateur_par_login(login) is not None:
        raise ErreurAuthentification(f"L'identifiant « {login} » existe déjà.")
    mdp_hash, sel = securite.hacher(config.MDP_PAR_DEFAUT)
    bdd.creer_utilisateur(login, mdp_hash, sel, est_admin=admin, doit_changer_mdp=True)
    bdd.journaliser("creation_utilisateur", f"Compte « {login} » créé.", par)
    return config.MDP_PAR_DEFAUT


def reinitialiser_mot_de_passe(login: str, par: str) -> str:
    if bdd.utilisateur_par_login(login) is None:
        raise ErreurAuthentification("Compte introuvable.")
    mdp_hash, sel = securite.hacher(config.MDP_PAR_DEFAUT)
    bdd.reinitialiser_mot_de_passe(login, mdp_hash, sel)
    bdd.journaliser("reinitialisation_mdp", f"Mot de passe de « {login} » réinitialisé.", par)
    return config.MDP_PAR_DEFAUT


def definir_actif(login: str, actif: bool, par: str) -> None:
    utilisateur = bdd.utilisateur_par_login(login)
    if utilisateur is None:
        raise ErreurAuthentification("Compte introuvable.")
    if not actif and utilisateur["est_admin"] and bdd.nombre_admins_actifs() <= 1:
        raise ErreurAuthentification(
            "Impossible de désactiver le dernier administrateur actif."
        )
    bdd.definir_actif(login, actif)
    etat = "réactivé" if actif else "désactivé"
    bdd.journaliser("statut_utilisateur", f"Compte « {login} » {etat}.", par)


# --------------------------------------------------------------------------
# Paramétrage (administrateur)
# --------------------------------------------------------------------------

def enregistrer_parametres(
    numero_finess: str, nom_etablissement: str, par: str
) -> None:
    try:
        numero_finess = atih.normaliser_finess(numero_finess)
    except atih.ErreurFormat as exc:
        raise ErreurSaisie(str(exc)) from None
    bdd.ecrire_parametre(bdd.CLE_FINESS, numero_finess)
    bdd.ecrire_parametre(bdd.CLE_ETABLISSEMENT, (nom_etablissement or "").strip())
    bdd.journaliser("parametrage", f"FINESS {numero_finess}.", par)


# --------------------------------------------------------------------------
# Dossier de travail
# --------------------------------------------------------------------------

TEMOIN_ECRITURE = ".transcomp_ecriture"


def controler_dossier_travail(chemin: str) -> Path:
    """Vérifie qu'un dossier peut servir de dossier de travail, et le prépare.

    Tout est contrôlé ici, et une bonne fois : c'est le dernier moment où l'on
    peut encore dire à l'administrateur ce qui cloche. Le dossier est créé s'il
    manque, mais rien n'est encore mémorisé — l'appelant peut donc montrer ce
    qu'il a trouvé avant de rendre le choix définitif.
    """
    chemin = (chemin or "").strip().strip('"')
    if not chemin:
        raise ErreurSaisie("Indiquez le dossier de travail.")
    try:
        dossier = Path(chemin).expanduser()
    except OSError as exc:
        raise ErreurSaisie(f"Chemin inutilisable : {exc}") from None
    if not dossier.is_absolute():
        raise ErreurSaisie(
            f"« {dossier} » n'est pas un chemin complet. Indiquez-le depuis la "
            "lettre de lecteur ou depuis le nom du serveur."
        )

    if not dossier.exists():
        # Le programme veut bien créer le dossier, mais pas toute une
        # arborescence : une faute de frappe dans le chemin du partage
        # fabriquerait sinon un dossier fantôme là où personne ne le cherche.
        try:
            parent_absent = not dossier.parent.is_dir()
        except OSError as exc:
            raise ErreurSaisie(f"Dossier inaccessible : {exc}") from None
        if parent_absent:
            raise ErreurSaisie(
                f"« {dossier.parent} » n'existe pas ou ne répond pas. Vérifiez le "
                "chemin : le programme ne crée que le dernier dossier."
            )
        try:
            dossier.mkdir()
        except OSError as exc:
            raise ErreurSaisie(f"Impossible de créer « {dossier} » : {exc}") from None
    elif not dossier.is_dir():
        raise ErreurSaisie(f"« {dossier} » est un fichier, pas un dossier.")

    # Un partage réseau peut être visible et refuser l'écriture. Mieux vaut le
    # découvrir maintenant qu'au premier transport enregistré.
    temoin = dossier / TEMOIN_ECRITURE
    try:
        temoin.write_text("", encoding="utf-8")
        temoin.unlink()
    except OSError as exc:
        raise ErreurSaisie(
            f"Le dossier « {dossier} » est accessible mais n'accepte pas "
            f"l'écriture : {exc}"
        ) from None

    return dossier


def definir_dossier_travail(chemin: str) -> Path:
    """Contrôle un dossier de travail puis le mémorise pour les lancements suivants."""
    dossier = controler_dossier_travail(chemin)
    config.definir_emplacement(dossier)
    return dossier


def base_existante(dossier: Path) -> bool:
    """Le dossier contient-il déjà un recueil TransComp ?"""
    try:
        return (dossier / config.NOM_BDD).is_file()
    except OSError:
        return False


# --------------------------------------------------------------------------
# Reprise d'un recueil déjà présent
# --------------------------------------------------------------------------

@dataclass
class Reprise:
    """Ce qui a été retrouvé dans un dossier de travail déjà utilisé."""
    comptes: int
    transports: int
    debut: dt.date | None
    fin: dt.date | None
    generations: int
    etablissement: str
    finess: str


_reprise: Reprise | None = None


def noter_reprise() -> Reprise:
    """Relève ce que contient le recueil qui vient d'être repris.

    Appelé juste après l'ouverture d'une base déjà peuplée : le résumé sera
    affiché une fois, sur l'écran suivant, pour que l'utilisateur sache que
    rien n'a été perdu.
    """
    global _reprise
    debut, fin = bdd.periode_couverte()
    _reprise = Reprise(
        comptes=bdd.nombre_utilisateurs(),
        transports=bdd.compter_transports(),
        debut=dt.date.fromisoformat(debut) if debut else None,
        fin=dt.date.fromisoformat(fin) if fin else None,
        generations=bdd.nombre_generations(),
        etablissement=etablissement(),
        finess=finess(),
    )
    return _reprise


def reprise_en_attente() -> Reprise | None:
    """Renvoie le résumé de la dernière reprise, et l'oublie.

    Une fois montré, le message n'a plus de raison de revenir : il annonce un
    évènement, pas un état.
    """
    global _reprise
    resume, _reprise = _reprise, None
    return resume


# --------------------------------------------------------------------------
# Saisie d'un transport
# --------------------------------------------------------------------------

@dataclass
class Apercu:
    """Résultat des contrôles, avant enregistrement."""
    patient: sejours.Patient
    sejour: sejours.Sejour
    date_transport: dt.date
    code_forfait: str
    trajets: str
    distance_simple: float
    km_total: float
    classe: atih.ClasseDistance
    ligne_atih: str
    doublons: list


def controler_saisie(
    numero_sejour: str,
    date_transport: dt.date | None,
    code_forfait: str,
    trajets: str,
    distance_simple: float | str | None,
) -> Apercu:
    """Applique tous les contrôles de cohérence et prépare la ligne ATIH.

    Lève ErreurSaisie au premier refus, avec un message explicite destiné à
    être affiché tel quel à l'utilisateur.
    """
    if not configuration_complete():
        raise ErreurSaisie(
            "Le numéro FINESS doit d'abord être renseigné par l'administrateur."
        )

    # Les contrôles suivent l'ordre des étapes de saisie, de façon que le
    # message affiché corresponde toujours à la première chose à corriger.

    # -- date ------------------------------------------------------------
    if date_transport is None:
        raise ErreurSaisie("La date du transport est obligatoire.")
    aujourdhui = dt.date.today()
    if date_transport > aujourdhui:
        raise ErreurSaisie(
            f"La date du transport ({date_transport:%d/%m/%Y}) est dans le futur."
        )
    limite = bdd.date_limite_conservation(aujourdhui)
    if date_transport < limite:
        raise ErreurSaisie(
            f"La date du transport ({date_transport:%d/%m/%Y}) est antérieure à la "
            f"période conservée par le programme (depuis le {limite:%d/%m/%Y})."
        )

    # -- patient présent -------------------------------------------------
    etat = charger_export()
    if not etat.disponible:
        raise ErreurSaisie(
            "Impossible de contrôler la présence du patient : " + etat.erreur
        )
    if not (numero_sejour or "").strip():
        raise ErreurSaisie("Aucun patient n'a été sélectionné.")
    controle = etat.base.controler(numero_sejour, date_transport)
    if not controle.ok:
        raise ErreurSaisie(controle.message)

    # -- forfait ---------------------------------------------------------
    if not (code_forfait or "").strip():
        raise ErreurSaisie("Choisissez le type de transport : ST1, ST2 ou ST3.")
    try:
        code_forfait = atih.normaliser_forfait(code_forfait)
    except atih.ErreurFormat as exc:
        raise ErreurSaisie(str(exc)) from None

    # -- trajets ---------------------------------------------------------
    if trajets == AUCUN:
        raise ErreurSaisie(
            "Le patient s'est rendu à son domicile et en est revenu par ses "
            "propres moyens : aucun transport n'a été réalisé, il n'y a donc "
            "pas de forfait à déclarer."
        )
    if not (trajets or "").strip():
        if code_forfait == "ST3":
            raise ErreurSaisie(
                "Indiquez, pour l'aller puis pour le retour, si le patient a "
                "bénéficié d'un transport."
            )
        raise ErreurSaisie("Indiquez les trajets réellement effectués.")
    if trajets not in TRAJETS_AUTORISES[code_forfait]:
        autorises = ", ".join(
            LIBELLES_TRAJETS[t].lower() for t in TRAJETS_AUTORISES[code_forfait]
        )
        raise ErreurSaisie(
            f"Pour un forfait {code_forfait}, le trajet doit être : {autorises}."
        )

    # -- distance --------------------------------------------------------
    if distance_simple in (None, ""):
        raise ErreurSaisie("La distance est obligatoire.")
    try:
        distance = float(str(distance_simple).replace(",", "."))
    except ValueError:
        raise ErreurSaisie(
            f"« {distance_simple} » n'est pas une distance valide. "
            "Attendu : un nombre de kilomètres, par exemple 18 ou 12,5."
        ) from None
    # Le garde-fou porte sur la distance saisie, pas sur le total : sinon un
    # aller-retour serait refusé dès 1 000 km, avec un message citant une valeur
    # que l'utilisateur n'a jamais tapée.
    if distance <= 0:
        raise ErreurSaisie("La distance doit être strictement supérieure à 0 km.")
    if distance > atih.KM_MAXI:
        raise ErreurSaisie(
            f"{distance:g} km : la distance d'un trajet doit rester inférieure "
            f"à {atih.KM_MAXI} km."
        )
    km_total = round(distance * NB_TRAJETS[trajets], 2)
    try:
        classe = atih.classe_distance(code_forfait, km_total)
    except atih.ErreurFormat as exc:
        raise ErreurSaisie(str(exc)) from None

    # -- ligne ATIH ------------------------------------------------------
    try:
        ligne = atih.construire_ligne(
            finess(), controle.patient.numero_sejour, date_transport, code_forfait, classe.code
        )
    except atih.ErreurFormat as exc:
        raise ErreurSaisie(str(exc)) from None

    doublons = bdd.doublons_potentiels(
        controle.patient.numero_sejour, date_transport, code_forfait
    )

    return Apercu(
        patient=controle.patient,
        sejour=controle.sejour,
        date_transport=date_transport,
        code_forfait=code_forfait,
        trajets=trajets,
        distance_simple=distance,
        km_total=km_total,
        classe=classe,
        ligne_atih=ligne,
        doublons=list(doublons),
    )


def enregistrer(apercu: Apercu, par: str, commentaire: str = "") -> int:
    """Enregistre un transport déjà contrôlé par controler_saisie()."""
    nb = NB_TRAJETS[apercu.trajets]
    km_aller = apercu.distance_simple if apercu.trajets in (ALLER, ALLER_RETOUR) else 0.0
    km_retour = apercu.distance_simple if apercu.trajets in (RETOUR, ALLER_RETOUR) else 0.0
    identifiant = bdd.enregistrer_transport(
        {
            "numero_sejour": apercu.patient.numero_sejour,
            "nom": atih.sans_accent_majuscules(apercu.patient.nom),
            "prenom": atih.sans_accent_majuscules(apercu.patient.prenom),
            "date_naissance": (
                apercu.patient.date_naissance.isoformat()
                if apercu.patient.date_naissance
                else None
            ),
            "date_transport": apercu.date_transport.isoformat(),
            "code_forfait": apercu.code_forfait,
            "trajets": apercu.trajets,
            "km_aller": km_aller,
            "km_retour": km_retour,
            "km_total": apercu.km_total,
            "classe_distance": apercu.classe.code,
            "commentaire": (commentaire or "").strip() or None,
            "cree_par": par,
            "cree_le": bdd.maintenant(),
        }
    )
    bdd.journaliser(
        "saisie_transport",
        f"Séjour {apercu.patient.numero_sejour}, {apercu.date_transport:%d/%m/%Y}, "
        f"{apercu.code_forfait}, {apercu.km_total:g} km ({nb} trajet(s)), "
        f"classe {apercu.classe.code}.",
        par,
    )
    return identifiant


def supprimer(identifiant: int, par: str) -> None:
    ligne = bdd.transport_par_id(identifiant)
    if ligne is None:
        raise ErreurSaisie("Ce transport n'existe plus.")
    bdd.supprimer_transport(identifiant)
    bdd.journaliser(
        "suppression_transport",
        f"Séjour {ligne['numero_sejour']}, {ligne['date_transport']}, {ligne['code_forfait']}.",
        par,
    )


# --------------------------------------------------------------------------
# Génération du fichier ATIH
# --------------------------------------------------------------------------

@dataclass
class Fichier:
    nom: str
    contenu: bytes
    sha256: str
    nb_lignes: int
    debut: dt.date
    fin: dt.date
    chemin: Path


def apercu_generation(aujourdhui: dt.date | None = None) -> tuple[dt.date, dt.date, int]:
    """Période qui sera couverte et nombre de transports concernés."""
    aujourdhui = aujourdhui or dt.date.today()
    debut, fin = atih.fenetre_export(aujourdhui)
    lignes = bdd.lister_transports(debut=debut, fin=fin)
    return debut, fin, len(lignes)


def _nom_disponible(nom: str) -> str:
    """Nom de fichier n'écrasant aucune génération précédente.

    Régénérer un même mois après correction est normal, mais le fichier déjà
    transmis doit rester sur le disque : son empreinte figure dans l'historique
    et peut être demandée lors d'un contrôle. On numérote donc les reprises.
    """
    dossier = config.dossier_exports()
    if not (dossier / nom).exists():
        return nom
    base = nom[: -len(".txt")] if nom.endswith(".txt") else nom
    for reprise in range(2, 1000):
        candidat = f"{base}_{reprise}.txt"
        if not (dossier / candidat).exists():
            return candidat
    raise ErreurSaisie(
        f"Trop de versions de {nom} dans le dossier des exports : faites le ménage."
    )


def generer_fichier(par: str, aujourdhui: dt.date | None = None) -> Fichier:
    """Produit le fichier .txt au format ATIH et le range dans exports/."""
    if not configuration_complete():
        raise ErreurSaisie(
            "Le numéro FINESS doit être renseigné par l'administrateur avant "
            "toute génération."
        )
    aujourdhui = aujourdhui or dt.date.today()
    debut, fin = atih.fenetre_export(aujourdhui)
    numero_finess = finess()

    enregistrements = bdd.lister_transports(debut=debut, fin=fin)
    if not enregistrements:
        raise ErreurSaisie(
            f"Aucun transport enregistré entre le {debut:%d/%m/%Y} et le "
            f"{fin:%d/%m/%Y} : il n'y a rien à générer."
        )

    # Tri chronologique croissant pour un fichier lisible.
    enregistrements = sorted(
        enregistrements, key=lambda r: (r["date_transport"], r["numero_sejour"], r["id"])
    )
    lignes = [
        atih.construire_ligne(
            numero_finess,
            r["numero_sejour"],
            dt.date.fromisoformat(r["date_transport"]),
            r["code_forfait"],
            r["classe_distance"],
        )
        for r in enregistrements
    ]

    contenu = atih.construire_fichier(lignes)
    empreinte = atih.empreinte_sha256(contenu)
    nom = _nom_disponible(atih.nom_fichier(numero_finess, debut, fin))

    chemin = config.dossier_exports() / nom
    chemin.write_bytes(contenu)
    (chemin.with_suffix(".txt.sha256")).write_text(
        f"{empreinte} *{nom}\n", encoding="utf-8"
    )

    bdd.enregistrer_generation(
        genere_par=par,
        finess=numero_finess,
        debut=debut,
        fin=fin,
        nb_lignes=len(lignes),
        nom_fichier=nom,
        sha256=empreinte,
    )
    bdd.journaliser(
        "generation_fichier",
        f"{nom} — {len(lignes)} ligne(s) du {debut:%d/%m/%Y} au {fin:%d/%m/%Y} "
        f"— SHA-256 {empreinte}",
        par,
    )
    return Fichier(
        nom=nom,
        contenu=contenu,
        sha256=empreinte,
        nb_lignes=len(lignes),
        debut=debut,
        fin=fin,
        chemin=chemin,
    )


# --------------------------------------------------------------------------
# Démarrage
# --------------------------------------------------------------------------

_probleme_demarrage = ""


def demarrer() -> str:
    """Initialisations faites une fois, au lancement du programme.

    Renvoie une chaîne vide si tout s'est bien passé, sinon le message à
    montrer. Un dossier de travail absent ou injoignable n'est pas traité comme
    un plantage : c'est une situation normale au premier lancement, et
    rattrapable le jour où un partage ne répond plus. L'interface propose alors
    d'en désigner un autre au lieu de laisser l'utilisateur devant un programme
    muet.
    """
    global _probleme_demarrage

    probleme = config.probleme_emplacement()
    if not probleme:
        try:
            bdd.initialiser()
            supprimes = bdd.purger()
            if supprimes:
                bdd.journaliser(
                    "purge",
                    f"{supprimes} transport(s) hors fenêtre de conservation "
                    "supprimé(s).",
                )
            charger_export(force=True)
        except (OSError, sqlite3.Error) as exc:
            # Dossier devenu inaccessible, base verrouillée ou abîmée. Tout
            # autre incident est un défaut du programme : on le laisse remonter.
            probleme = (
                f"Le dossier de travail répond, mais la base « {config.NOM_BDD} » "
                f"n'a pas pu être ouverte : {exc}"
            )
    _probleme_demarrage = probleme
    return probleme


def probleme_demarrage() -> str:
    """Ce qui empêche le programme de fonctionner, ou une chaîne vide."""
    return _probleme_demarrage
