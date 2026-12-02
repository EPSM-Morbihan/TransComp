r"""Compile TransComp en un executable Windows autonome.

    .venv\Scripts\python.exe construire.py

Le script ne touche pas au code source : il n'ecrit que dans build\ (fichiers
intermediaires, jetables) et dans dist\ (l'executable et son empreinte). Apres
une modification de derniere minute, il suffit de le relancer.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE))

from app import config  # noqa: E402

POINT_ENTREE = RACINE / "TransComp.py"
ICONE = RACINE / "TransComp.ico"
DOSSIER_BUILD = RACINE / "build"
DOSSIER_DIST = RACINE / "dist"

# Ressource de version lue par Windows (onglet « Details » des proprietes du
# fichier). Volontairement en ASCII : PyInstaller evalue ce fichier comme du
# code Python et les accents y sont une source d'ennuis inutile.
GABARIT_VERSION = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={nombres}, prodvers={nombres},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('040C04B0', [
      StringStruct('FileDescription', '{nom} - FICHCOMP Transports ATIH'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', '{nom}'),
      StringStruct('OriginalFilename', '{nom}.exe'),
      StringStruct('ProductName', '{nom}'),
      StringStruct('ProductVersion', '{version}'),
    ])]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])
  ]
)
"""


def _verifier_environnement() -> None:
    if sys.prefix == sys.base_prefix:
        raise SystemExit(
            "A lancer avec le Python de l'environnement virtuel :\n"
            r"    .venv\Scripts\python.exe construire.py"
        )
    manquants = []
    for module in ("PyInstaller", "nicegui"):
        try:
            __import__(module)
        except ImportError:
            manquants.append(module)
    if manquants:
        raise SystemExit(
            "Module(s) absent(s) de l'environnement virtuel : "
            + ", ".join(manquants)
            + "\\n"
            + r"    .venv\Scripts\python.exe -m pip install "
            + " ".join(manquants)
        )
    if not ICONE.exists():
        raise SystemExit(
            f"{ICONE.name} introuvable. Regenerez-le :\n"
            r"    .venv\Scripts\python.exe outils\icone.py"
        )


def _ecrire_version() -> Path:
    # Windows veut quatre entiers, la version du programme est un millésime
    # (« 2026-1 ») : on reprend simplement les groupes de chiffres qu'elle
    # contient, dans l'ordre, et on complète avec des zéros.
    groupes = (re.findall(r"\d+", config.APP_VERSION) + ["0", "0", "0", "0"])[:4]
    nombres = tuple(int(g) for g in groupes)
    DOSSIER_BUILD.mkdir(parents=True, exist_ok=True)
    fichier = DOSSIER_BUILD / "version.txt"
    fichier.write_text(
        GABARIT_VERSION.format(nombres=nombres, nom=config.APP_NOM,
                               version=config.APP_VERSION),
        encoding="ascii",
    )
    return fichier


def _empreinte(fichier: Path) -> str:
    condensat = hashlib.sha256()
    with fichier.open("rb") as flux:
        for bloc in iter(lambda: flux.read(1 << 20), b""):
            condensat.update(bloc)
    return condensat.hexdigest()


def construire() -> Path:
    _verifier_environnement()
    executable = DOSSIER_DIST / f"{config.APP_NOM}.exe"
    empreinte = DOSSIER_DIST / f"{config.APP_NOM}.exe.sha256"
    for ancien in (executable, empreinte):
        ancien.unlink(missing_ok=True)

    commande = [
        sys.executable, "-m", "PyInstaller", str(POINT_ENTREE),
        "--name", config.APP_NOM,
        # Un seul fichier : c'est lui qu'on copie sur le poste et dont on
        # communique l'empreinte SHA-256.
        "--onefile",
        # Pas de fenêtre console : l'arrêt du programme passe par le bouton
        # « Quitter » de l'interface, et une erreur de démarrage est signalée
        # par une boîte de dialogue plus un journal (voir principal.py).
        "--windowed",
        "--icon", str(ICONE),
        "--version-file", str(_ecrire_version()),
        # NiceGUI embarque Quasar, Vue et ses polices : sans cette option,
        # PyInstaller ne recupere que le code Python et l'interface est vide.
        "--collect-all", "nicegui",
        "--exclude-module", "tkinter",
        "--noconfirm", "--clean",
        "--distpath", str(DOSSIER_DIST),
        "--workpath", str(DOSSIER_BUILD),
        "--specpath", str(DOSSIER_BUILD),
        "--log-level", "WARN",
    ]

    print(f"Compilation de {config.APP_NOM} {config.APP_VERSION}...")
    debut = time.monotonic()
    resultat = subprocess.run(commande, cwd=RACINE)
    if resultat.returncode != 0:
        raise SystemExit(f"PyInstaller a echoue (code {resultat.returncode}).")
    if not executable.exists():
        raise SystemExit(f"{executable} n'a pas ete produit.")

    condensat = _empreinte(executable)
    empreinte.write_text(f"{condensat} *{executable.name}\n", encoding="ascii")

    print()
    print(f"  {executable}")
    print(f"  {executable.stat().st_size / 1024 / 1024:.1f} Mio, "
          f"compile en {time.monotonic() - debut:.0f} s")
    print(f"  SHA-256 : {condensat}")
    print(f"  empreinte ecrite dans {empreinte.name}")
    print()
    print("Verification sur le poste de destination :")
    print(r"  Get-FileHash .\TransComp.exe -Algorithm SHA256")
    return executable


if __name__ == "__main__":
    construire()
