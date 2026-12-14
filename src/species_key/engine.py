"""Walks a multi-access key: asks the trait that best narrows the candidates, applies answers, goes back.

Deterministic, without a network or a language model: those may later phrase the questions or observe traits,
but the candidates change only through apply() and restrict(), each with its evidence.

Each candidate taxon has a weight (1 at the start), multiplied by the likelihood of every answer. An answer is
taken to be right with probability `confidence` and a random state otherwise, so for the answered states A of
a trait with the states S:
    likelihood = confidence * P(A | taxon) + (1 - confidence) * |A| / |S|
where P(A | taxon) is the share of the taxon's states in A. When the key does not know the trait of the taxon, it is how
often the other taxa show A, so that a taxon is not lowered only because the key says little about it.
A sure answer (confidence 1) removes the taxa that cannot show A, an unsure one only lowers them, so a wrong guess
can be outweighed by later answers instead of ending in a wrong branch. A taxon whose trait is unknown is kept,
but below the taxa known to show A. A taxon that cannot have the trait at all, because it lacks what the trait
requires (e.g. a claw type when its claws are simple), counts as not showing A.

Many genera differ in traits that are rarely seen on a photo, so the same answers often fit a common genus and a few rare
ones. The ranking therefore also counts how often a taxon is found (_prior), which only orders the taxa: what is
still a candidate, and so the conclusion, depends on the answers alone.
"""
import math
from dataclasses import dataclass

from species_key.model import RANKS


@dataclass(frozen=True)
class Answer:
    states: frozenset
    confidence: float
    origin: str  # user, measurement, ...
    trait: str = ""  # an answer about a trait, or about the lineage:
    rank: str = ""
    name: str = ""


@dataclass(frozen=True)
class Question:
    trait: object  # model.Trait
    gain: float  # expected information gain (bits) over the current candidates
    score: float  # gain per unit of observation cost


def _share(known, states, typical):
    """P(states | taxon): the share of the taxon's states among `states`; as in the other taxa when the trait is unknown.
    :param typical: dict - how often each state is shown (_typical)
    """
    if known is None:
        return sum(typical[s] for s in states)
    return len(known & states) / len(known)


def _typical(trait, taxa):
    """How often the taxa whose trait is known show each state. Every state counts once more than it was seen: one that no
    taxon shows is rare, not impossible, for the taxa whose trait is unknown."""
    seen = {s: 1.0 for s in trait.states}
    for taxon in taxa:
        known = taxon.traits.get(trait.id)
        for s in known or ():
            seen[s] += 1 / len(known)
    total = sum(seen.values())
    return {s: n / total for s, n in seen.items()}


def _prior(taxa):
    """taxon id -> how common it is against the most common one (0-1), from its number of records. The fourth root keeps the
    difference small: a genus with 10 records counts about 5 times less than one with 10 000."""
    most = max(t.records for t in taxa) + 10
    return {t.id: ((t.records + 10) / most) ** 0.25 for t in taxa}


def _entropy(weights):
    total = sum(weights)
    if total <= 0:
        return 0.0
    return -sum(w / total * math.log2(w / total) for w in weights if w > 0)


