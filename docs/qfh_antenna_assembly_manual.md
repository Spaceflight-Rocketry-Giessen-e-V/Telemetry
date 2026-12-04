# QFH Antenna Assembly Manual

This document describes how to built our onboard qfh antenna. Common abbreviations are LL for Large Loop and SL for Small Loop.

---

- [Overview](#overview)
- [Bill of Materials](#bill-of-materials)
- [Build Process](#build-process)
    - [Step 1: Large loop winding](#step-1-large-loop-winding)
    - [Step 2: Small loop winding](#step-2-small-loop-winding)
    - [Step 3: Antenna assembly](#step-3-assembly-of-the-antenna)
- [Build Checklist](#build-checklist)

---

## Overview

The geometric and mechanical design of the qfh antenna is explained in the [design overview](design_overview.md#onboard-869-mhz-qfh-antenna).

All CAD models are available in the [`onboard/antenna/`](../groundstation/antenna/helical/) subfolder and include native `.f3z` / `.f3d` Autodesk Fusion files as well as `.step` files of each component.

> Rendering should be included
<p align="center"><img src="" /></p>

---

## Bill of Materials

| Item | Specification | Est. Cost (€) |
|---|---|:---:|
| Copper Pipe | 3 mm x 1 m, hollow | 10 |
| Coax Cable | 0.5 m with male SMA plug at one end | 5 |
| Epoxy Resin + Hardener | including equipment (syringes, PPE etc.) | 10 |
| [Winding Help LL Part 1](./../onboard/antenna/Auxiliary%20Design%20Files/WindingHelp_LargeLoop_Part1.step) | 1x (3D printed) | - |
| [Winding Help LL Part 2](./../onboard/antenna/Auxiliary%20Design%20Files/WindingHelp_LargeLoop_Part2.step) | 1x (3D printed) | - |
| [Winding Help SL Part 1](./../onboard/antenna/Auxiliary%20Design%20Files/WindingHelp_SmallLoop_Part1.step) | 1x (3D printed) | - |
| [Winding Help SL Part 2](./../onboard/antenna/Auxiliary%20Design%20Files/WindingHelp_SmallLoop_Part2.step) | 1x (3D printed) | - |
| [Structure Main Cylinder](./../onboard/antenna/Auxiliary%20Design%20Files/Connecting%20cylinder.step) | 1x (3D printed) | - |
| [Structure Small Cylinder 1](./../onboard/antenna/Auxiliary%20Design%20Files/Slice%201.step) | 1x (3D printed) | - |
| [Structure Small Cylinder 2](./../onboard/antenna/Auxiliary%20Design%20Files/Slice%202.step) | 1x (3D printed) | - |
| [Structure Small Cylinder 3](./../onboard/antenna/Auxiliary%20Design%20Files/Slice%203.step) | 1x (3D printed) | - |
| **Total (excl. 3D printing)** | - | **25** |

## Build Process

### Step 1: Large loop winding

**1) Cut the copper pipe to 0.5 m**

<p align="center"><img width = "600", src="./images/qfh_antenna_assembly_manual/step1_1_1.webp" /></p>

**2)  Attach the winding help**

The copper pipe should be inserted in the smaller part of the winding help. Then, the larger part of the winding help is attached and the assembly is secured by a clamp.

|![Winding Help](./images/qfh_antenna_assembly_manual/step1_2_1.webp) | ![Insert Pipe](./images/qfh_antenna_assembly_manual/step1_2_2.webp)|
|---|---|
|![Attach Upper Part](./images/qfh_antenna_assembly_manual/step1_2_3.webp) | ![Secure With Clamp](./images/qfh_antenna_assembly_manual/step1_2_4.webp)|

**3) Bend the copper pipe**

Both ends of the copper pipes have to be bend along the respective groove.

|![Bend First End](./images/qfh_antenna_assembly_manual/step1_3_1.webp) | ![Bend Second End](./images/qfh_antenna_assembly_manual/step1_3_2.webp)|
|---|---|

**4) Cut excess material**

|![Cut The Ends](./images/qfh_antenna_assembly_manual/step1_4_1.webp) | ![End Cut Result](./images/qfh_antenna_assembly_manual/step1_4_2.webp)|
|---|---|

**5) Finish the bending**

Bend the upper ends of the pipe towards the middle along the dedicated groove.

**6) Remove the pipe**

The rounded corners of the winding help allow to remove the pipe by twisting it. Some deformation might occur to the pipe but can be reversed by hand.

<p align="center"><img width = "600", src="./images/qfh_antenna_assembly_manual/step1_6_1.webp" /></p>

### Step 2: Small loop winding

Repeat the instructions of [step 1](#step-1-large-loop-winding) for the small loop with the respective winding help.

### Step 3: Antenna assembly

> Should be filled as soon as completed
1) 