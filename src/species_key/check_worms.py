"""Checks the names and lineages of the key against WoRMS (World List of Tardigrada) and reports the coverage.

For each taxon of the key: is the name accepted (or a synonym of what), and do the ranks above it match WoRMS.
Then the accepted genera of WoRMS that the key does not have yet, per class and family.
Needs the internet; the app never calls it. Run from src:  python -m species_key.check_worms [--key FILE]
"""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

from species_key.model import DEFAULT_KEY, RANKS, load_key

API = "https://www.marinespecies.org/rest"
TARDIGRADA_APHIA_ID = 1276
ATTEMPTS = 4
CHILD_RANKS = {"Class", "Order", "Suborder", "Superfamily", "Family", "Subfamily", "Tribe"}


def _get(path):
    request = urllib.request.Request(API + path, headers={"User-Agent": "python-urllib"})
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response) if response.status == 200 else []
        except urllib.error.URLError as e:  # WoRMS sometimes times out or answers 500 to a query it answers a moment later
            if getattr(e, "code", 500) < 500 or attempt == ATTEMPTS - 1:
                raise
            time.sleep(3 * (attempt + 1))


def worms_record(name, rank):
    """The WoRMS record of `name` at `rank` (accepted first), or None."""
    query = urllib.parse.quote(name)
    records = [r for r in _get(f"/AphiaRecordsByName/{query}?like=false&marine_only=false")
               if r["rank"].lower() == rank]
    accepted = [r for r in records if r["status"] == "accepted"]
    return (accepted or records or [None])[0]


def worms_lineage(aphia_id):
    """rank -> name of the classification of a WoRMS record (only the ranks of the key)."""
    node, lineage = _get(f"/AphiaClassificationByAphiaID/{aphia_id}"), {}
    while node:
        if node["rank"].lower() in RANKS:
            lineage[node["rank"].lower()] = node["scientificname"]
        node = node.get("child")
    return lineage


def worms_genera():
    """Accepted genera of Tardigrada in WoRMS: name -> lineage (class, family)."""
    genera, stack = {}, [(TARDIGRADA_APHIA_ID, {})]
    while stack:
        aphia_id, lineage = stack.pop()
        offset = 1
        while True:
            children = _get(f"/AphiaChildrenByAphiaID/{aphia_id}?marine_only=false&offset={offset}")
            for child in children:
                if child["status"] != "accepted":
                    continue
                if child["rank"] == "Genus":
                    genera[child["scientificname"]] = lineage
                elif child["rank"] in CHILD_RANKS:
                    stack.append((child["AphiaID"], {**lineage, child["rank"].lower(): child["scientificname"]}))
            if len(children) < 50:
                break
            offset += 50
    return genera


def check(key):
    problems = []
    for taxon in key.taxa.values():
        record = worms_record(taxon.name, taxon.rank)
        if record is None:
            problems.append(f"{taxon.name}: not found in WoRMS as a {taxon.rank}")
            continue
        if record["status"] != "accepted":
            problems.append(f"{taxon.name}: {record['status']} in WoRMS, valid name {record.get('valid_name')}")
        expected = worms_lineage(record["valid_AphiaID"] or record["AphiaID"])
        for rank, name in taxon.lineage.items():
            if rank != taxon.rank and expected.get(rank) != name:
                problems.append(f"{taxon.name}: {rank} {name} in the key, {expected.get(rank)} in WoRMS")
        above = RANKS[:RANKS.index(taxon.rank)]
        missing = {r: n for r, n in expected.items() if r in above and r not in taxon.lineage}
        if missing:
            problems.append(f"{taxon.name}: ranks in WoRMS but not in the key: {missing}")
    return problems


def coverage(key):
    keyed = {t.name for t in key.taxa.values() if t.rank == "genus"}
    keyed_families = {t.name for t in key.taxa.values() if t.rank == "family"}
    missing = defaultdict(list)
    genera = worms_genera()
    for name, lineage in genera.items():
        if name not in keyed:
            family = lineage.get("family", "?")
            note = " (family in the key)" if family in keyed_families else ""
            missing[(lineage.get("class", "?"), family + note)].append(name)
    return len(genera), len(keyed & genera.keys()), missing


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--key", default=DEFAULT_KEY, help="key file (default: the key of the app)")
    args = parser.parse_args()
    key = load_key(args.key)
    problems = check(key)
    print(f"{key.name} {key.version}: {len(key.taxa)} taxa")
    print("\n".join(problems) if problems else "names and lineages agree with WoRMS")
    total, keyed, missing = coverage(key)
    print(f"\ngenera in the key: {keyed} of {total} accepted in WoRMS; not in the key:")
    for (cls, family), names in sorted(missing.items()):
        print(f"  {cls} / {family}: {', '.join(sorted(names))}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
