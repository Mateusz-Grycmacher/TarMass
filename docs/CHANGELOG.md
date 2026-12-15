# Changelog

Written by python-semantic-release from the commit messages (`pyproject.toml`); versions before 1.1.0 are described in
their [GitHub releases](https://github.com/Mateusz-Grycmacher/TarMass/releases).

<!-- version list -->

## v1.3.0 (2026-12-15)

### Bug Fixes

- Corrections survive a new detection, photo paths and orientation are the same everywhere
  ([`4da6379`](https://github.com/Mateusz-Grycmacher/TarMass/commit/4da6379843baa5dbe681ad33ad0b98de82f87828))

- **gui**: Identification tab fits 1280 px also with the fonts of windows
  ([`e6cc783`](https://github.com/Mateusz-Grycmacher/TarMass/commit/e6cc7833ce228d1efd333ce070123a34e4a1bbf0))

- **gui**: Keep the score, suspect and inference fields when saving corrections
  ([`43ecdb8`](https://github.com/Mateusz-Grycmacher/TarMass/commit/43ecdb8d1b47e7f15928a71bc976c5201a6ef9cd))

- **gui**: Narrower photo of the identification tab for the fonts of windows
  ([`a269361`](https://github.com/Mateusz-Grycmacher/TarMass/commit/a26936190f6c2aab9979f151fccccd2870347455))

### Features

- Change an earlier answer of an identification
  ([`90fc4c0`](https://github.com/Mateusz-Grycmacher/TarMass/commit/90fc4c02a88bebc62d1f74b92e7eae11a38f1957))

- Identification tab for an animal made from several photos
  ([`95c9fc5`](https://github.com/Mateusz-Grycmacher/TarMass/commit/95c9fc57dd46f188d230546619c44e5e274aa0c5))

- Identify from several photos of one animal, with trait explanations
  ([`02f0a50`](https://github.com/Mateusz-Grycmacher/TarMass/commit/02f0a50ff85a1e1d8c7fbd4bfaa7d3f399454471))

- One list of traits with answers, mark identification as experimental
  ([`ed32809`](https://github.com/Mateusz-Grycmacher/TarMass/commit/ed3280942ba6e2b8b90bd7f661cb463fafaa1745))

- **gui**: Identify a tardigrade with the key to the genera from the correction tool
  ([`52d40f0`](https://github.com/Mateusz-Grycmacher/TarMass/commit/52d40f0498403c9e2d03201231e586b0ab3425bb))

- **report**: Identified taxa in results.csv, on the photos and in the pdf report
  ([`b7cd749`](https://github.com/Mateusz-Grycmacher/TarMass/commit/b7cd749fdb1550d862e0a16880d9bf6ac80b1bd8))

- **report**: Mark identified taxa as experimental in the tables and the report
  ([`bb7794a`](https://github.com/Mateusz-Grycmacher/TarMass/commit/bb7794aa8da8247a3fe75e7f299b2789653c8a19))

- **species-key**: Extend the key to 101 genera, common genera first
  ([`b2a48dd`](https://github.com/Mateusz-Grycmacher/TarMass/commit/b2a48dd07a8e049ca96a828b00cb337775b94e21))

- **species-key**: Fill gaps from open sources, fairer weight of unknown traits
  ([`858c6aa`](https://github.com/Mateusz-Grycmacher/TarMass/commit/858c6aa7b202643a7fa735a34ae481b943257e54))

- **species-key**: Multi-access key to tardigrade genera with a deterministic engine
  ([`521255f`](https://github.com/Mateusz-Grycmacher/TarMass/commit/521255f568ec87de88de938803aca98472426cc7))


## v1.2.0 (2026-12-11)

### Features

- **report**: Totals per group and per photo, warnings, numbered tardigrades and the method in the
  report
  ([`cc3755e`](https://github.com/Mateusz-Grycmacher/TarMass/commit/cc3755ef08326eb934dabf002be0239db2a7c35a))


## v1.1.0 (2026-12-10)

### Bug Fixes

- **app**: Splash screen at the start and folder dialogs that open in the user's folder
  ([`350d02a`](https://github.com/Mateusz-Grycmacher/TarMass/commit/350d02a7f1fab9b7cd3bf653cf1d1eabbcbd2c1b))

- **training**: Early stopping only after the last step of the learning rate
  ([`bc111a6`](https://github.com/Mateusz-Grycmacher/TarMass/commit/bc111a64f9104060f164587c58818f9817dc4ba9))

- **training**: Resume from the run, not from the pretrained weights of the config
  ([`5402832`](https://github.com/Mateusz-Grycmacher/TarMass/commit/5402832c46c9f602c1e8e1f4c00e0f95b80f9317))

### Features

- **app**: Self-test of a build and onnx models only in the installed app
  ([`2c1e7dc`](https://github.com/Mateusz-Grycmacher/TarMass/commit/2c1e7dc255548d7beb25acc224b0f014a91e3ef2))

- **app**: Yolo26 + dinov2 in the app, keypoint r-cnn removed from it
  ([`0bf46a2`](https://github.com/Mateusz-Grycmacher/TarMass/commit/0bf46a2a73b4e1a8cff0a8f1addd422cf7e6f192))

- **benchmark**: Per-photo times and charts of biomass error and speed
  ([`e82e29a`](https://github.com/Mateusz-Grycmacher/TarMass/commit/e82e29ac341583d972142a8c6465f5145a7130b1))

- **dataset**: Release zip of the internet photos with per-photo licences
  ([`6e02314`](https://github.com/Mateusz-Grycmacher/TarMass/commit/6e02314f8a6c7ce0d32df4b76c51529c07a3d875))

- **dinov2**: Dinov2 vit-s/14 backbone with a heatmap head for keypoints
  ([`fa0e667`](https://github.com/Mateusz-Grycmacher/TarMass/commit/fa0e667b6c2201946173b0792ce05dece2f30c84))

- **dinov2**: Dpt neck with registers, heterotardigrada oversampling and nan loss guard
  ([`ee62bd4`](https://github.com/Mateusz-Grycmacher/TarMass/commit/ee62bd48d96fad2eee51a360434f1164af8041b4))

- **training**: Cosine schedule of 100 epochs for hrnet, 25 for dinov2 stage b2
  ([`22b3a9a`](https://github.com/Mateusz-Grycmacher/TarMass/commit/22b3a9a7f01b18bdc0938d0a3837567c8097c750))

- **training**: Early stopping of mmpose runs with --patience
  ([`597259a`](https://github.com/Mateusz-Grycmacher/TarMass/commit/597259a849a0c634bba83a88c7d434da9278d2ac))

- **training**: Internet photos in all splits, evaluation on the sets of issue 25
  ([`172fc95`](https://github.com/Mateusz-Grycmacher/TarMass/commit/172fc95ea6e0900f11e54e54a88d6e3de8afab15))

- **training**: Stop and resume mmpose runs, scale the lr schedule with -e
  ([`ff54f46`](https://github.com/Mateusz-Grycmacher/TarMass/commit/ff54f46f4009742b6f86917377b15e10ed175cb8))
