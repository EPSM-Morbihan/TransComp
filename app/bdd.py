"""Base de données SQLite : schéma, accès et purge glissante.

La base est volontairement minuscule (quelques milliers de lignes au plus).
Chaque opération ouvre sa propre connexion : c'est largement assez rapide ici
et cela évite tout problème de partage de connexion entre les tâches NiceGUI.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from . import config
from .atih import sans_accent_majuscules

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateurs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    login              TEXT    NOT NULL UNIQUE,
    mdp_hash           TEXT    NOT NULL,
    sel                TEXT    NOT NULL,
    est_admin          INTEGER NOT NULL DEFAULT 0,
    doit_changer_mdp   INTEGER NOT NULL DEFAULT 1,
    actif              INTEGER NOT NULL DEFAULT 1,
    cree_le            TEXT    NOT NULL,
    derniere_connexion TEXT
);

CREATE TABLE IF NOT EXISTS parametres (
    cle        TEXT PRIMARY KEY,
    valeur     TEXT NOT NULL,
    modifie_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_sejour             TEXT    NOT NULL,
    nom             TEXT    NOT NULL,
    prenom          TEXT    NOT NULL,
    date_naissance  TEXT,
    date_transport  TEXT    NOT NULL,
    code_forfait    TEXT    NOT NULL,
    trajets         TEXT    NOT NULL,
    km_aller        REAL    NOT NULL DEFAULT 0,
    km_retour       REAL    NOT NULL DEFAULT 0,
    km_total        REAL    NOT NULL,
    classe_distance TEXT    NOT NULL,
    commentaire     TEXT,
    cree_par        TEXT    NOT NULL,
    cree_le         TEXT    NOT NULL,
    modifie_par     TEXT,
    modifie_le      TEXT
);

CREATE INDEX IF NOT EXISTS idx_transports_date ON transports(date_transport);
CREATE INDEX IF NOT EXISTS idx_transports_numero_sejour  ON transports(numero_sejour);

CREATE TABLE IF NOT EXISTS generations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    genere_le   TEXT    NOT NULL,
    genere_par  TEXT    NOT NULL,
    finess      TEXT    NOT NULL,
    debut       TEXT    NOT NULL,
    fin         TEXT    NOT NULL,
    nb_lignes   INTEGER NOT NULL,
    nom_fichier TEXT    NOT NULL,
    sha256      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS journal (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    horodatage TEXT NOT NULL,
    login      TEXT,
    action     TEXT NOT NULL,
    detail     TEXT
);
"""

# Clés de la table « parametres »
CLE_FINESS = "finess"
CLE_ETABLISSEMENT = "etablissement"


# --------------------------------------------------------------------------
# Connexion
# --------------------------------------------------------------------------

