"""A test set of the key: internet photos whose genus is known, identified by a person who does not see the genus.

build:    copies the photos under neutral names, each with a json file for the correction tool, and writes the taxa to
          truth.json, outside the folder with the photos. Needs the internet (the lineages come from WoRMS).
evaluate: replays the saved answers with the current key and compares the results with truth.json. A change of the
          key can so be checked again without new answers.

The taxa come from the observations on iNaturalist: they are identifications by other people, not a certain truth.
Run from src:  python -m species_key.testset build | evaluate
"""
import argparse
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from species_key.engine import KeyEngine
from species_key.model import DEFAULT_KEY, RANKS, load_key

DATASETS = Path(__file__).resolve().parents[1] / "keypoints_detector/datasets"
SOURCES = ("annotate_eutar", "annotate_heter")
CLASSES = ("Eutardigrada", "Heterotardigrada")
PLACEHOLDER_LABEL = 6  # the same class for every tardigrade: the real one would tell the answer


def genus_of(taxon):
    """'Echiniscus testudo' -> 'Echiniscus'. The name alone does not say its rank: see lineages."""
    return (taxon or "").split(" ")[0]


def in_scope(lineage):
    """The key is for the limnoterrestrial taxa: all Eutardigrada and the Echiniscidae"""
    return lineage.get("class") == CLASSES[0] or lineage.get("family") == "Echiniscidae"


def select(images, lineages, per_genus, seed=0):
    """At most per_genus photos of each genus, one per observation, in a random order.
    lineages: genus -> lineage with the genus; names of other ranks are not in it."""
    rng = random.Random(seed)
    images = sorted(images, key=lambda image: image["file_name"])
    rng.shuffle(images)
    chosen, taken, observations = [], Counter(), set()
    for image in images:
        genus = genus_of(image.get("taxon"))
        source = image.get("source_page") or image["file_name"]
        if genus in lineages and in_scope(lineages[genus]) and taken[genus] < per_genus and source not in observations:
            chosen.append(image)
            taken[genus] += 1
            observations.add(source)
    rng.shuffle(chosen)
    return chosen


