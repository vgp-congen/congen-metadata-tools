"""Update references/taxonomy.json after harvest. Rendering only reads the snapshot."""

import argparse
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen
from xml.etree import ElementTree

from congen.core.metadata.writers import write_if_changed


def common_name(assembly, scientific, snapshot):
    row = snapshot.get(str(assembly.get("tax_id")))
    if not row or row["scientific_name"] != assembly.get("organism_name"):
        return None
    if scientific.casefold() != row["scientific_name"].casefold():
        return None
    return row.get("genbank_common_name") or None


def fetch(ids):
    records = {}
    for i in range(0, len(ids), 60):
        if i:
            sleep(0.5)
        batch = ids[i : i + 60]
        url = (
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?"
            "db=taxonomy&retmode=xml&id=" + ",".join(batch)
        )
        with urlopen(url, timeout=40) as response:
            xml = ElementTree.parse(response).getroot()
        for taxon in xml.findall("Taxon"):
            key = taxon.findtext("TaxId")
            scientific = taxon.findtext("ScientificName")
            if key not in batch or key in records or not scientific:
                raise ValueError(f"Unexpected NCBI Taxonomy record for {key}")
            records[key] = {
                "scientific_name": scientific,
                "genbank_common_name": taxon.findtext("OtherNames/GenbankCommonName"),
            }
    if set(records) != set(ids):
        raise ValueError(
            f"Incomplete NCBI Taxonomy response, missing {sorted(set(ids) - records.keys())}"
        )
    return records


def load(root):
    path = root / "references/taxonomy.json"
    return json.loads(path.read_text("utf-8")) if path.is_file() else {}


def update(root, fresh=False):
    ids = set()
    for path in root.glob("species/*/*/sample_qc/publication.json"):
        record = path.parents[1] / "dataset.json"
        if record.is_file():
            taxid = (json.loads(record.read_text("utf-8")).get("assembly") or {}).get("tax_id")
            if taxid:
                ids.add(str(int(taxid)))
    old = load(root)
    new = fetch(sorted(ids if fresh else ids - old.keys(), key=int))
    data = {**old, **new}
    text = (
        json.dumps({key: data[key] for key in sorted(data, key=int)}, ensure_ascii=False, indent=2)
        + "\n"
    )
    write_if_changed(root / "references/taxonomy.json", text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fresh", action="store_true", help="Also refresh previously recorded names"
    )
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    update(args.root, args.fresh)