@contextmanager
def connexion() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(config.chemin_bdd(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialiser() -> None:
    with connexion() as conn:
        # Journal classique, et non WAL. Le mode WAL s'appuie sur une zone de
        # mémoire partagée entre processus : il ne fonctionne pas quand la base
        # est posée sur un partage réseau, où elle peut même refuser de
        # s'ouvrir. Le réglage est inscrit dans le fichier de base, et non dans
        # le programme : on le pose donc à chaque ouverture, pour qu'aucune
        # base ne puisse se retrouver en WAL par un autre chemin.
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.executescript(SCHEMA)


def maintenant() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# Journal
# --------------------------------------------------------------------------

def journaliser(action: str, detail: str = "", login: str | None = None) -> None:
    with connexion() as conn:
        conn.execute(
            "INSERT INTO journal (horodatage, login, action, detail) VALUES (?,?,?,?)",
            (maintenant(), login, action, detail),
        )


def dernieres_entrees_journal(limite: int = 100) -> list[sqlite3.Row]:
    with connexion() as conn:
        return conn.execute(
            "SELECT * FROM journal ORDER BY id DESC LIMIT ?", (limite,)
        ).fetchall()


# --------------------------------------------------------------------------
# Paramètres
# --------------------------------------------------------------------------

def lire_parametre(cle: str, defaut: str = "") -> str:
    with connexion() as conn:
        ligne = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = ?", (cle,)
        ).fetchone()
    return ligne["valeur"] if ligne else defaut


def ecrire_parametre(cle: str, valeur: str) -> None:
    with connexion() as conn:
        conn.execute(
            "INSERT INTO parametres (cle, valeur, modifie_le) VALUES (?,?,?) "
            "ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur, "
            "modifie_le = excluded.modifie_le",
            (cle, valeur, maintenant()),
        )


# --------------------------------------------------------------------------
# Utilisateurs
# --------------------------------------------------------------------------

def nombre_utilisateurs() -> int:
    with connexion() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM utilisateurs").fetchone()["n"]


def premier_lancement() -> bool:
    """Vrai tant qu'aucun compte n'existe : le premier créé sera l'administrateur."""
    return nombre_utilisateurs() == 0


def creer_utilisateur(
    login: str,
    mdp_hash: str,
    sel: str,
    est_admin: bool,
    doit_changer_mdp: bool,
) -> int:
    with connexion() as conn:
        curseur = conn.execute(
            "INSERT INTO utilisateurs "
            "(login, mdp_hash, sel, est_admin, doit_changer_mdp, actif, cree_le) "
            "VALUES (?,?,?,?,?,1,?)",
            (login, mdp_hash, sel, int(est_admin), int(doit_changer_mdp), maintenant()),
        )
        return int(curseur.lastrowid)


def utilisateur_par_login(login: str) -> sqlite3.Row | None:
    with connexion() as conn:
        return conn.execute(
            "SELECT * FROM utilisateurs WHERE login = ?", (login,)
        ).fetchone()


def lister_utilisateurs() -> list[sqlite3.Row]:
    with connexion() as conn:
        return conn.execute("SELECT * FROM utilisateurs ORDER BY login").fetchall()


def changer_mot_de_passe(login: str, mdp_hash: str, sel: str) -> None:
    with connexion() as conn:
        conn.execute(
            "UPDATE utilisateurs SET mdp_hash = ?, sel = ?, doit_changer_mdp = 0 "
            "WHERE login = ?",
            (mdp_hash, sel, login),
        )


def reinitialiser_mot_de_passe(login: str, mdp_hash: str, sel: str) -> None:
    with connexion() as conn:
        conn.execute(
            "UPDATE utilisateurs SET mdp_hash = ?, sel = ?, doit_changer_mdp = 1 "
            "WHERE login = ?",
            (mdp_hash, sel, login),
        )


def definir_actif(login: str, actif: bool) -> None:
    with connexion() as conn:
        conn.execute(
            "UPDATE utilisateurs SET actif = ? WHERE login = ?", (int(actif), login)
        )


def enregistrer_connexion(login: str) -> None:
    with connexion() as conn:
        conn.execute(
            "UPDATE utilisateurs SET derniere_connexion = ? WHERE login = ?",
            (maintenant(), login),
        )


def nombre_admins_actifs() -> int:
    with connexion() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM utilisateurs WHERE est_admin = 1 AND actif = 1"
        ).fetchone()["n"]


# --------------------------------------------------------------------------
# Transports
# --------------------------------------------------------------------------

def enregistrer_transport(donnees: dict[str, Any]) -> int:
    colonnes = (
        "numero_sejour", "nom", "prenom", "date_naissance", "date_transport", "code_forfait",
        "trajets", "km_aller", "km_retour", "km_total", "classe_distance",
        "commentaire", "cree_par", "cree_le",
    )
    valeurs = [donnees.get(c) for c in colonnes]
    with connexion() as conn:
        curseur = conn.execute(
            f"INSERT INTO transports ({', '.join(colonnes)}) "
            f"VALUES ({', '.join('?' * len(colonnes))})",
            valeurs,
        )
        return int(curseur.lastrowid)


def supprimer_transport(identifiant: int) -> None:
    with connexion() as conn:
        conn.execute("DELETE FROM transports WHERE id = ?", (identifiant,))


def transport_par_id(identifiant: int) -> sqlite3.Row | None:
    with connexion() as conn:
        return conn.execute(
            "SELECT * FROM transports WHERE id = ?", (identifiant,)
        ).fetchone()


