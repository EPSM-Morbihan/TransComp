r"""Dessine TransComp.ico, l'icone de l'executable Windows.

Aucune dependance externe : le dessin est decrit par des fonctions de distance
signee, l'anticrenelage est calcule pixel par pixel, et le fichier .ico est
ecrit a la main (entrees DIB 32 bits, le format que Windows accepte partout).

Regenerer l'icone apres modification du dessin :

    .venv\Scripts\python.exe outils\icone.py
"""
from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

# Tailles stockees dans le .ico : de la vignette de la barre des taches au
# grand format de l'explorateur en mode « tres grandes icones ».
TAILLES = (16, 24, 32, 48, 64, 128, 256)

BLEU = (0x1F, 0x6F, 0x8B)      # meme bleu que l'en-tete de l'application
BLANC = (0xFF, 0xFF, 0xFF)


# --------------------------------------------------------------------------
# Geometrie : distance signee, negative a l'interieur de la forme
# --------------------------------------------------------------------------

def _rectangle(x: float, y: float, x0: float, y0: float,
               x1: float, y1: float, rayon: float) -> float:
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    demi_x = (x1 - x0) / 2 - rayon
    demi_y = (y1 - y0) / 2 - rayon
    qx = abs(x - cx) - demi_x
    qy = abs(y - cy) - demi_y
    return (math.hypot(max(qx, 0.0), max(qy, 0.0))
            + min(max(qx, qy), 0.0) - rayon)


def _cercle(x: float, y: float, cx: float, cy: float, rayon: float) -> float:
    return math.hypot(x - cx, y - cy) - rayon


def _couverture(distance: float, pas: float) -> float:
    """Part du pixel recouverte par la forme, d'ou l'anticrenelage."""
    return min(1.0, max(0.0, 0.5 - distance / pas))


def _melanger(fond, dessus, alpha):
    return tuple(round(f + (d - f) * alpha) for f, d in zip(fond, dessus))


# --------------------------------------------------------------------------
# Le dessin : une voiture de profil, panneau de toit, roues a moyeu
# --------------------------------------------------------------------------

def _pixels(taille: int) -> list[list[tuple[int, int, int, int]]]:
    pas = 1.0 / taille
    image = []
    for py in range(taille):
        y = (py + 0.5) * pas
        ligne = []
        for px in range(taille):
            x = (px + 0.5) * pas

            fond = _couverture(_rectangle(x, y, 0.0, 0.0, 1.0, 1.0, 0.22), pas)

            vehicule = _couverture(min(
                _rectangle(x, y, 0.07, 0.520, 0.93, 0.705, 0.075),  # caisse
                _rectangle(x, y, 0.27, 0.340, 0.71, 0.560, 0.075),  # habitacle
                _rectangle(x, y, 0.395, 0.268, 0.585, 0.348, 0.025),  # panneau de toit
                _cercle(x, y, 0.29, 0.720, 0.102),                  # roue avant
                _cercle(x, y, 0.71, 0.720, 0.102),                  # roue arriere
            ), pas)

            # Creux repeints en bleu : la vitre laterale et les deux moyeux.
            creux = _couverture(min(
                _rectangle(x, y, 0.325, 0.395, 0.655, 0.500, 0.030),
                _cercle(x, y, 0.29, 0.720, 0.043),
                _cercle(x, y, 0.71, 0.720, 0.043),
            ), pas)

            couleur = _melanger(BLEU, BLANC, vehicule)
            couleur = _melanger(couleur, BLEU, creux)
            ligne.append((couleur[0], couleur[1], couleur[2], round(fond * 255)))
        image.append(ligne)
    return image


# --------------------------------------------------------------------------
# Ecriture des fichiers
# --------------------------------------------------------------------------

def _entree_dib(taille: int, image) -> bytes:
    """Une image du .ico : en-tete DIB, pixels de bas en haut, masque AND."""
    entete = struct.pack("<IiiHHIIiiII", 40, taille, taille * 2, 1, 32,
                         0, 0, 0, 0, 0, 0)
    pixels = bytearray()
    for py in range(taille - 1, -1, -1):
        for r, v, b, a in image[py]:
            pixels += bytes((b, v, r, a))          # DIB : ordre BGRA
    # Le masque AND est inutile en 32 bits (la couche alpha suffit) mais le
    # format l'exige : lignes de 1 bit alignees sur 4 octets, toutes a zero.
    octets_par_ligne = ((taille + 31) // 32) * 4
    return entete + bytes(pixels) + bytes(octets_par_ligne * taille)


def ecrire_ico(chemin: Path) -> None:
    images = [(t, _entree_dib(t, _pixels(t))) for t in TAILLES]
    decalage = 6 + 16 * len(images)
    repertoire = b""
    for taille, donnees in images:
        mesure = 0 if taille >= 256 else taille   # 0 signifie 256
        repertoire += struct.pack("<BBBBHHII", mesure, mesure, 0, 0, 1, 32,
                                  len(donnees), decalage)
        decalage += len(donnees)
    chemin.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + repertoire
                       + b"".join(d for _, d in images))


def ecrire_png(chemin: Path, taille: int) -> None:
    """Apercu utilisable dans n'importe quelle visionneuse."""
    image = _pixels(taille)
    brut = bytearray()
    for ligne in image:
        brut.append(0)                             # filtre « aucun »
        for r, v, b, a in ligne:
            brut += bytes((r, v, b, a))

    def bloc(nom: bytes, donnees: bytes) -> bytes:
        return (struct.pack(">I", len(donnees)) + nom + donnees
                + struct.pack(">I", zlib.crc32(nom + donnees) & 0xFFFFFFFF))

    chemin.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + bloc(b"IHDR", struct.pack(">IIBBBBB", taille, taille, 8, 6, 0, 0, 0))
        + bloc(b"IDAT", zlib.compress(bytes(brut), 9))
        + bloc(b"IEND", b"")
    )


if __name__ == "__main__":
    racine = Path(__file__).resolve().parent.parent
    cible = racine / "TransComp.ico"
    ecrire_ico(cible)
    print(f"{cible} ecrit ({cible.stat().st_size / 1024:.0f} Kio)")
    if len(sys.argv) > 1:                          # apercu facultatif
        apercu = Path(sys.argv[1])
        ecrire_png(apercu, 256)
        print(f"{apercu} ecrit")
