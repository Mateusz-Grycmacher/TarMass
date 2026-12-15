<p align="center"><img src="images/tarmass_logo.png" width="90"></p>

<h1 align="center">TarMass</h1>
<p align="center"><b>Fast and accurate tardigrade biomass estimation from microscope images</b></p>

<p align="center">
<img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white">
<img src="https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white">
<img src="https://img.shields.io/badge/YOLO26--pose-Ultralytics-111F68">
<img src="https://img.shields.io/badge/HRNet-MMPose-0b7285">
<img src="https://img.shields.io/badge/DINOv2-ViT--S%2F14-0467DF">
<img src="https://img.shields.io/badge/ONNX_Runtime-005CED?logo=onnx&logoColor=white">
<img src="https://img.shields.io/badge/OpenCV-5C3EE8?logo=opencv&logoColor=white">
<img src="https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white">
<img src="https://img.shields.io/github/v/release/Mateusz-Grycmacher/TarMass?label=version&color=blue">
<img src="https://img.shields.io/github/license/Mateusz-Grycmacher/TarMass">
</p>

TarMass is a desktop application that **finds tardigrades in microscope photos, measures them and estimates their biomass**. It replaces measuring every animal by hand: you check the detections, correct what is wrong, and get a table and a PDF report.

It was developed in cooperation with **Adam Mickiewicz University in Poznań** and is used in glacial field research in Europe.

<p align="center">
<img src="images/tarmass_usage.gif" width="800">
</p>

