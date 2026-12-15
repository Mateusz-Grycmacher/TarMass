# Development

For people who work on the code: the models, their weights, the tests, the installer and the releases. To use the
application, start with the [README](../README.md) and the [user manual](manual/index.md); to train the models, see
[training.md](training.md).

## Project structure

```
src/
├── gui/                 PyQt5 application and correction tool
├── keypoints_detector/
│   ├── yolo/            YOLO26-pose training, evaluation, ONNX export
│   ├── hrnet/           HRNet (MMPose) configs, training, top-down inference, ONNX export
│   ├── dinov2/          DINOv2 ViT backbone and DPT neck for MMPose (configs in hrnet/configs)
│   ├── open_dataset/    internet photos: download, pre-annotation, COCO, release package
│   ├── splits/          the shared train / val / test split
│   ├── metrics.py       evaluation shared by all models
│   ├── morphometry.py   length, width and biomass from the keypoints (app and evaluation)
│   ├── evaluate_sets.py   accuracy of the approaches on several photo sets
│   ├── compare_models.py  accuracy per group of tardigrades on one split
│   ├── benchmark.py     speed and memory of the approaches (GPU, CPU, ONNX)
│   └── EDA.ipynb        exploratory data analysis
├── synthetic/           synthetic training scenes and scale bars
├── scale_detector/      scale-bar detection and OCR
├── species_key/         identification key (YAML) and its engine, experimental
├── project/             photos, results and identified animals on the disk
├── report/              PDF report generation
├── selftest.py          self-test of an installed copy (tarmass-cli selftest)
└── estimate_biomass.py  geometry and biomass calculation
tests/                   unit tests (pytest)
packaging/               PyInstaller spec and the Windows installer (Inno Setup)
.github/workflows/       releases and the installer build (GitHub Actions)
docs/                    user manual (mkdocs), training, changelog
```

## Machine learning

