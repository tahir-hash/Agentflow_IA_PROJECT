from app.outils.excel import ExcelConfig, fabrique_excel
from app.outils.fichiers import FsConfig, fabrique_fs

FABRIQUES = {"excel_tool": fabrique_excel, "fs_tool": fabrique_fs}

__all__ = ["FABRIQUES", "ExcelConfig", "FsConfig", "fabrique_excel", "fabrique_fs"]