**[Quick start](#quick-start)** · **[Limitations](#limitations)** · **[How it works](#how-it-works)** · **[Accuracy](#accuracy)** · **[User manual](docs/manual/index.md)** · **[Releases](https://github.com/Mateusz-Grycmacher/TarMass/releases)**

## What it does

- **Detects** every tardigrade in a photo and tells *Eutardigrada* from *Heterotardigrada*
- **Reads the scale bar**, so the results are in µm
- **Measures** length and width, also of curved animals, and calculates the **biomass**
- **Lets you correct** everything: boxes, keypoints, classes and the scale
- **Exports** a table (`results.csv`) and a PDF report with statistics
- **Helps to identify the genus** of an animal with a key to 101 genera (*experimental*)

It works offline and does not need a GPU.

## Quick start

### 1. Install

**Windows:** download `TarMass-Setup-<version>.exe` from the [latest release](https://github.com/Mateusz-Grycmacher/TarMass/releases/latest) and run it. The models are included and no administrator rights are needed.

**Linux (Docker):**
```bash
git clone https://github.com/Mateusz-Grycmacher/TarMass.git
cd TarMass
curl -LO https://github.com/Mateusz-Grycmacher/TarMass/releases/latest/download/tarmass_weights.zip
unzip tarmass_weights.zip                           # the models
docker compose build cpu                            # or gpu, with an NVIDIA GPU
TARMASS_DATA=~/photos docker compose run --rm cpu   # your photos are in /data in the application
```

<details>
<summary><b>Python environment, without Docker</b></summary>

Python 3.10–3.12. Clone the repository and unzip `tarmass_weights.zip` in it as above, then:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # its comments describe the CUDA and CPU builds of torch
cd src && python run_gui_app.py
```
</details>

<details>
<summary><b>Docker: GPU, display and file owner</b></summary>

- The `gpu` image (CUDA 12.1) needs the NVIDIA Container Toolkit.
- The window needs X11 or XWayland.
- Files are saved as user 1000. If `id -u` gives another number, set `TARMASS_UID` and `TARMASS_GID`, e.g. in a `.env` file.
</details>

### 2. Measure your photos

1. In **Analysis**, choose the folder with your **photos** and a folder for the **results**. The photos should show a scale bar with its value; otherwise enter the scale by hand.
2. Click **1. Detect tardigrades**.
3. Open **Correction** and check the photos, at least the scale of each one.
4. Back in **Analysis**, click **2. Measure**, then **3. Create report**.

Press **F1** in the application for help on the current tab. The [user manual](docs/manual/index.md) describes every step.

<p align="center">
<img src="docs/manual/images/manual_correction_tool.png" width="800"><br>
<i>The Correction tab: every detection can be moved, changed, added or deleted</i>
</p>

## Identification (experimental)

The **Identification** tab helps to find the genus of one animal:

1. Select all photos of the animal (whole body, claws, mouth, eggs) and click **New animal**.
2. Answer the questions about its traits. The key suggests the next one, explains what to look at, and accepts *Cannot see*.
3. Watch which genera remain. You can change any answer later.

The key works from your answers, not from the photos, so the result is only as good as the answers. It has **not been checked by a taxonomist yet**: use it as a hint. See [the manual](docs/manual/identifying.md) and [how the key is made](docs/species_key.md).

<p align="center">
<img src="docs/manual/images/manual_identification.png" width="800"><br>
<i>Photos: Jane V Thomas (<a href="https://www.inaturalist.org/observations/354722309">iNaturalist</a>) and Robert Martin, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></i>
</p>

## Limitations

**Detection, keypoints and classes**
- The models were trained and tested on a **limited set of photos**: 270 from one stereomicroscope setup and 267 from the internet, plus synthetic scenes made from them.
- **Aquatic tardigrades are not covered.** Marine Heterotardigrada were left out of the training, and there are only a few photos of freshwater species.
- The *Heterotardigrada* in the training photos are almost only *Echiniscus* and its relatives. Other genera may be missed or get the wrong class, and the class decides which biomass equation is used.
- On **photos of other microscopes**, especially at a high magnification, about a quarter of the tardigrades are missed. Check such photos in **Correction**.

**Biomass**
- It is an estimate from the length, the width and a general equation for each class, not a weighing. A scale that is wrong by 10 % changes the biomass by about 30 %.

**Identification key**
- **Not all genera are in the key.** It has 101, almost all genera of the land, but no marine ones. An animal of a missing genus can end in a similar one.
- Some rare genera have only a few known traits, and some pairs can hardly be told apart ([list](docs/species_key.md)).
- It ends at the genus and does not name the species.

Corrections from taxonomists and new photos are welcome: please [open an issue](https://github.com/Mateusz-Grycmacher/TarMass/issues).

## How it works

```
photo ──► scale bar ──► tardigrades + 7 keypoints ──► length and width ──► biomass ──► report
```

1. **Scale:** a classifier finds the scale bar and OCR (EasyOCR) reads its value. An older method based on contours [2] can be chosen instead.
2. **Detection and keypoints:** a neural network finds each tardigrade, gives its class and places 7 keypoints: 5 along the body and 2 at the ends of its width, behind the third pair of legs.
3. **Length and width:** a curve through the 5 body points gives the length; the distance between the 2 width points gives the width.
4. **Biomass:** the equations of Hallas & Yeates [3], [4], where *L* is the length in µm and *R* the length-to-width ratio:

   - *Eutardigrada*: $$W = L \pi ({L \over 2R})^2 \times 1.04 \times 10^{-6}\ [\mu g]$$
   - *Heterotardigrada*: $$W = {1 \over 12} L \pi ({L \over R})^2 \times 1.04 \times 10^{-6}\ [\mu g]$$

### Models

Three models can be chosen in the application:

| model | when to use it | how it works | initial weights |
|---|---|---|---|
| **YOLO26m-pose** [1] | many photos, no GPU: the fastest | detects and places the keypoints in one pass | COCO-pose (Ultralytics) |
| **YOLO26 + HRNet** [5], [6] | precise measurements at a moderate speed | YOLO26 finds the animals, HRNet-W32 places the keypoints in a close-up of each | AP-10K animal keypoints [7] |
| **YOLO26 + DINOv2** [8] | the most precise, also on other microscopes; the slowest | the same with DINOv2 ViT-S/14 [9] and a DPT-style neck [10] | DINOv2 (Meta AI) |

## Accuracy

Measured on photos never used for training or for choosing the models: 32 photos of `dataset_270` (630 tardigrades) and the test part of the internet photos (74 tardigrades). Errors are relative to the manual measurement of each animal.

<p align="center"><img src="images/biomass_error_vs_speed.png" width="95%"></p>

| | YOLO26-pose | YOLO26 + HRNet | YOLO26 + DINOv2 |
|---|---|---|---|
| detection recall / precision | 0.960 / 0.931 | 0.960 / 0.931 | 0.960 / 0.931 |
| class accuracy | 0.998 | 0.998 | 0.998 |
| length error, median | 2.7 % | 1.4 % | **1.3 %** |
| width error, median | 8.5 % | 5.0 % | **4.7 %** |
| biomass error, median | 17.2 % | 9.8 % | **9.4 %** |
| biomass error, median, small tardigrades | 22.9 % | 13.7 % | **12.4 %** |
| biomass bias | −3.5 % | **+1.2 %** | +3.8 % |
| internet photos: recall / precision | 0.743 / 0.611 | 0.743 / 0.611 | 0.743 / 0.611 |
| internet photos: class accuracy | 0.909 | 0.909 | 0.909 |
| internet photos: biomass error, median | 18.0 % | 10.4 % | **9.1 %** |
| time per photo with 20 tardigrades, GPU / CPU | **0.05 s / 1.1 s** | 0.33 s / 3.3 s | 0.92 s / 12.7 s |

The times are for an RTX 3060 Laptop GPU and for 4 threads of a Ryzen 7 5800H CPU. The internet test set is small, so its differences are rough. All metrics are in [docs/training.md](docs/training.md#comparison-and-benchmark), and the time for more or fewer tardigrades in [docs/development.md](docs/development.md#time-per-photo).

## Documentation

| | |
|---|---|
| [User manual](docs/manual/index.md) | installation, every step and every control of the application |
| [Identification key](docs/species_key.md) | coverage, limits, sources and how the key counts |
| [Training](docs/training.md) | datasets, and how to train a [model on your own photos](docs/training.md#a-new-keypoint-model-on-your-own-photos) |
| [Development](docs/development.md) | project structure, model weights, tests, Windows installer, releases |
| [Changelog](docs/CHANGELOG.md) | what changed in each version |

The photos and annotations are published in the releases: `dataset_270` in [v1.0.0](https://github.com/Mateusz-Grycmacher/TarMass/releases/tag/v1.0.0), the internet photos in [v1.1.0](https://github.com/Mateusz-Grycmacher/TarMass/releases/tag/v1.1.0).

## Citation

TarMass was presented as a poster at the [15th International Symposium on Tardigrada](https://tardigrada.uj.edu.pl/documents/149510060/0/Symposium+Book/d65a7235-deb1-47f4-b479-7fc69a532cb9) (Kraków, August 2022):

> Buda, Grycmacher & Zawierucha. *TarMass – a fast, accurate and easy to use tool for tardigrade biomass calculation*.

## License
TarMass is licensed under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0), because it uses Ultralytics YOLO, which is AGPL-3.0 (or an Ultralytics Enterprise license); according to Ultralytics, models trained with it are AGPL-3.0 as well. A distributed copy of the app (executable, Docker image), or a service built on it, must come with its complete source code under the same license.

The dataset (`dataset_270`: the photos and their annotations) is licensed separately under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) (CC BY 4.0): it may be used, shared and adapted for any purpose, also commercially, with credit to the authors of the photos, **Jakub Buda** and **Krzysztof Zawierucha**, and a link to the license. See [docs/training.md](docs/training.md#dataset).

The annotated internet photos (`annotate_heter`, `annotate_eutar`) keep the licences of their authors on iNaturalist: CC BY 4.0 (215 photos), CC BY-SA 4.0 (27) and CC0 1.0 (25). The author, licence and source of every photo are in `ATTRIBUTION.md` and `attribution.csv` of the dataset in the release and in its `annotations.json`; the annotations are licensed under CC BY 4.0.

The DINOv2 weights the DINOv2 model started from are by Meta AI ([facebookresearch/dinov2](https://github.com/facebookresearch/dinov2)), licensed under the Apache License 2.0; the HRNet AP-10K weights are by OpenMMLab (Apache-2.0).

## References

[1] Ultralytics YOLO26: https://github.com/ultralytics/ultralytics

[2] Suzuki, S. (1985). Topological structural analysis of digitized binary images by border following. *Computer Vision, Graphics, and Image Processing*, 30(1), 32–46.

[3] Hallas, T. E., & Yeates, G. W. (1972). Tardigrada of the soil and litter of a Danish beech forest. *Pedobiologia*.

[4] Jennings, P. G. (1976). The Tardigrada of Signy Island, South Orkney Islands, with a note on the Rotifera. *British Antarctic Survey Bulletin*, 44, 1–25.

[5] Sun, K., Xiao, B., Liu, D., & Wang, J. (2019). Deep high-resolution representation learning for human pose estimation. *CVPR*, pp. 5693–5703.

[6] MMPose Contributors (2020). OpenMMLab pose estimation toolbox and benchmark. https://github.com/open-mmlab/mmpose

[7] Yu, H., Xu, Y., Zhang, J., Zhao, W., Guan, Z., & Tao, D. (2021). AP-10K: A benchmark for animal pose estimation in the wild. *NeurIPS Datasets and Benchmarks*.

[8] Oquab, M., Darcet, T., Moutakanni, T., et al. (2024). DINOv2: Learning robust visual features without supervision. *Transactions on Machine Learning Research*.

[9] Darcet, T., Oquab, M., Mairal, J., & Bojanowski, P. (2024). Vision transformers need registers. *ICLR*.

[10] Ranftl, R., Bochkovskiy, A., & Koltun, V. (2021). Vision transformers for dense prediction. *ICCV*, pp. 12179–12188.
