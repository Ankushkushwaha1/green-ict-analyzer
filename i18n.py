"""Languages of the app. Each file in the locales folder is one language.

To add a language: copy locales/en.json, for example to locales/ta.json, translate
the text inside the quotes (not the names on the left) and restart the app.
"""
import json
from pathlib import Path

FIRST = ["en", "hi", "ne", "bn", "es", "fr"]  # order in the menu; new languages come after these


def load_languages():
    folder = Path(__file__).parent / "locales"
    codes = sorted((f.stem for f in folder.glob("*.json")), key=lambda c: (FIRST + [c]).index(c))
    return {c: json.loads((folder / f"{c}.json").read_text(encoding="utf-8")) for c in codes}


LANGUAGES = load_languages()


def translator(lang):
    """Return t(), which gives the text for a key in this language (English if it is missing)."""
    own, english = LANGUAGES[lang]["ui"], LANGUAGES["en"]["ui"]

    def t(key, **numbers):
        return own.get(key, english[key]).format(**numbers)

    return t
