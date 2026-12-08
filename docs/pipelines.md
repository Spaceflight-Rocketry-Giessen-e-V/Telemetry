# Updating Pipelines Guide

This document provides an overview of the automated GitHub Actions workflows and the manual processing pipelines used when updated parts of this project. It is meant as an internal guide but can also provide support when contributing to or working on the project.

- [Manual Pipelines](#manual-pipelines)
   - [PCBs](#pcbs)
   - [CAD Models](#cad-models)
   - [Firmware Libraries](#firmware-libraries)
   - [Images](#images)
   - [pipelines.md](#pipelinesmd)
   - [Changelog & Releases](#changelog--releases)
- [Automatic Pipelines](#automatic-pipelines)
   - [Firmware Documentation](#firmware-documentation)
   - [KiCad Export](#kicad-export)

# Manual Pipelines

## PCBs

When updated schematic or PCB files are pushed, additional files such as gerber files, a pdf schematic, a 3d model, a bom, a rendering, and an interactive bom are created [automatically](#kicad-export) and must not be created manually.

Please always check that no custom third party symbols, footprints or 3D models are included in the custom libraries. Instead, substitutions should be handcrafted (KiCad objects can be used as a starting point as stated [here](https://www.kicad.org/libraries/license/)). Please also remove unused symbols, footprints and 3D models. 

> A more detailed explanation to component substitutions will be added in [#97](/../../issues/97).

## CAD Models

When updating a CAD model in Autodesk Fusion, the `.f3d`/`.f3z` file should be used as the starting point. 

After the changes, the `.f3d`/`.f3z` file should be exported and placed in the `Original Design Files` folder. Also, every component should be exported separately as both `.stl` and `.step` files and both should be placed in the `Auxiliary Design Files` folder.

It should always be checked, if all renderings are still right even after the changes.

## Firmware Libraries

Updated libraries have to be manually published to the [PlatformIO Library Registry](https://registry.platformio.org/). In general, the libraries of this project adhere to Semantic Versioning with MAJOR.MINOR.PATCH as the version number. Please see the [Semantic Versioning v2.0.0 Specification](https://semver.org/spec/v2.0.0.html) for details. 

There are two possible publishing workflows:

### 1) GitHub Action (Recommended)

To publish an updated library, use the [Publish PlatformIO Libraries Action](https://github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry/actions/workflows/pio_publish.yml) and press the `Run Workflow` button. Change the version number of the updated library/libraries and press the `Run Workflow` button.

<p align="center"><img width = "250", src="./images/pipelines/pio_publish_workflow.webp" /></p>

### 2) PlatformIO CLI (Not Recommended)

When one of the libraries is updated, the version number in the `library.json` file has to be incremented manually. To publish the library to the PlatformIO Library Registry, the PlatformIO Core CLI tool has to be used. First, open only the library folder in VS Code. Then, click the PlatformIO Icon in the side bar and go to `Miscellaneous` &rarr; `PlatformIO Core CLI`. Use `pio account login` to log in to the SPROG e.V. PlatformIO account and then use `pio pkg publish` to publish the new library version.

## Images

To reduce the overall size of the repository, images should be preprocessed properly:
1) The image should be cropped appropriately with any image processing software to only include the necessary content.
2) The `.png` or `.jpg` image should be converted to the `.webp` format with [this converter](https://cloudconvert.com/png-to-webp) to reduce the file size.
3) In the converter, the resolution should be adjusted:
   - For high-quality images in the main readme or for images to be used outside the repository, the larger side of the image should be set up to 2500 px.
   - For general images in the documentation or in manuals, the larger side of the image should be set to 1000 px. Example for an image with W2000xH1500:
   <p align="center"><img width = "600", src="./images/pipelines/webp_converter_1.webp" /></p>
   <p align="center"><img width = "600", src="./images/pipelines/webp_converter_2.webp" /></p>


## pipelines\.md

This document should be updated whenever changes to the internal workflow occur or missing parts are found.

## Changelog & Releases

Important additions, changes, removals, and fixes should be added to the [changelog](./../CHANGELOG.md) in the [UNRELEASED] section.

When enough changes occured since the last release and the repository produces a working product overall, the current state can be published as a release. The release tag and title should be of the format vYYYY-MM-DD. The release should include the changes of the [UNRELEASED] section of the changelog. The [UNRELEASED] section should then be renamed to YYYY-MM-DD with a link to the actual relase.

# Automatic Pipelines

## Firmware Documentation

The firmware documentation workflow automatically builds and publishes the API documentation for the onboard firmware, ground-station firmware, and libraries. The documentation is generated from comments and declarations in the C/C++ source files.

The source code uses Doxygen comment syntax to provide structured information about functions, classes, and data structures. A documentation block starts with `/**` and is placed directly before the declaration it describes. Doxygen commands beginning with `@` identify the purpose and individual parts of the API:

- `@brief` provides a short summary.
- `@param` describes a function parameter.
- `@return` describes the return value.
- `@defgroup` creates a documentation group.
- `@ingroup` assigns a declaration to a group, such as `onboard` or
  `groundstation`.

For example:

```cpp
/**
 * @brief Reads the latest command from the USB serial interface.
 *
 * @param serialUSB Serial interface used to receive the command.
 * @return The received command value.
 * @ingroup groundstation
 */
uint8_t commandReceive(HardwareSerial *serialUSB);
```

During the workflow, Doxygen converts these comments and the associated C/C++ declarations into Markdown/HTML files. 
<p align="center"><img src="images/pipelines/githubaction_workflow.svg" /></p>
Flowchart for the workflow

The workflow runs after a push to the `main` branch when files in one of the following locations change:

- [`onboard/firmware/`](/onboard/firmware/)
- [`groundstation/firmware/`](/groundstation/firmware/)
- [`libraries/`](/libraries/)
- [`.github/mkdocs/`](/.github/mkdocs/)
- [`.github/workflows/mkdocs_workflow.yml`](/.github/workflows/mkdocs_workflow.yml)

The GitHub Actions job performs these steps:

1. Checks out the repository and configures the GitHub Actions bot as the Git user.
2. Installs Python 3.12, Doxygen, MkDocs, Material for MkDocs, and MkDoxy.
3. Builds the complete documentation using the configuration in    [`.github/mkdocs/mkdocs.yml`](/.github/mkdocs/mkdocs.yml).
4. Runs the build in strict mode so that documentation warnings cause the job to fail instead of deploying an incomplete site.
5. Publishes the generated website to the [`gh-pages` branch](https://spaceflight-rocketry-giessen-e-v.github.io/Telemetry/).

The published firmware documentation is available at [spaceflight-rocketry-giessen-e-v.github.io/Telemetry](https://spaceflight-rocketry-giessen-e-v.github.io/Telemetry/). If another documentation workflow starts while one is already running, the older run is cancelled so that only the newest version is deployed.

## KiCad Export

The KiCad export workflow automatically generates production files, schematic PDFs, and bills of materials for the onboard PCB, ground-station motherboard, and ground-station daughterboard. The exports are saved alongside each KiCad project.

<p align="center"><img src="images/pipelines/kicad_workflow.svg" /></p>
Flowchart for the workflow

The workflow runs after a push to the `main` branch when KiCad files change in one of the following project folders, or when the jobset or workflow file changes:

- [`onboard/pcb/`](/onboard/pcb/)
- [`groundstation/pcb/Motherboard/`](/groundstation/pcb/Motherboard/)
- [`groundstation/pcb/Daughterboard/`](/groundstation/pcb/Daughterboard/)
- [`.github/kicad-workflow/export.kicad_jobset`](/.github/kicad-workflow/export.kicad_jobset)
- [`.github/workflows/kicad_export.yml`](/.github/workflows/kicad_export.yml)

The workflow can also be run manually from the GitHub Actions tab.

The GitHub Actions job performs these steps:

1. Checks out the repository in a KiCad 10.0.7 container.
2. Runs the shared jobset for each KiCad project and stops if an export fails.
3. Stages the Gerber and drill file archive (`<project>_gerbers.zip`), schematic PDF (`<project>_schematic.pdf`), BOM CSV (`<project>_bom.csv`), STEP model (`<project>.step`), angled PNG render (`images/<project>_render_kicad.png`), and interactive HTML BOM (`<project>_ibom.html`) for each project.
4. Commits and pushes the generated files as the GitHub Actions bot only if at least one export changed.