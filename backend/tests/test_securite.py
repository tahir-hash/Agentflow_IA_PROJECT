import os

import pytest

from app.securite import AccesRefuse, chemin_sur, erreurs_en_texte, verifier_extension


@pytest.mark.parametrize(
    "malveillant",
    [
        "../secret.txt",
        "data/../../secret.txt",
        "..\\secret.txt",
        "/etc/passwd",
        "\\\\serveur\\partage\\x.txt",
        "C:\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "~/.ssh/id_rsa",
        "",
        "   ",
        "data/\x00.txt",
    ],
)
def test_chemins_malveillants_refuses(tmp_path, malveillant):
    with pytest.raises(AccesRefuse):
        chemin_sur(tmp_path, malveillant)


def test_chemin_relatif_normal_accepte(tmp_path):
    assert chemin_sur(tmp_path, "data/notes.xlsx") == (tmp_path / "data" / "notes.xlsx").resolve()
    assert chemin_sur(tmp_path, ".") == tmp_path.resolve()


@pytest.mark.skipif(os.name == "nt", reason="liens symboliques")
def test_lien_symbolique_sortant_refuse(tmp_path):
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    (dehors / "secret.txt").write_text("x")
    racine = tmp_path / "racine"
    racine.mkdir()
    (racine / "raccourci").symlink_to(dehors)
    with pytest.raises(AccesRefuse):
        chemin_sur(racine, "raccourci/secret.txt")


def test_extension_hors_liste_blanche(tmp_path):
    with pytest.raises(AccesRefuse):
        verifier_extension(tmp_path / "script.sh", [".txt"])
    verifier_extension(tmp_path / "NOTES.XLSX", [".xlsx"])


def test_erreurs_converties_en_texte():
    @erreurs_en_texte
    def plante():
        raise RuntimeError("boum")

    assert plante() == "Erreur inattendue (RuntimeError) : boum"


def test_fichier_verrouille_message_lisible():
    @erreurs_en_texte
    def verrouille():
        raise PermissionError(13, "Permission denied", "C:\\secret\\chemin\\notes.xlsx")

    message = verrouille()
    assert message.startswith("Erreur : fichier verrouillé") and "secret" not in message
