# Identification key (in development)

`src/species_key` holds a multi-access key to tardigrade genera and an engine that walks it. The app asks its questions
in the bookmark **Identification** (see the user manual, *Identifying the tardigrades*). There is no image analysis yet: the
answers come from a person.

## The key as data

`src/species_key/data/tardigrada_genera.yaml` holds:

- **sources**: each with its citation, link and licence, and what the key takes from it;
- **traits**: e.g. claw type, macroplacoids, ventral lamina. For each trait the file gives:
  - its states;
  - a question;
  - where and how it is observed: region of the body, magnification, effort and `views`, the photos that can show it
    (`whole` animal, `claws`, `mouth`, `eggs`);
  - `help`: what the structure is and what it is mixed up with, for people who do not know the term. These texts are
    general knowledge in our own words and are not yet checked by a taxonomist;
  - the traits it `requires` (e.g. the claw type is asked only when claws are present);
  - optionally images of its states (see below);
- **taxa**: each with its rank, lineage, sources and the states it can show. A trait that is not listed for a
  taxon is unknown.

Coverage:

| Group | Level | Source |
| --- | --- | --- |
| Eutardigrada | 78 of the 80 genera accepted in WoRMS | Bingemer & Hohberg (2017), key to the eutardigrades of European soils; Pilato & Binda (2010), keys to the genera of Milnesiidae, Eohypsibiidae, Calohypsibiidae, Macrobiotidae and the claw types of Murrayidae; Gąsiorek et al. (2019), genera of Isohypsibioidea; later articles for single genera, named in the key |
| Heterotardigrada of the land | 23 of 24 genera: 22 of Echiniscidae, and Oreella | Gąsiorek & Michalczyk (2020), Claxton & Kristensen (2011), and articles on single genera, named in the key |
| All | ranks above the genus | WoRMS (World List of Tardigrada) |

Limits of the current key:

- Marine tardigrades are not in the key, so an aquatic heterotardigrade gets a wrong result or none.
- Genera that are left out: Fujiscon (Pilato & Binda do not accept it), Emydium (a doubtful name from 1840) and Halobiotus
  (lives in the sea).
- Genera described in articles but not yet in WoRMS, such as Parahypsibius and Arctodiphascon, are not in the key. Their
  animals end in the older genus or near it (Hypsibius, Diphascon).
- Rare genera with only a few known traits: Cryoconicus, Insulobius, Kararehius, Kopakaius, Microhypsibius, Thalerius and
  Zealandiscus. Their full descriptions are not open, so the key knows only what an abstract or a later article says.
- The genera of Echiniscidae differ in small details of the plates, the eyes and the colour. The colour and often the
  eyes are lost on a slide, so a mounted animal often ends in the family.
- Some traits of the new genera come from an abstract or from the description of one species, named in the sources.
- Pairs that the key can hardly tell apart: Acutuncus and Mixibius, Bertolanius and Austeruseus, Macrobiotus and
  Sisubiotus, Ramazzottius and Notahypsibius, Itaquascon and Raribius, Adropion, Guidettion
  and Kararehius, Astatumen and Insulobius.
- Macrobiotus and Mesobiotus are separated by the number of macroplacoids (two or three), so a wrong count gives the other
  genus. Macrobiotus is meant in its present, narrower sense: older works put species of Mesobiotus in it.
- Ramazzottius and Sarascon differ in the key only in the shape of the claws.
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
engine.apply("eggs", "smooth_in_exuvia")  # replaces the earlier answer, the candidates are counted again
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
`confidence`, and otherwise as a random state. When the key does not know a trait of a taxon, the answer counts for it as
often as the other taxa show that state. So a taxon is not lowered only because the key says little about it: a common state
lowers it a little, a rare one a lot.

| Answer | Taxon known to show the answered state | Taxon with the trait unknown | Taxon known not to show it |
| --- | --- | --- | --- |
| sure | kept | lowered | removed |
| unsure | kept | lowered | lowered |

Because a wrong answer only lowers a taxon, later answers can still bring it back.

### The detector class is not used

The class predicted by the keypoint detector (eutar/heter) is not an input of the key. The detector learned it
from few, little varied examples, so it may call some Echiniscoidea Eutardigrada. The key decides the class from
the traits.

### Common and rare genera

The same answers often fit a common genus and a few rare ones. The ranking therefore also counts how often a genus is
found: its number of records in GBIF (`records`), as the fourth root, so a genus with 10 records counts about 5 times
less than one with 10 000. This only orders the candidates and the questions. Which genera are still candidates, and so the
result, depends on the answers alone.

## Test set

`species_key/testset.py` tests the key on the annotated internet photos whose genus is known (from src):

1. `python -m species_key.testset build` copies the photos to `keypoints_detector/datasets/key_test/photos` under neutral
   names, at most 4 per genus and one per observation. The taxa go to `key_test/truth.json`. Every tardigrade has the
   label `eutar`, also the Heterotardigrada, so that the label does not tell the class.
2. Open `key_test/photos` in the app as the folder of the photos and of the results, select a photo
   and its tardigrade in **Correction**, click **Identify** and answer without looking into `truth.json`.
3. `python -m species_key.testset evaluate` reports how often the result is right and at which rank, whether the true
   taxon is still among the candidates, and which answers disagree with the key for the true taxon.

The answers are replayed with the current key, so a change of the key can be checked without answering again. The set
also has genera that the key does not have: there the right result is a higher rank, and a genus is an error. The taxa
are the identifications of iNaturalist observations, so some may be wrong.

### Photos with close-ups

On most photos of the whole animal only a few traits can be seen. `python -m species_key.testset closeups` builds a second
set in `keypoints_detector/datasets/key_closeups`, from figures of open articles (CC BY 4.0). For each animal it has a photo
of the whole body and close-ups of the claws, the mouth and, where the article shows them, the eggs.
`testset_closeups.yaml` lists the articles and the page, figure and box of each photo; the figures come from the PDF files
of the articles in PubMed Central (needs `pdfimages` from poppler-utils). In the app choose `key_closeups/photos` as
the folder of the photos and `key_closeups/results` as the folder of the results: the animals are ready in the bookmark
**Identification**. Then run `python -m species_key.testset evaluate --dir
keypoints_detector/datasets/key_closeups`.

The photos of one animal are of one species, but not always of one specimen: the articles show the holotype and the
paratypes. The set is not for measuring, as the keypoints are placeholders. The articles chose
their best photos, so expect better results here than on everyday photos.

## Next steps

- Have the traits of the genera checked by a taxonomist, first those of Echiniscidae.
- Add drawings or photos of the trait states.
- Answer the test set and extend the key where it fails.
