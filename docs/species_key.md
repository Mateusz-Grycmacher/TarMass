# Identification key (in development)

`src/species_key` holds a multi-access key to tardigrade genera and an engine that walks it. This is stage 0:
there is no GUI and no image analysis yet, and the app does not use the key.

## The key as data

`src/species_key/data/tardigrada_genera.yaml` holds:

- **sources**: each with its citation, link and licence, and what the key takes from it;
- **traits**: e.g. claw type, macroplacoids, ventral lamina. For each trait the file gives:
  - its states;
  - a question;
  - where and how it is observed (region of the body, magnification, effort);
  - the traits it `requires` (e.g. the claw type is asked only when claws are present);
  - optionally images of its states (see below);
- **taxa**: each with its rank, lineage, sources and the states it can show. A trait that is not listed for a
  taxon is unknown.

Coverage:

| Group | Level | Source |
| --- | --- | --- |
| Eutardigrada | 42 of the 80 genera accepted in WoRMS | Bingemer & Hohberg (2017), key to the eutardigrades of European soils; Pilato & Binda (2010), keys to the genera of Milnesiidae, Eohypsibiidae, Calohypsibiidae, Macrobiotidae and the claw types of Murrayidae |
| Heterotardigrada | family Echiniscidae only | Gąsiorek & Michalczyk (2020), Gąsiorek et al. (2020) |
| All | ranks above the genus | WoRMS (World List of Tardigrada) |

Limits of the current key:

- Most genera of Hypsibiidae and Isohypsibiidae outside European soils are missing, e.g. Thulinius, Pseudobiotus,
  Dianea, Acutuncus and Mixibius.
- The genera of Echiniscidae (Echiniscus, Pseudechiniscus, ...) are missing, so an echiniscid ends in the family.
- Macrobiotus and Mesobiotus are not separated by these traits, so a walk ends in the family Macrobiotidae.
- A few genera have only a few traits in the key (e.g. Limmenius, Itaquascon, Haplomacrobiotus). Other taxa whose
  traits are unknown cannot be ruled out against them, so such a walk may end above the genus.

`python -m species_key.check_worms` (run from `src`, needs the internet) checks the names and lineages against WoRMS
and lists the accepted genera that the key does not have yet.

### How the content is written

The character states are facts written in our own words. No text, key couplets or figures are copied from the
sources. Bingemer & Hohberg (2017) is free to read for scientific use but is not under an open licence. Pilato &
Binda (2010) is used through its taxonomic treatments extracted by Plazi, which are CC0. The Echiniscidae papers are
CC BY 4.0. The online key tardigrada.help is all rights reserved: it is only a guide to its sources, nothing is
taken from it. Check a result against the sources before relying on it.

### Images of trait states

A trait can list drawings or photos per state (`images`), stored in `src/species_key/data/images`. Each image has a
credit and a licence, which must be CC0-1.0, CC-BY-4.0, CC-BY-SA-4.0 or `own` (drawn or photographed for TarMass).
Figures of articles that are not under an open licence are never added; their characters can be redrawn as new,
simplified schemes. `load_key()` rejects an image without a credit, with another licence or without its file.
There are no images yet.

### Checking the file

`load_key()` checks every reference when it reads the file: traits, states, sources, ranks and `requires`. An
error names the taxon or trait that is wrong.

## The engine

```python
from species_key import KeyEngine, load_key

engine = KeyEngine(load_key())
question = engine.next_question()        # the trait with the most information per unit of effort
engine.apply("claw_type", "macrobiotus")  # a sure answer
engine.apply("eggs", "free_ornamented", confidence=0.7)  # an unsure answer
engine.skip("ventral_lamina")             # cannot be seen on this specimen
engine.undo()
engine.candidates(), engine.conclusion()  # e.g. ("family", "Macrobiotidae")
engine.evidence("macrobiotus")            # each answer and whether the taxon agrees
```

### Choosing the next question

The engine asks the trait with the largest expected information gain (in bits) divided by its observation
effort. A trait is not asked again once it is answered or skipped. A trait whose required trait was answered
otherwise is not asked at all.

### Weighting the candidates

Each answer multiplies the weight of every taxon by a likelihood. The answer counts as right with probability
`confidence`, and otherwise as a random state.

| Answer | Taxon known to show the answered state | Taxon with the trait unknown | Taxon known not to show it |
| --- | --- | --- | --- |
| sure | kept | lowered | removed |
| unsure | kept | lowered | lowered |

Because a wrong answer only lowers a taxon, later answers can still bring it back.

### The detector class is not used

The class predicted by the keypoint detector (eutar/heter) is not an input of the key. The detector learned it
from few, little varied examples, so it may call some Echiniscoidea Eutardigrada. The key decides the class from
the traits.

## Next steps

- Add the genera of Echiniscidae and other Heterotardigrada from open sources.
- Add drawings or photos of the trait states.
- Build a small test set from the annotated internet photos whose taxon is known at least to the genus.
