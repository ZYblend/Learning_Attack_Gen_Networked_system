# Generative Vulnerability Assessment for Cyber-Physical Systems

This branch preserves the MATLAB and Simulink research files for two case studies.
The 2023 conference paper studies a networked gas pipeline. The 2026 journal article
extends the study to multiple pipeline topologies and the IEEE 14-bus power system.

## MATLAB archive

The archive retains the original file paths, including the spelling of
`Gas_pipline_system`. All 60 MATLAB source files, five Simulink models, data files,
and saved figures match the [original snapshot](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/6fe5b31ea80d005b6aea284f8b2e30124e2cf462).
The archive replaces placeholder READMEs with empty files to preserve the directory
structure. Git ignores new local outputs.

| Case study | Model files | Saved results |
| --- | --- | --- |
| [Gas pipeline](Gas_pipline_system/) | [Four-node, linear, tree, and cyclic models](Gas_pipline_system/pipeline_system/) | [Figures](Gas_pipline_system/results/) |
| [IEEE 14-bus](IEEE_bus_system/) | [Power system model](IEEE_bus_system/bus_system/) | [Figures and data](IEEE_bus_system/results/) |

The five Simulink files identify R2022b as the release in which they were saved.
This records their provenance. Compatibility with other releases has not been tested.
The saved results are historical outputs and may cover only a subset of the published experiments.

## Publications and patent application

[Download BibTeX for all three references](references.bib)

- **Journal article** · Yu Zheng, Satish Vedula, Ayobami Olajube, and Olugbenga Anubi.
  [Generative Vulnerability Assessment for Cyber-Physical Systems](https://doi.org/10.1145/3776543).
  *ACM Transactions on Cyber-Physical Systems*, 10(1), Article 5, pp. 1–27, 2026.
- **U.S. patent application** · Olugbenga Moses Anubi and Yu Zheng.
  [Systems and Methods for Assessing the Vulnerability of Cyber-Physical Systems](https://patents.google.com/patent/US20250200192A1/en).
  Application No. 18/916,202, filed October 15, 2024. Published June 19, 2025 as US 2025/0200192 A1.
- **Conference paper** · Yu Zheng and Olugbenga Moses Anubi.
  [Data-driven Vulnerability Analysis of Networked Pipeline System](https://doi.org/10.1109/CCTA54093.2023.10252914).
  *2023 IEEE Conference on Control Technology and Applications (CCTA)*, pp. 1022–1027, 2023.
