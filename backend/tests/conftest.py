import shutil
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
NOTES = BACKEND / "fixtures" / "notes_M2GL.xlsx"


@pytest.fixture
def espace(tmp_path: Path) -> Path:
    """Copie isolée d'un dossier de travail : workspace/data/notes_M2GL.xlsx."""
    racine = tmp_path / "workspace"
    (racine / "data").mkdir(parents=True)
    shutil.copy(NOTES, racine / "data" / "notes_M2GL.xlsx")
    (racine / "lisezmoi.txt").write_text("Dossier de la scolarité", encoding="utf-8")
    return racine


def par_nom(outils):
    return {o.name: o for o in outils}
