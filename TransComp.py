r"""TransComp — point d'entrée du programme.

Lancement en développement :

    .venv\Scripts\python.exe TransComp.py

C'est aussi le fichier à passer à PyInstaller pour produire l'exécutable.
"""
from app.principal import lancer_protege

if __name__ in {"__main__", "__mp_main__"}:
    lancer_protege()
