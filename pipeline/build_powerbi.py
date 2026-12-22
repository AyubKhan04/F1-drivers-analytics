"""Step 3: write the Power BI project (powerbi/) from the tables in data/.

Usage: python pipeline/build_powerbi.py [--data-only]

--data-only keeps the report and model as they are, including changes made in Power BI Desktop,
and replaces just the data inside them.
"""
import argparse
import csv
import shutil
from pathlib import Path

from model import tag, update_data, write_model
from report import dump, write_report

ROOT = Path(__file__).resolve().parent.parent
NAME = "F1 Analytics"
PLATFORM = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-only", action="store_true")
    out = ROOT / "powerbi"
    if parser.parse_args().data_only:
        update_data(out / f"{NAME}.SemanticModel", ROOT / "data")
        print(f"Updated the data in {out / (NAME + '.pbip')}")
        return
    model, report = out / f"{NAME}.SemanticModel", out / f"{NAME}.Report"
    for folder in (model, report):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)

    write_model(model, ROOT / "data")
    with open(ROOT / "data" / "Race.csv", encoding="utf-8") as handle:
        latest = list(csv.DictReader(handle))[-1]["Race"]
    write_report(report, ROOT / "pipeline" / "theme", latest)

    dump(model / "definition.pbism", {"version": "4.0", "settings": {}})
    dump(report / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    for folder, kind in ((model, "SemanticModel"), (report, "Report")):
        dump(folder / ".platform", {"$schema": PLATFORM, "metadata": {"type": kind, "displayName": NAME},
                                    "config": {"version": "2.0", "logicalId": tag("item", kind)}})
    dump(out / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    (out / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print(f"Wrote {out / (NAME + '.pbip')}")


if __name__ == "__main__":
    main()
