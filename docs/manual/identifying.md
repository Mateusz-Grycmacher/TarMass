# Identifying the tardigrades

**Identify** in the **Correction** bookmark walks an identification key to the genera for one tardigrade. The key asks
one trait at a time, shows which genera remain, and saves your answers with the tardigrade in the `json` file of the
photo.

The key covers 42 genera of Eutardigrada, after Bingemer & Hohberg (2017) and Pilato & Binda (2010). Heterotardigrada
go only to the family Echiniscidae, because its genera are not in the key yet. The class found by the detection is not
used: the key decides from your answers only. Check the result against the sources named in the window.

## Starting

1. Open a photo in the **Correction** bookmark.
2. Click the rectangle, the label or a keypoint of the tardigrade.
3. Click **Identify**.

The window shows the photo of the animal on the left. Zoom with the mouse wheel and drag it to move.

## Answering

- **Trait** shows the suggested trait first: the one that separates the remaining genera best for the least effort.
  Traits seen at a low magnification come before the details of the mouth parts. Any other trait can be chosen from
  the list too.
- Under the question, **Look at** says where and at which magnification the trait is seen.
- Tick the state the animal shows. If you cannot decide between two states, tick both.
- Choose how sure you are:
  - **Sure** removes the genera that cannot show the state;
  - **Probably** and **Not sure** only lower them, so a later answer can still bring them back.
- Click **Answer**.
- **Cannot see** skips a trait that is not visible on this animal; it is not asked again.
- **Undo** takes back the last answer or skip. **Start again** clears all answers.

Most traits below the class need a magnification of 40–100× with oil immersion. On a photo of the whole animal at a
low magnification, the key usually ends at the class. Photos of the claws and of the mouth parts go further.

## The candidates

- The table lists the remaining genera with their share of the weight, best first.
- The line above it shows the lowest taxon all of them belong to, e.g. *So far: family Macrobiotidae*.
- Click a genus to see its classification, how each answer agrees with it (✓ agrees, ✗ disagrees, ? not known in the
  key) and its sources.
- A genus whose trait is not known in the key is kept, but below the genera known to show it. A few genera have only a
  few traits in the key, so the result may stay above the genus.

## Saving

**Save** keeps the answers with the tardigrade. They are written to the `json` file of the photo as `identification`
with the next save (at once with **Autosave**). The rectangle of the tardigrade shows the result when you point at it.
Opening **Identify** again continues from the saved answers.

**2. Measure** writes the result to the columns `taxon` and `taxon_rank` of `results.csv`. **3. Create report** adds
it to the label of the tardigrade on the photos and lists the identified taxa in a table of `BiomassReport.pdf`.

Running the detection (**1. Detect tardigrades**) again asks before it replaces an identified photo; see
[Detecting again](correcting.md#detecting-again).