def lister_transports(
    debut: dt.date | None = None,
    fin: dt.date | None = None,
    recherche: str = "",
    limite: int | None = None,
) -> list[sqlite3.Row]:
    clauses: list[str] = []
    parametres: list[Any] = []
    if debut is not None:
        clauses.append("date_transport >= ?")
        parametres.append(debut.isoformat())
    if fin is not None:
        clauses.append("date_transport <= ?")
        parametres.append(fin.isoformat())
    if recherche:
        # Les noms sont stockés en majuscules sans accent : le terme recherché
        # doit l'être aussi, sinon « Lefèvre » ne retrouve jamais « LEFEVRE ».
        # Les caractères joker de LIKE sont neutralisés au passage.
        def echapper(texte: str) -> str:
            for caractere in ("!", "%", "_"):
                texte = texte.replace(caractere, "!" + caractere)
            return texte

        motif_nom = f"%{echapper(sans_accent_majuscules(recherche))}%"
        motif_numero = f"%{echapper(recherche.strip().upper())}%"
        clauses.append(
            "(numero_sejour LIKE ? ESCAPE '!' OR nom LIKE ? ESCAPE '!' "
            "OR prenom LIKE ? ESCAPE '!')"
        )
        parametres.extend([motif_numero, motif_nom, motif_nom])
    requete = "SELECT * FROM transports"
    if clauses:
        requete += " WHERE " + " AND ".join(clauses)
    requete += " ORDER BY date_transport DESC, id DESC"
    if limite:
        requete += " LIMIT ?"
        parametres.append(limite)
    with connexion() as conn:
        return conn.execute(requete, parametres).fetchall()


def doublons_potentiels(
    numero_sejour: str, date_transport: dt.date, code_forfait: str
) -> list[sqlite3.Row]:
    """Transports déjà saisis pour le même patient, le même jour, le même forfait."""
    with connexion() as conn:
        return conn.execute(
            "SELECT * FROM transports WHERE numero_sejour = ? AND date_transport = ? "
            "AND code_forfait = ?",
            (numero_sejour, date_transport.isoformat(), code_forfait),
        ).fetchall()


def compter_transports() -> int:
    with connexion() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM transports").fetchone()["n"]


def periode_couverte() -> tuple[str | None, str | None]:
    with connexion() as conn:
        ligne = conn.execute(
            "SELECT MIN(date_transport) AS mini, MAX(date_transport) AS maxi "
            "FROM transports"
        ).fetchone()
    return ligne["mini"], ligne["maxi"]


# --------------------------------------------------------------------------
# Générations de fichiers
# --------------------------------------------------------------------------

def enregistrer_generation(
    genere_par: str,
    finess: str,
    debut: dt.date,
    fin: dt.date,
    nb_lignes: int,
    nom_fichier: str,
    sha256: str,
) -> None:
    with connexion() as conn:
        conn.execute(
            "INSERT INTO generations "
            "(genere_le, genere_par, finess, debut, fin, nb_lignes, nom_fichier, sha256) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                maintenant(), genere_par, finess, debut.isoformat(), fin.isoformat(),
                nb_lignes, nom_fichier, sha256,
            ),
        )


def nombre_generations() -> int:
    with connexion() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM generations").fetchone()["n"]


def lister_generations(limite: int = 20) -> list[sqlite3.Row]:
    with connexion() as conn:
        return conn.execute(
            "SELECT * FROM generations ORDER BY id DESC LIMIT ?", (limite,)
        ).fetchall()


# --------------------------------------------------------------------------
# Purge glissante
# --------------------------------------------------------------------------

def date_limite_conservation(aujourdhui: dt.date | None = None) -> dt.date:
    """Premier jour conservé par la règle des 18 mois glissants.

    On garde le mois en cours plus les 17 mois pleins qui le précèdent. Ainsi,
    pendant les 18 premiers mois d'utilisation rien n'est effacé ; au 19e mois,
    le premier mois sort de la fenêtre.
    """
    aujourdhui = aujourdhui or dt.date.today()
    mois = aujourdhui.month - (config.CONSERVATION_MOIS - 1)
    annee = aujourdhui.year
    while mois <= 0:
        mois += 12
        annee -= 1
    return dt.date(annee, mois, 1)


def purger(aujourdhui: dt.date | None = None) -> int:
    """Supprime les transports sortis de la fenêtre de conservation."""
    limite = date_limite_conservation(aujourdhui)
    with connexion() as conn:
        curseur = conn.execute(
            "DELETE FROM transports WHERE date_transport < ?", (limite.isoformat(),)
        )
        supprimes = curseur.rowcount or 0
        if supprimes:
            conn.execute(
                "INSERT INTO journal (horodatage, login, action, detail) "
                "VALUES (?,?,?,?)",
                (
                    maintenant(), None, "purge",
                    f"{supprimes} transport(s) antérieur(s) au "
                    f"{limite:%d/%m/%Y} supprimé(s).",
                ),
            )
    return supprimes
