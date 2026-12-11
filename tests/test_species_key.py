import copy

import pytest
import yaml

from species_key import DEFAULT_KEY, KeyEngine, KeyFileError, load_key, parse_key


@pytest.fixture(scope="module")
def key():
    return load_key()


@pytest.fixture(scope="module")
def raw():
    with open(DEFAULT_KEY, encoding="utf-8") as f:
        return yaml.safe_load(f)


def walk(key, taxon_id, max_steps=40):
    """Answer each question as the taxon would (its first state); skip the traits unknown for it."""
    engine = KeyEngine(key)
    taxon = key.taxa[taxon_id]
    for _ in range(max_steps):
        q = engine.next_question()
        if q is None:
            break
        states = taxon.traits.get(q.trait.id)
        if states is None:
            engine.skip(q.trait.id)
        else:
            engine.apply(q.trait.id, sorted(states)[0])
    return engine


def test_default_key_is_consistent(key):
    assert key.version
    assert {"bingemer2017", "pilato2010", "gasiorek2020", "worms"} <= key.sources.keys()
    assert all(t.sources for t in key.taxa.values())
    assert set(key.taxa_in("class", "Heterotardigrada")) == {"echiniscidae"}
    assert len(key.taxa_in("class", "Eutardigrada")) == 42


# Genera with few traits in the key: other taxa whose traits are unknown cannot be ruled out.
SPARSE = {"limmenius", "milnesioides", "itaquascon", "pilatobius", "calohypsibius", "haplomacrobiotus"}


@pytest.mark.parametrize("taxon_id", list(load_key().taxa))
def test_every_taxon_ends_on_top(key, taxon_id):
    ranking = walk(key, taxon_id).ranking()
    assert taxon_id in [t.id for t, share in ranking if share == pytest.approx(ranking[0][1])]


@pytest.mark.parametrize("taxon_id", [t for t in load_key().taxa if t not in SPARSE | {"macrobiotus", "mesobiotus"}])
def test_described_taxon_is_reached(key, taxon_id):
    engine = walk(key, taxon_id)
    assert [t.id for t in engine.candidates()] == [taxon_id]
    taxon = key.taxa[taxon_id]
    assert engine.conclusion() == (taxon.rank, taxon.name)


def test_macrobiotus_and_mesobiotus_end_in_the_family(key):
    engine = walk(key, "macrobiotus")
    assert {t.id for t in engine.candidates()} == {"macrobiotus", "mesobiotus"}
    assert engine.conclusion() == ("family", "Macrobiotidae")


def test_known_class_restricts_the_candidates(key):
    engine = KeyEngine(key)
    engine.restrict("class", "Heterotardigrada")
    assert [t.id for t in engine.candidates()] == ["echiniscidae"]
    assert engine.conclusion() == ("family", "Echiniscidae")
    assert engine.next_question() is None
    with pytest.raises(ValueError):
        engine.restrict("class", "Mesotardigrada")


def test_unsure_answer_only_lowers_the_weight(key):
    engine = KeyEngine(key)
    engine.restrict("class", "Eutardigrada")
    engine.apply("claw_type", "hypsibius", confidence=0.6)  # wrong for Macrobiotus
    ranked = [t.id for t, _ in engine.ranking()]
    assert "macrobiotus" in ranked and ranked.index("hypsibius") < ranked.index("macrobiotus")
    for trait in ("peribuccal_lamellae", "peribuccal_papulae", "ventral_lamina", "buccal_tube_bend",
                  "microplacoid_position", "eggs"):
        engine.apply(trait, key.taxa["macrobiotus"].traits[trait])
    ranked = [t.id for t, _ in engine.ranking()]
    assert set(ranked[:2]) == {"macrobiotus", "mesobiotus"}  # back on top; taxa with unknown traits stay below
    assert "hypsibius" not in ranked  # no lamellae: removed by the sure answers


def test_sure_answer_removes_and_undo_restores(key):
    engine = KeyEngine(key)
    engine.apply("claws", "none")
    ranked = engine.ranking()
    assert {t.id for t, share in ranked if share == pytest.approx(ranked[0][1])} == {"apodibius", "necopinatum"}
    assert "milnesium" not in {t.id for t, _ in ranked}
    assert engine.undo()
    assert len(engine.candidates()) == len(key.taxa)
    assert not engine.answers
    assert not engine.undo()


def test_unknown_trait_keeps_the_taxon(key):
    engine = KeyEngine(key)
    engine.apply("eggs", "free_ornamented")
    ids = {t.id for t in engine.candidates()}
    assert {"macrobiotus", "minibiotus", "ramazzottius"} <= ids  # Ramazzottius: eggs not in the key
    assert "hypsibius" not in ids


def test_required_trait_is_not_asked(key):
    engine = KeyEngine(key)
    engine.apply("claws", "none")
    asked = {q.trait.id for q in engine.questions()}
    assert "claw_type" not in asked and "claw_kind" not in asked
    engine = KeyEngine(key)
    engine.restrict("class", "Eutardigrada")
    assert "drop_thickening" not in {q.trait.id for q in engine.questions()}  # pharyngeal tube not known yet
    engine.apply("pharyngeal_tube", "present")
    assert "drop_thickening" in {q.trait.id for q in engine.questions()}