class KeyEngine:
    def __init__(self, key, min_ratio=0.05):
        self.key = key
        self.min_ratio = min_ratio  # weight, relative to the best taxon, below which a taxon is no longer a candidate
        self.typical = {tid: _typical(trait, key.taxa.values()) for tid, trait in key.traits.items()}
        self.prior = _prior(key.taxa.values())
        self.weights = {t: 1.0 for t in key.taxa}  # from the answers alone
        self.answers = []
        self.skipped = set()
        self._history = []

    # --- state

    def _push(self):
        self._history.append((dict(self.weights), list(self.answers), set(self.skipped)))

    def undo(self):
        """Back one step (answer, restriction or skip); False when there is nothing to undo."""
        if not self._history:
            return False
        self.weights, self.answers, self.skipped = self._history.pop()
        return True

    def answered(self, trait_id):
        return next((a for a in reversed(self.answers) if a.trait == trait_id), None)

    # --- answers

    def apply(self, trait_id, states, confidence=1.0, origin="user"):
        """The specimen shows one of `states` of the trait. An earlier answer about the trait is replaced: the candidates
        are counted again as if it had never been given, so a taxon it removed can come back. Answers about traits that
        do not apply any more (e.g. the claw type when the claws turn out to be simple) are taken back."""
        trait = self.key.traits[trait_id]
        states = frozenset([states] if isinstance(states, str) else states)
        if not states or not states <= trait.states.keys():
            raise ValueError(f"unknown states {set(states - trait.states.keys())} of {trait_id}")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be in [0, 1]")
        self._push()
        answer = Answer(states=states, confidence=confidence, origin=origin, trait=trait_id)
        self.skipped.discard(trait_id)
        if self.answered(trait_id) is None:
            self.answers.append(answer)
            self._weigh(answer)
            return
        self.answers = [answer if a.trait == trait_id else a for a in self.answers]
        self._take_back_not_applying(trait_id)
        self._weigh_again()

    def _weigh(self, answer):
        if not answer.trait:
            for tid, taxon in self.key.taxa.items():
                if taxon.lineage.get(answer.rank) != answer.name:
                    self.weights[tid] *= 1 - answer.confidence
            return
        trait = self.key.traits[answer.trait]
        n = len(trait.states)
        for tid, taxon in self.key.taxa.items():
            lacks = self._lacks_requirement(taxon, trait)
            share = 0.0 if lacks else _share(taxon.traits.get(trait.id), answer.states, self.typical[trait.id])
            self.weights[tid] *= answer.confidence * share + (1 - answer.confidence) * len(answer.states) / n

    def _weigh_again(self):
        self.weights = {t: 1.0 for t in self.key.taxa}
        for answer in self.answers:
            self._weigh(answer)

    def _take_back_not_applying(self, trait_id):
        """Takes back the answers that need another state of the trait than the one answered now"""
        states = self.answered(trait_id).states
        for a in list(self.answers):
            allowed = self.key.traits[a.trait].requires.get(trait_id) if a.trait else None
            if allowed is not None and not states & allowed:
                self._take_back(a.trait)

    def _take_back(self, trait_id):
        """Takes back the answer and those that depend on it"""
        self.answers = [a for a in self.answers if a.trait != trait_id]
        for a in list(self.answers):
            if a.trait and trait_id in self.key.traits[a.trait].requires:
                self._take_back(a.trait)

    @staticmethod
    def _lacks_requirement(taxon, trait):
        """The taxon is known not to have what the trait requires, so it cannot show any state of the trait."""
        return any(taxon.traits.get(rid) is not None and not taxon.traits[rid] & allowed
                   for rid, allowed in trait.requires.items())

    def restrict(self, rank, name, confidence=1.0, origin="user"):
        """The specimen belongs to the taxon `name` of `rank` (e.g. the user knows the class).

        Not for the class predicted by the keypoint detector: it was trained on few, little varied examples and
        may call some Echiniscoidea Eutardigrada, so the key decides from the traits alone."""
        if rank not in RANKS:
            raise ValueError(f"unknown rank {rank}")
        if not self.key.taxa_in(rank, name):
            raise ValueError(f"no taxon of the key in {rank} {name}")
        self._push()
        answer = Answer(states=frozenset([name]), confidence=confidence, origin=origin, rank=rank, name=name)
        self.answers.append(answer)
        self._weigh(answer)

    def skip(self, trait_id):
        """The trait cannot be observed on this specimen: it is not asked again. An earlier answer about it, and those
        that depend on it, are taken back."""
        self._push()
        if self.answered(trait_id) is not None:
            self._take_back(trait_id)
            self._weigh_again()
        self.skipped.add(trait_id)

    # --- candidates

    def ranking(self):
        """(taxon, share) of all taxa with a weight, best first: the weight and how common the taxon is."""
        scores = {t: w * self.prior[t] for t, w in self.weights.items()}
        total = sum(scores.values())
        if total <= 0:
            return []
        ranked = [(self.key.taxa[t], x / total) for t, x in scores.items() if x > 0]
        return sorted(ranked, key=lambda x: (-x[1], x[0].name))

    def candidates(self):
        """Taxa whose weight is at least min_ratio of the best one, in the order of the ranking."""
        limit = self.min_ratio * max(self.weights.values())
        return [t for t, _ in self.ranking() if self.weights[t.id] >= limit]

    def conclusion(self):
        """(rank, name) of the lowest taxon all candidates belong to, e.g. ("family", "Macrobiotidae");
        None when the candidates differ already in class or there are none."""
        cands = self.candidates()
        if not cands:
            return None
        found = None
        for rank in RANKS:
            names = {c.lineage.get(rank) for c in cands}
            if len(names) == 1 and None not in names:
                found = (rank, names.pop())
            elif None not in names or len(names) > 1:
                break
        return found

    def evidence(self, taxon_id):
        """(answer, taxon states or None when unknown, agrees) for each answer about a trait."""
        taxon = self.key.taxa[taxon_id]
        out = []
        for a in self.answers:
            if a.trait:
                known = taxon.traits.get(a.trait)
                out.append((a, known, None if known is None else bool(known & a.states)))
            else:
                out.append((a, None, taxon.lineage.get(a.rank) == a.name))
        return out

    def ask_again(self, views):
        """A new photo: the traits it can show (ids of model.VIEWS) are asked again, also when they were skipped"""
        self.skipped = {t for t in self.skipped if not set(self.key.traits[t].observation.views) & set(views)}

    # --- questions

    def _askable(self, trait, alive):
        return (trait.id not in self.skipped and not self.answered(trait.id)
                and self._unmet_requirement(trait, alive) is None)

    def _unmet_requirement(self, trait, alive):
        for rid, allowed in trait.requires.items():
            answer = self.answered(rid)
            if answer is not None:
                if not answer.states & allowed:
                    return rid
            elif any(self.key.taxa[t].traits.get(rid) is not None and not self.key.taxa[t].traits[rid] & allowed
                     for t in alive):
                return rid  # not yet known whether the trait applies: ask the required trait first
        return None

    def unmet_requirement(self, trait_id):
        """The trait to answer before this one, or whose answer says that this one does not apply (e.g. the claw type of
        simple claws); None when the trait can be answered. An answer to such a trait would wrongly remove all the taxa
        that do not have it."""
        return self._unmet_requirement(self.key.traits[trait_id], [t.id for t in self.candidates()])

    def _gain(self, trait, alive):
        weights = [self.weights[t] * self.prior[t] for t in alive]
        total = sum(weights)
        posterior = {s: [] for s in trait.states}
        for t, w in zip(alive, weights):
            known = self.key.taxa[t].traits.get(trait.id)
            for s in trait.states:
                posterior[s].append(w * _share(known, frozenset([s]), self.typical[trait.id]))
        expected = sum(sum(p) / total * _entropy(p) for p in posterior.values() if sum(p) > 0)
        return _entropy(weights) - expected

    def questions(self, views=None):
        """Traits that still separate the candidates. First those seen on the whole animal, the easiest first, because
        a person can answer them on any photo; then the details, the most information per effort first.
        views: ask only about the traits these photos can show (ids of model.VIEWS); None: about all."""
        alive = [t.id for t in self.candidates()]
        if len(alive) < 2:
            return []
        out = []
        for trait in self.key.traits.values():
            if views is not None and not set(trait.observation.views) & set(views):
                continue
            if not self._askable(trait, alive):
                continue
            gain = self._gain(trait, alive)
            if gain > 1e-9:
                out.append(Question(trait=trait, gain=gain, score=gain / trait.observation.cost))
        return sorted(out, key=self._order)

    @staticmethod
    def _order(question):
        observation = question.trait.observation
        easy = "whole" in observation.views
        return not easy, observation.cost if easy else 0, -question.score, -question.gain, question.trait.id

    def next_question(self, views=None):
        qs = self.questions(views)
        return qs[0] if qs else None

    # --- saving

    def to_record(self, top=5):
        """The identification as plain data (json): the answers to replay it, the result and the best candidates."""
        answers = []
        for a in self.answers:
            item = {"trait": a.trait} if a.trait else {"rank": a.rank, "name": a.name}
            answers.append({**item, "states": sorted(a.states), "confidence": a.confidence, "origin": a.origin})
        conclusion = self.conclusion()
        return {
            "key": self.key.name, "key_version": self.key.version,
            "answers": answers, "skipped": sorted(self.skipped),
            "result": {"rank": conclusion[0], "name": conclusion[1]} if conclusion else None,
            "candidates": [{"name": t.name, "rank": t.rank, "share": round(share, 4)}
                           for t, share in self.ranking()[:top]],
        }

    @classmethod
    def from_record(cls, key, record):
        """An engine with the answers of a saved identification replayed. Returns (engine, problems): answers that
        no longer fit the key (e.g. a trait removed in a newer version) are left out and described in problems."""
        engine, problems = cls(key), []
        for a in (record or {}).get("answers", []):
            try:
                if "trait" in a:
                    engine.apply(a["trait"], a["states"], a.get("confidence", 1.0), a.get("origin", "user"))
                else:
                    engine.restrict(a["rank"], a["name"], a.get("confidence", 1.0), a.get("origin", "user"))
            except (KeyError, ValueError) as e:
                problems.append(f"answer {a} left out: {e}")
        for trait in (record or {}).get("skipped", []):
            if trait in key.traits:
                engine.skip(trait)
            else:
                problems.append(f"skipped trait {trait} is not in the key")
        return engine, problems
