"""A test set of the key: internet photos whose genus is known, identified by a person who does not see the genus.

build:    copies the photos under neutral names, each with a json file for the correction tool, and writes the taxa to
          truth.json, outside the folder with the photos. Needs the internet (the lineages come from WoRMS).
closeups: a second set, from figures of open articles: for each animal a photo of the whole body and close-ups of the
          claws, the mouth and the eggs, listed in testset_closeups.yaml. The photos of one set are of one species, not
          always of one specimen.
evaluate: replays the saved answers with the current key and compares the results with truth.json. A change of the
          key can so be checked again without new answers.

The taxa of the first set come from the observations on iNaturalist: they are identifications by other people, not a
certain truth. Those of the close-ups are the identifications of the articles.
Run from src:  python -m species_key.testset build | closeups | evaluate [--dir ...]
"""
import argparse
import json
import random
import re
import shutil
import subprocess
import tempfile
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from species_key.engine import KeyEngine
from species_key.model import DEFAULT_KEY, RANKS, VIEWS, load_key

DATASETS = Path(__file__).resolve().parents[1] / "keypoints_detector/datasets"
CLOSEUP_GROUPS = "results/identification/specimens.json"
CLOSEUPS = Path(__file__).resolve().with_name("testset_closeups.yaml")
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


