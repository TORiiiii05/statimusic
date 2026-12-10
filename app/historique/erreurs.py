"""Erreurs de lecture d'un export, communes à toutes les plateformes."""


class ExportInvalide(ValueError):
    """Le fichier n'a pas la forme attendue. Le message se montre tel quel à l'utilisateur."""
