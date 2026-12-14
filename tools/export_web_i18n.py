"""Export the app's EN/AR messages and Arabic terms for the Next.js site (web/)."""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ui import home, i18n  # noqa: E402

out = os.path.join(ROOT, "web", "src", "i18n", "generated.json")
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"en": i18n.MESSAGES["en"], "ar": i18n.MESSAGES["ar"],
               "terms": i18n._ARABIC_TERMS, "home": home._COPY}, fh, ensure_ascii=False, indent=0, sort_keys=True)
print("wrote", os.path.relpath(out, ROOT))