# ---------------------------------------------------------------- photos from articles
def fetch_pdf(article, path):
    """The PDF of an article (PMC id) from the open data set of PubMed Central"""
    bucket = "https://pmc-oa-opendata.s3.amazonaws.com/"

    def get(url):
        request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()

    keys = re.findall("<Key>(.*?)</Key>", get(f"{bucket}?list-type=2&prefix={article}.").decode())
    key = next((k for k in sorted(keys, reverse=True) if re.fullmatch(rf"({article}\.\d+)/\1\.pdf", k)), None)
    if key is None:
        raise SystemExit(f"{article}: no PDF in {bucket}")
    data = get(bucket + key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def fetch_figure(article, page, number, cache):
    """The figure (the number-th large image) of a page of the article as a BGR array. Needs pdfimages (poppler-utils).
    The files are kept in `cache`."""
    import cv2
    path = cache / f"{article}.pdf"
    if not path.exists():
        fetch_pdf(article, path)
    images_dir = cache / f"{article}_{page}"
    if not images_dir.exists():
        with tempfile.TemporaryDirectory(dir=cache) as temporary:
            # -png and not the raw jpeg files: some are stored as negatives, and only the PDF says so
            subprocess.run(["pdfimages", "-png", "-f", str(page), "-l", str(page), str(path), f"{temporary}/image"],
                           check=True)
            shutil.copytree(temporary, images_dir)
    images = [cv2.imread(str(p), cv2.IMREAD_COLOR) for p in sorted(images_dir.iterdir())]
    return [image for image in images if min(image.shape[:2]) > 300][number - 1]  # without logos


def build_closeups(out_dir, lineages, listing, fetch=fetch_figure, seed=0):
    """The photos of all animals in one folder, and the animals as groups of photos for the Identification tab of the
    app (the format of project/specimens.py) in the folder of the results"""
    import cv2
    photos_dir, groups = out_dir / "photos", out_dir / CLOSEUP_GROUPS
    if photos_dir.exists() or groups.exists():  # it may have answers
        raise SystemExit(f"{photos_dir} or {groups} exists; move it away first")
    sets = list(listing["sets"])
    random.Random(seed).shuffle(sets)
    truth, specimens = {}, []
    photos_dir.mkdir(parents=True)
    for n, item in enumerate(sets, start=1):
        name = f"animal_{n:02d}"
        article = listing["articles"][item["article"]]
        files, counts = [], Counter()
        for photo in item["photos"]:
            if photo["view"] not in VIEWS:
                raise SystemExit(f"{item['taxon']}: unknown view {photo['view']}")
            image = fetch(item["article"], photo["page"], photo.get("image", 1), out_dir / "articles")
            height, width = image.shape[:2]
            x1, y1, x2, y2 = photo["box"]  # as fractions of the figure
            crop = image[round(y1 * height):round(y2 * height), round(x1 * width):round(x2 * width)]
            counts[photo["view"]] += 1
            file = f"{name}_{photo['view']}_{counts[photo['view']]}.png"
            cv2.imwrite(str(photos_dir / file), crop)
            files.append({"file": file, **photo})
        specimens.append({"id": name, "name": name, "folder": str(photos_dir), "identification": {
            "answers": [], "skipped": [], "result": None,
            "photos": [{"file": f["file"], "view": f["view"]} for f in files]}})
        truth[name] = {"taxon": item["taxon"], "lineage": lineages[genus_of(item["taxon"])],
                       "article": item["article"], **article, "photos": files}
    groups.parent.mkdir(parents=True)
    groups.write_text(json.dumps({"schema_version": 1, "specimens": specimens}), encoding="utf-8")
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


def saved_records(out_dir, names):
    """name -> identification, of the groups of photos (closeups) or of the json files of the photos (build)"""
    groups = out_dir / CLOSEUP_GROUPS
    if groups.exists():
        specimens = json.loads(groups.read_text(encoding="utf-8"))["specimens"]
        return {s["id"]: s["identification"] for s in specimens}
    records = {}
    for name in names:
        data = json.loads((out_dir / "photos" / f"{name}.json").read_text(encoding="utf-8"))
        records[name] = next((a["identification"] for a in data["annotations"] if a.get("identification")), None)
    return records


def evaluate(key, out_dir):
    truth = json.loads((out_dir / "truth.json").read_text(encoding="utf-8"))
    rows, records = {}, saved_records(out_dir, truth)
    for name, entry in truth.items():
        record = records.get(name)  # None: the group was deleted in the app
        if record and record.get("answers"):
            rows[name] = {"taxon": entry["taxon"], **judge(key, record, entry["lineage"])}
    return rows, len(truth)


def summary(rows, total):
    lines = [f"identified: {len(rows)} of {total} animals"]
    for title, known in (("taxon in the key", True), ("genus not in the key", False)):
        part = [r for r in rows.values() if r["in_key"] is known]
        if not part:
            continue
        right = Counter(r["result"][0] for r in part if r["outcome"] == "right")
        count = Counter(r["outcome"] for r in part)
        lines.append(f"\n{title}: {len(part)} animals")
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
    parser.add_argument("command", choices=("build", "closeups", "evaluate"))
    parser.add_argument("--dir", type=Path,
                        help="folder of the set (default: key_test, for closeups: key_closeups, in the datasets)")
    parser.add_argument("--per_genus", type=int, default=4, help="build: the most photos of one genus")
    parser.add_argument("--key", default=DEFAULT_KEY, help="evaluate: key file (default: the key of the app)")
    args = parser.parse_args()
    args.dir = args.dir or DATASETS / ("key_closeups" if args.command == "closeups" else "key_test")
    if args.command == "build":
        names = {genus_of(image.get("taxon")) for source in SOURCES
                 for image in json.loads((DATASETS / source / "annotations.json").read_text(encoding="utf-8"))["images"]}
        truth = build(args.dir, worms_lineages(names), args.per_genus)
        print(f"{len(truth)} photos of {len({t['lineage']['genus'] for t in truth.values()})} genera "
              f"in {args.dir / 'photos'}")
    elif args.command == "closeups":
        listing = yaml.safe_load(CLOSEUPS.read_text(encoding="utf-8"))
        truth = build_closeups(args.dir, worms_lineages({genus_of(s["taxon"]) for s in listing["sets"]}), listing)
        print(f"{len(truth)} animals with {sum(len(t['photos']) for t in truth.values())} photos "
              f"in {args.dir / 'photos'}")
    else:
        print(summary(*evaluate(load_key(args.key), args.dir)))


if __name__ == "__main__":
    main()
