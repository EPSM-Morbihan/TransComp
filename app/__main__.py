"""Permet « python -m app » depuis la racine du projet."""
from .principal import lancer_protege

if __name__ in {"__main__", "__mp_main__"}:
    lancer_protege()
