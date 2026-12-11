import json

from app.outils import FsConfig, fabrique_fs
from tests.conftest import par_nom


def outils(espace, **options):
    options.setdefault("extensions", [".xlsx", ".csv", ".txt"])
    return par_nom(fabrique_fs(FsConfig(root=str(espace), **options)))


def test_droits_par_defaut(espace):
    assert set(outils(espace)) == {"fs_lister", "fs_lire_texte"}
    assert "fs_supprimer" not in outils(espace, allow_write=True)
    assert "fs_supprimer" in outils(espace, allow_delete=True)


def test_lister(espace):
    resultat = json.loads(outils(espace)["fs_lister"].invoke({"dossier": "data", "motif": "*.xlsx"}))
    assert [e["nom"] for e in resultat["entrees"]] == ["data/notes_M2GL.xlsx"]
    assert outils(espace)["fs_lister"].invoke({"dossier": ".", "motif": "../*"}).startswith("Refusé")
    assert outils(espace)["fs_lister"].invoke({"dossier": ".."}).startswith("Refusé")


def test_lire_texte(espace):
    lire = outils(espace, max_octets_lecture=10)["fs_lire_texte"]
    assert lire.invoke({"fichier": "lisezmoi.txt"}).startswith("Dossier de")
    assert "tronqué" in lire.invoke({"fichier": "lisezmoi.txt"})
    assert "outil Excel" in lire.invoke({"fichier": "data/notes_M2GL.xlsx"})


def test_ecrire_creer_deplacer(espace):
    o = outils(espace, allow_write=True)
    assert o["fs_ecrire_texte"].invoke({"fichier": "rapport.txt", "contenu": "ok"}).startswith("Fichier écrit")
    assert "existe déjà" in o["fs_ecrire_texte"].invoke({"fichier": "rapport.txt", "contenu": "x"})
    assert "Dossier parent inexistant" in o["fs_ecrire_texte"].invoke({"fichier": "a/b.txt", "contenu": "x"})
    assert o["fs_creer_dossier"].invoke({"dossier": "archives"}) == "Dossier créé : archives"
    assert o["fs_deplacer"].invoke({"source": "data/notes_M2GL.xlsx", "destination": "archives"}) == (
        "Déplacé : data/notes_M2GL.xlsx → archives/notes_M2GL.xlsx"
    )
    assert (espace / "archives" / "notes_M2GL.xlsx").is_file()
    assert "existe déjà" in o["fs_deplacer"].invoke({"source": "rapport.txt", "destination": "rapport.txt"})


def test_tentatives_de_sortie(espace, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    o = outils(espace, allow_write=True, allow_delete=True)
    attaques = [
        ("fs_lire_texte", {"fichier": "../secret.txt"}),
        ("fs_lire_texte", {"fichier": str(tmp_path / "secret.txt")}),
        ("fs_ecrire_texte", {"fichier": "../pirate.txt", "contenu": "x"}),
        ("fs_creer_dossier", {"dossier": "../evasion"}),
        ("fs_deplacer", {"source": "lisezmoi.txt", "destination": "../vole.txt"}),
        ("fs_deplacer", {"source": "../secret.txt", "destination": "ici.txt"}),
        ("fs_supprimer", {"fichier": "../secret.txt"}),
        ("fs_ecrire_texte", {"fichier": "script.sh", "contenu": "rm -rf /"}),
        ("fs_deplacer", {"source": "lisezmoi.txt", "destination": "lisezmoi.exe"}),
    ]
    for nom, args in attaques:
        assert o[nom].invoke(args).startswith("Refusé"), (nom, args)
    assert (tmp_path / "secret.txt").read_text() == "secret"
    assert not (tmp_path / "pirate.txt").exists() and not (tmp_path / "evasion").exists()


def test_supprimer(espace):
    o = outils(espace, allow_delete=True)
    assert o["fs_supprimer"].invoke({"fichier": "lisezmoi.txt"}) == "Fichier supprimé : lisezmoi.txt"
    assert not (espace / "lisezmoi.txt").exists()


def test_extension_invalide_dans_config():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        FsConfig(root="x", extensions=["xlsx"])