def test_skipped_and_answered_traits_are_not_asked_again(key):
    engine = KeyEngine(key)
    first = engine.next_question().trait.id
    engine.skip(first)
    second = engine.next_question().trait.id
    assert second != first
    engine.apply(second, sorted(key.traits[second].states)[0])
    assert {first, second}.isdisjoint(q.trait.id for q in engine.questions())


def test_questions_prefer_cheap_traits(key):
    qs = KeyEngine(key).questions()
    assert all(a.score >= b.score for a, b in zip(qs, qs[1:]))
    assert all(q.gain > 0 for q in qs)


def test_evidence(key):
    engine = KeyEngine(key)
    engine.restrict("class", "Eutardigrada")
    engine.apply("claw_type", "macrobiotus")
    engine.apply("eggs", "free_ornamented")
    ev = engine.evidence("richtersius")
    assert ev[0][2] is True  # lineage
    assert ev[1][2] is True
    assert ev[2][1] is None and ev[2][2] is None  # eggs of Richtersius not in the key
    assert engine.evidence("hypsibius")[1][2] is False


def test_invalid_answers(key):
    engine = KeyEngine(key)
    with pytest.raises(ValueError):
        engine.apply("claws", "five")
    with pytest.raises(ValueError):
        engine.apply("claws", "none", confidence=1.5)


@pytest.mark.parametrize("break_it, message", [
    (lambda d: d["taxa"]["milnesium"]["traits"].update(wings="present"), "unknown trait"),
    (lambda d: d["taxa"]["milnesium"]["traits"].update(claws="five"), "unknown states"),
    (lambda d: d["taxa"]["milnesium"].update(sources=["nobody2020"]), "unknown source"),
    (lambda d: d["taxa"]["milnesium"].update(rank="kingdom"), "unknown rank"),
    (lambda d: d["traits"]["claw_type"].update(requires={"wings": ["present"]}), "unknown trait"),
    (lambda d: d["traits"]["claw_type"].update(requires={"claws": ["five"]}), "unknown states"),
])
def test_inconsistent_key_is_rejected(raw, break_it, message):
    data = copy.deepcopy(raw)
    break_it(data)
    with pytest.raises(KeyFileError, match=message):
        parse_key(data)


def test_images_need_an_open_licence_and_the_file(raw, tmp_path):
    data = copy.deepcopy(raw)
    image = {"file": "claw_macrobiotus.png", "credit": "TarMass", "licence": "own"}
    data["traits"]["claw_type"]["images"] = {"macrobiotus": [image]}
    with pytest.raises(KeyFileError, match="not found"):
        parse_key(data, images_dir=tmp_path)
    (tmp_path / "claw_macrobiotus.png").write_bytes(b"png")
    key = parse_key(data, images_dir=tmp_path)
    assert key.traits["claw_type"].images["macrobiotus"][0].credit == "TarMass"
    broken_images = ((dict(image, licence="All rights reserved"), "licence"), (dict(image, credit=""), "credit"))
    for broken, message in broken_images:
        data["traits"]["claw_type"]["images"] = {"macrobiotus": [broken]}
        with pytest.raises(KeyFileError, match=message):
            parse_key(data, images_dir=tmp_path)
    data["traits"]["claw_type"]["images"] = {"wings": [image]}
    with pytest.raises(KeyFileError, match="unknown state"):
        parse_key(data, images_dir=tmp_path)


def test_record_round_trip(key):
    engine = KeyEngine(key)
    engine.apply("claw_type", "macrobiotus")
    engine.apply("eggs", "free_ornamented", confidence=0.7)
    engine.skip("ventral_lamina")
    record = engine.to_record()
    rank, name = engine.conclusion()
    assert record["result"] == {"rank": rank, "name": name}
    assert record["candidates"][0]["share"] >= record["candidates"][-1]["share"]
    assert record["key_version"] == key.version and record["skipped"] == ["ventral_lamina"]
    again, problems = KeyEngine.from_record(key, record)
    assert not problems
    assert again.weights == pytest.approx(engine.weights) and again.skipped == engine.skipped
    assert again.to_record() == record
    assert again.undo() and not again.skipped  # the replay can be undone


def test_record_from_an_older_key(key):
    record = {"answers": [{"trait": "wings", "states": ["present"]}, {"trait": "claws", "states": ["none"]},
                          {"trait": "claws", "states": ["five"]}], "skipped": ["tail"]}
    engine, problems = KeyEngine.from_record(key, record)
    assert len(problems) == 3
    assert [a.trait for a in engine.answers] == ["claws"]
    assert KeyEngine.from_record(key, None)[0].answers == []


def test_answer_removes_taxa_without_what_the_trait_requires(key):
    engine = KeyEngine(key)
    engine.apply("claw_type", "macrobiotus")  # implies double claws
    ids = {t.id for t, _ in engine.ranking()}
    assert "echiniscidae" not in ids  # simple claws
    assert "apodibius" not in ids  # no claws
    assert engine.conclusion() == ("class", "Eutardigrada")
