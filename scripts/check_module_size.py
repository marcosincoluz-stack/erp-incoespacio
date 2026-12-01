"""Falla si un módulo propio pasa el tope de líneas de Python + JS, o un fichero
pasa el tope por fichero.

No cuentan tests, migraciones, XML, CSS ni SCSS. Las excepciones están en
CONTRIBUTING.md y tienen techo medido: pueden adelgazar, no crecer.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from custom_modules import ROOT  # noqa: E402

CAP = 500
FILE_CAP = 500
# Techo medido. Subirlo es una decisión, no un efecto secundario.
CEILING = {
    "bc3_importer": 1225,
    "incoespacio_construction_certification": 1636,
    "incoespacio_construction_certification_assistant": 504,
    "incoespacio_invoice_ocr": 815,
    "incoespacio_invoice_ocr_ui": 533,
}
# Port OCA: no se reformatea, así que no se le aplica el tope por fichero.
FILE_CAP_SKIP = {"bc3_importer"}
SKIP_DIRS = {"tests", "migrations", "__pycache__"}


def file_counts(module_dir):
    """(ruta, líneas) de cada .py y .js del módulo, sin tests ni migraciones."""
    for dp, dns, fns in os.walk(module_dir):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for name in fns:
            if name.endswith((".py", ".js")):
                path = os.path.join(dp, name)
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    yield path, sum(1 for _ in handle)


def line_count(module_dir):
    return sum(count for _path, count in file_counts(module_dir))


def main():
    bad = []
    for dp, _dns, fns in os.walk(ROOT):
        if "__manifest__.py" not in fns:
            continue
        name = os.path.basename(dp)
        files = list(file_counts(dp))
        count = sum(n for _path, n in files)
        cap = CEILING.get(name, CAP)
        if count > cap:
            bad.append(f"{name}: {count} lineas de Python+JS (tope {cap})")
        if name in FILE_CAP_SKIP:
            continue
        for path, n in files:
            if n > FILE_CAP:
                rel = os.path.relpath(path, ROOT)
                bad.append(f"{rel}: {n} lineas (tope por fichero {FILE_CAP})")
    if bad:
        print("Tope superado:")
        print("\n".join(sorted(bad)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