- **Keypoint approaches** trained on one shared split: YOLO26m-pose (zoom augmentation, oversampling of the rare class), a top-down YOLO26 + HRNet pipeline (MMPose; UDP heatmaps with DARK decoding, rotation ±180°, higher loss weight of the width points), and YOLO26 + DINOv2 (a ViT backbone and a DPT neck written for MMPose, frozen then layer-wise fine-tuning)
- **Synthetic training data**: tardigrades of the train split cut out with SAM 2.1, re-posed with their keypoints and pasted on procedural and real backgrounds through a simulated microscope, with the classes balanced (`src/synthetic/`)
- **Evaluation that follows the biomass**: detection without classes, classification, keypoint error, where the width is measured along the body, and the relative error of length, width and biomass computed exactly as in the app; all of it overall, per object size and per crowding (isolated / touching / overlapping tardigrades) (`src/keypoints_detector/metrics.py`)
- **Comparison and benchmark** of the approaches: accuracy on several photo sets (`evaluate_sets.py`, `compare_models.py`) and speed / memory on the GPU and the CPU (`benchmark.py`, `plot_tradeoff.py`)
- **Experiment tracking** with TensorBoard: losses, learning rate and val metrics of the YOLO, HRNet and DINOv2 runs
- **CPU inference with ONNX Runtime**: ONNX exports of all models; the top-down crops and heatmap decoding are reimplemented in NumPy, so the app runs HRNet and DINOv2 without MMPose
- **Datasets** published as GitHub releases: `dataset_270` under CC BY 4.0 (photos by Jakub Buda and Krzysztof Zawierucha, [v1.0.0](https://github.com/Mateusz-Grycmacher/TarMass/releases/tag/v1.0.0)) and the annotated internet photos, each photo with its author and licence (v1.1.0)
- **Releases** with semantic-release from Conventional Commits; the Windows installer is built and tested in GitHub Actions
- Exploratory data analysis notebook (`src/keypoints_detector/EDA.ipynb`)

## Model weights
The weights are not kept in the repository. `tarmass_weights.zip` in the [releases](https://github.com/Mateusz-Grycmacher/TarMass/releases) has all of them: unzip it in the repository root. The Windows installer already includes them. The models were trained on the train splits of `dataset_270` (190 photos; 48 for validation, 32 left out for the test; `src/keypoints_detector/splits`) and of the internet photos (`datasets/annotate_*/splits`), and on synthetic scenes, starting from the initial weights of the [README](../README.md#models); [docs/training.md](training.md) describes how to train them. The app looks for them at (`config.py`):

| model | weights | ONNX export (used without a GPU) |
|---|---|---|
| YOLO26m-pose (also the detector of YOLO26 + HRNet and YOLO26 + DINOv2) | `src/keypoints_detector/yolo/runs/pose/train/weights/best.pt` | `best.onnx` next to it |
| HRNet-W32 | `src/keypoints_detector/hrnet/checkpoints/hrnet_best.pth` with its config `hrnet_best.py` | `hrnet_best.onnx` next to it |
| DINOv2 ViT-S/14 | `src/keypoints_detector/dinov2/checkpoints/dinov2_best.pth` with its config `dinov2_best.py` | `dinov2_best.onnx` next to it |

## Tests
```bash
docker compose run --rm -w /tarmass cpu python -m pytest   # or python -m pytest in the Python environment
```
Pull requests into `main` run the tests on Linux and Windows.

## Compare the models
```bash
cd src/keypoints_detector
python compare_models.py --split test -o ../../results     # accuracy: one table per group of tardigrades
python benchmark.py --threads 4 -o ../../results           # time per photo and memory: GPU, CPU, ONNX
```

## Time per photo

The time of YOLO26-pose hardly depends on the number of tardigrades (one pass over the photo); the two top-down approaches run the keypoint model once per tardigrade, so their time grows with it:

**time per photo ≈ a + n × b**, with n the number of tardigrades in the photo; least-squares fit to the times of the 32 test photos (2 to 135 tardigrades found per photo):

| | a: per photo (GPU / CPU) | b: per tardigrade (GPU / CPU) |
|---|---|---|
| YOLO26-pose | 0.05 s / 1.1 s | – (the same pass) |
| YOLO26 + HRNet | 0.05 s / 1.1 s | 13 ms / 110 ms |
| YOLO26 + DINOv2 | 0.05 s / 1.0 s | 43 ms / 578 ms |

<p align="center"><img src="../images/time_vs_tardigrades.png" width="95%"></p>

## Build the Windows installer
The installed app is a ready product: the ONNX exports of the models run on the CPU, without the training code. It is built with PyInstaller (`packaging/tarmass.spec`) and [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`packaging/windows/tarmass.iss`, installs for the current user, without administrator rights). With [uv](https://docs.astral.sh/uv/) and Inno Setup installed and `tarmass_weights.zip` unzipped in the repository root, in PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Test   # dist\TarMass-Setup-<version>.exe
```
The script builds the user manual, downloads the OCR models of the scale reading, builds `dist\TarMass` and the installer, and with `-Test` installs it, runs `tarmass-cli selftest` (models, scale reading, window, report, manual) and uninstalls it. `tarmass-cli selftest` also checks an installed copy.

## Releases
Releases are made by GitHub Actions from the commit messages ([Conventional Commits](https://www.conventionalcommits.org/), [python-semantic-release](https://python-semantic-release.readthedocs.io/), `pyproject.toml`). Every merge into `main` with a `feat:` commit releases a new minor version, with `fix:` or `perf:` a patch version, and with `feat!:` (or `BREAKING CHANGE:`) a major one; `docs:`, `test:`, `refactor:`, `build:`, `ci:`, `chore:` and `style:` release nothing. The workflow sets the version in `src/version.py`, writes `docs/CHANGELOG.md`, tags `vX.Y.Z`, makes the GitHub Release and attaches the Windows installer (built and tested at that tag), the model weights and the annotated internet photos. A pull request into `main` shows the version its merge would release and builds the installer at it. The model weights come from the GitHub Release named in `packaging/models_release.txt`; new models are published there first.
