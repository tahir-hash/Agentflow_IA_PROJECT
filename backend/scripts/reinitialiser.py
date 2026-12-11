"""Remet le dossier de travail dans son état initial pour rejouer la démonstration.

On vide le contenu de workspace/ sans supprimer le dossier lui-même : avec Docker, workspace/ est
un volume monté, et un point de montage ne peut pas être supprimé."""
import shutil
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ESPACE = BACKEND / "workspace"

ESPACE.mkdir(exist_ok=True)
for element in ESPACE.iterdir():
    if element.is_dir() and not element.is_symlink():
        shutil.rmtree(element)
    else:
        element.unlink()
(ESPACE / "data").mkdir()
shutil.copy(BACKEND / "fixtures" / "notes_M2GL.xlsx", ESPACE / "data" / "notes_M2GL.xlsx")
print(f"Dossier de travail réinitialisé : {ESPACE}")
