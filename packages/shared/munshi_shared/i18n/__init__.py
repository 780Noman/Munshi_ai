"""All fixed user-facing strings (PLAN §6). Never scatter literals in code.

Usage:
    from munshi_shared.i18n import t
    t("greeting", "ur_roman", business="Glow Salon")
"""

from munshi_shared.i18n import en, ur, ur_roman

_CATALOGS = {"en": en.STRINGS, "ur": ur.STRINGS, "ur_roman": ur_roman.STRINGS}


def t(key: str, lang: str, **kwargs: object) -> str:
    catalog = _CATALOGS.get(lang, _CATALOGS["en"])
    template = catalog.get(key) or _CATALOGS["en"][key]
    return template.format(**kwargs)