def build(out_dir, lineages, per_genus, datasets=DATASETS):
    photos_dir = out_dir / "photos"
    if photos_dir.exists():  # it may have answers
        raise SystemExit(f"{photos_dir} exists; move it away first")
    images, annotations = [], defaultdict(list)
    for source in SOURCES:
        data = json.loads((datasets / source / "annotations.json").read_text(encoding="utf-8"))
        images += [{**image, "dataset": source} for image in data["images"]]
        for annotation in data["annotations"]:
            annotations[source, annotation["image_id"]].append(annotation)
    images = [image for image in images if annotations[image["dataset"], image["id"]]]

    photos_dir.mkdir(parents=True)
    truth = {}
    for n, image in enumerate(select(images, lineages, per_genus), start=1):
        photo = photos_dir / f"key_{n:03d}{Path(image['file_name']).suffix.lower()}"
        shutil.copyfile(datasets / image["dataset"] / image["file_name"], photo)
        largest = max(annotations[image["dataset"], image["id"]], key=lambda a: a["bbox"][2] * a["bbox"][3])
        x, y, w, h = largest["bbox"]
        points = largest["keypoints"]
        photo.with_suffix(".json").write_text(json.dumps({
            "path": str(photo), "scale_value": 0.0, "scale_bbox": [],
            "annotations": [{"label": PLACEHOLDER_LABEL, "bbox": [x, y, x + w, y + h],
                             "keypoints": [points[i:i + 2] for i in range(0, len(points), 3)]}]}))
        genus = genus_of(image["taxon"])
        truth[photo.stem] = {"taxon": image["taxon"], "lineage": lineages[genus],
                             **{k: image.get(k) for k in ("file_name", "dataset", "author", "license", "source_page")}}
    (out_dir / "truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False), encoding="utf-8")
    return truth


def known_taxon(key, lineage):
    """The taxon of the key the photo shows: its genus, or its family where the key has no genera; None if neither"""
    by_name = {(t.rank, t.name): t.id for t in key.taxa.values()}
    return next((by_name[rank, lineage[rank]] for rank in reversed(RANKS)
                 if rank in lineage and (rank, lineage[rank]) in by_name), None)


def judge(key, record, lineage):
    """The result of one identification against the true lineage"""
    engine, problems = KeyEngine.from_record(key, record)
    result = engine.conclusion()
    taxon = known_taxon(key, lineage)
    contradicting = []
    if taxon:
        contradicting = [answer.trait for answer, _, agrees in engine.evidence(taxon) if answer.trait and agrees is False]
    if result is None:
        outcome = "open"  # the candidates are of both classes
    else:
        outcome = "right" if lineage.get(result[0]) == result[1] else "wrong"
    return {"outcome": outcome, "result": result, "answers": len(engine.answers), "in_key": taxon is not None,
            "kept": taxon in {t.id for t in engine.candidates()} if taxon else None,
            "contradicting": contradicting, "problems": problems}


def evaluate(key, out_dir):
    truth = json.loads((out_dir / "truth.json").read_text(encoding="utf-8"))
    rows = {}
    for name, entry in truth.items():
        data = json.loads((out_dir / "photos" / f"{name}.json").read_text(encoding="utf-8"))
        record = next((a["identification"] for a in data["annotations"] if a.get("identification")), None)
        if record and record.get("answers"):
            rows[name] = {"taxon": entry["taxon"], **judge(key, record, entry["lineage"])}
    return rows, len(truth)


def summary(rows, total):
    lines = [f"identified: {len(rows)} of {total} photos"]
    for title, known in (("taxon in the key", True), ("genus not in the key", False)):
        part = [r for r in rows.values() if r["in_key"] is known]
        if not part:
            continue
        right = Counter(r["result"][0] for r in part if r["outcome"] == "right")
        count = Counter(r["outcome"] for r in part)
        lines.append(f"\n{title}: {len(part)} photos")
        lines.append(f"  right: {count['right']} (" + ", ".join(f"{rank} {right[rank]}" for rank in RANKS if right[rank])
                     + f"), wrong: {count['wrong']}, no result: {count['open']}")
        if known:
            lines.append(f"  true taxon still among the candidates: {sum(r['kept'] for r in part)} of {len(part)}")
    traits = Counter(trait for r in rows.values() for trait in r["contradicting"])
    if traits:
        lines.append("\nanswers that disagree with the key for the true taxon (a wrong answer, a wrong name of the photo "
                     "or an error of the key):")
        lines += [f"  {trait}: {n}" for trait, n in traits.most_common()]
    wrong = {name: r for name, r in rows.items() if r["outcome"] == "wrong"}
    if wrong:
        lines.append("\nwrong results:")
        lines += [f"  {name}: {r['taxon']} -> {' '.join(r['result'])}" for name, r in wrong.items()]
    return "\n".join(lines)


def worms_lineages(names):
    """The lineages of the names that are genera in WoRMS"""
    from species_key.check_worms import worms_lineage, worms_record
    lineages = {}
    for name in sorted(names):
        record = worms_record(name, "genus") if name else None
        if record:
            lineages[name] = worms_lineage(record["valid_AphiaID"] or record["AphiaID"])
    return lineages


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("build", "evaluate"))
    parser.add_argument("--dir", type=Path, default=DATASETS / "key_test")
    parser.add_argument("--per_genus", type=int, default=4, help="build: the most photos of one genus")
    parser.add_argument("--key", default=DEFAULT_KEY, help="evaluate: key file (default: the key of the app)")
    args = parser.parse_args()
    if args.command == "build":
        names = {genus_of(image.get("taxon")) for source in SOURCES
                 for image in json.loads((DATASETS / source / "annotations.json").read_text(encoding="utf-8"))["images"]}
        truth = build(args.dir, worms_lineages(names), args.per_genus)
        print(f"{len(truth)} photos of {len({t['lineage']['genus'] for t in truth.values()})} genera "
              f"in {args.dir / 'photos'}")
    else:
        print(summary(*evaluate(load_key(args.key), args.dir)))


if __name__ == "__main__":
    main()
