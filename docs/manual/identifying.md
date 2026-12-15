# Identifying the tardigrades

!!! warning "Experimental"
    The identification is under development. The key does not have all genera, and neither its content nor its results
    have been checked by a taxonomist. Use the result as a hint, not as an identification ready to publish.

The **Identification** bookmark walks an identification key to the genera for one animal. You choose the photos that show
the animal; the key asks one trait at a time, shows which genera remain, and saves your answers. The photos need no
detection, so close-ups of the claws or the mouth can be used as they are.

The key covers 101 genera, almost all that live on land: 78 of Eutardigrada and 23 of Heterotardigrada (22 armoured
genera of Echiniscidae, and Oreella). Marine tardigrades are not in it. An animal of a genus that the key does not have can end
in a similar one. The class found by the detection is not
used: the key decides from your answers only. Check the result against the sources named in the bookmark.

![The Identification bookmark](images/manual_identification.png)

*Photos: Jane V Thomas ([iNaturalist](https://www.inaturalist.org/observations/354722309)) and Robert Martin,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).*

## One animal from several photos

Most traits cannot be seen on a photo of the whole animal, so use all photos you have of it. The bookmark works with the
folders of the photos and of the results chosen in **Analysis**; if one is missing, it has a button to choose it.

1. In **Photos**, select all photos of one animal: click them with **Ctrl**, or the first and the last one with **Shift**.
   Double-click a photo to see it large.
2. Click **New animal**. The animal appears in **Animals** and opens on the right.
3. Click each photo in the row under the large one and choose in **Shows** what it shows: the whole animal, the claws, the
   mouth and pharynx, or the eggs. A file with `claw`, `mouth`, `bucc`, `pharyn` or `egg` in its name is set
   automatically.
4. Answer the questions (see [Answering](#answering)).

The key suggests only traits that the photos can show. When you choose a trait, the bookmark turns to a photo of that part.
Zoom the large photo with the mouse wheel and drag it to move.

- **Add to animal** adds the photos selected in **Photos** to the opened animal. **Add photos** adds files from any other
  folder.
- **Remove** takes a photo off the animal; the file stays on the disk. An animal keeps at least one photo.
- One photo can belong to several animals, e.g. when it shows two of them. The names of the animals are under the name of
  the photo.

**From folder…** makes an animal from all photos of a folder. If the folder has only subfolders with photos, each subfolder
becomes one animal with the name of the subfolder.

Keep close-ups out of the folder you measure, e.g. in a subfolder: **1. Detect tardigrades** reads all photos directly in
the chosen folder, also the close-ups.

## A tardigrade from the Correction bookmark

To have the taxon in `results.csv` and in the report, identify the detected tardigrade:

1. Open its photo in the **Correction** bookmark and click its rectangle, its label or a keypoint.
2. Click **Identify**. The **Identification** bookmark opens with the tardigrade cut out of the photo.
3. Add the close-ups of this animal, if you have them, and answer the questions.

These tardigrades are in the list **Animals** too, with the name of the photo and the number of the tardigrade.

## Answering

- **Traits**, the list on the right, has all traits, grouped by the part of the animal they are seen on. A trait always
  stays in the same place. Click one to open its question:

  | in the list | meaning |
  |---|---|
  | green tick | answered; your answer is under the name |
  | arrow, bold | suggested: the trait that separates the remaining genera best for the least effort |
  | dash, *cannot see* | skipped |
  | grey | cannot be answered: it does not apply after your answers (e.g. the claw type of simple claws), or another trait must be answered first |

- After each answer the suggested trait opens by itself, so you can simply answer one question after another.
- Under the question, **Look at** says where and at which magnification the trait is seen.
- The text below it says what the structure is, how to recognise it and what it is often mixed up with. These texts have
  not been checked by a taxonomist yet.
- Tick the state the animal shows. If you cannot decide between two states, tick both.
- Choose how sure you are:
  - **Sure** removes the genera that cannot show the state;
  - **Probably** and **Not sure** only lower them, so a later answer can still bring them back.
- Click **Answer**.
- **Cannot see** skips a trait that is not visible on the photos. It is suggested again only when you add a photo that can
  show it. Not seeing a structure does not mean that it is absent: choose **Cannot see**, not *absent*.
- To change an earlier answer, click its trait in **Traits**, tick the right state and click **Change answer**. The candidates are counted again, so a
  genus removed by the wrong answer comes back. Answers that depended on the changed one (e.g. the claw type, when the
  claws turn out to be simple) are taken back, and the bookmark names them.
- **Undo** takes back the last answer, change or skip. **Start again** clears all answers.

Most traits below the class need a magnification of 40–100× with oil immersion. On a photo of the whole animal at a
low magnification, the key usually ends at the class. Photos of the claws and of the mouth parts go further. When the
photos show nothing more that separates the genera, the bookmark names the close-ups that would help.

## The candidates

- The table lists the remaining genera with their shares, best first. Of genera that fit the answers equally well, the one
  found more often (by its records in GBIF) comes first; a rare genus is never removed for being rare.
- The line above it shows the lowest taxon all of them belong to, e.g. *So far: family Macrobiotidae*.
- Click a genus to see its classification, how each answer agrees with it (✓ agrees, ✗ disagrees, ? not known in the
  key) and its sources.
- The genera of armoured tardigrades differ in the plates, the eyes and the colour. The colour, and often the eyes, are lost
  on a slide, so note them while the animal is fresh.
- A genus whose trait is not known in the key is kept, usually below the genera known to show it. A few genera have only a
  few traits in the key, so the result may stay above the genus.

## The list of animals

- Click an animal to continue from its saved answers. Under its name is the result so far.
- **Rename** changes the name of an animal made from photos.
- **Delete** removes the animal and its answers after a question. The photos stay, and so does a detected tardigrade.
- **Export** writes all animals to `identification/identifications.csv` in the results folder; see
  [the files](reference.md#identification).

## Saving

The answers are saved after every click; there is no save button.

- An animal made from photos is saved in `identification/specimens.json` in the results folder. A photo that is no longer
  in its folder is shown as **Not found**. If you move the whole folder, choose it as the folder of the photos.
- A detected tardigrade is saved in the `json` file of its photo. If **Autosave** is off and the photo is open in
  **Correction**, the answers wait for **Save** (**Ctrl+S**). Its rectangle shows the result when you point at it.

For a detected tardigrade, **2. Measure** writes the result to the columns `taxon` and `taxon_rank` of `results.csv`, and
**3. Create report** adds it to the label of the tardigrade on the photos and lists the identified taxa in a table of
`BiomassReport.pdf`. The taxa are marked as experimental there too. Animals made from photos have no length or biomass: they are only in `identifications.csv`.

Running the detection (**1. Detect tardigrades**) again asks before it replaces a photo with an identified tardigrade; see
[Detecting again](correcting.md#detecting-again).
