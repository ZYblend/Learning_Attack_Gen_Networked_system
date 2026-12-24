# Nominal simulations for the networked pipeline and IEEE 14-bus studies

This branch translates the physical plant equations from the [MATLAB archive](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/6702e51c67ca2f5da9844d699265e87ea4baedff)
into a small PyTorch package. It isolates two numerical checks for comparing
MATLAB and Python implementations. Both run on CPU in double precision.

The scope is limited to deterministic plant dynamics. The closed-loop Simulink
experiments, observers, generative training, and published performance results
are outside this port.

## Run both examples

From a checkout of `python-nominal`, use Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python examples/pipeline.py
python examples/ieee14.py
python -m unittest discover -s tests -v
```

## Gas pipeline

[Pipeline example](examples/pipeline.py) · [PyTorch source](src/cps_baselines/gas.py)

```python
from cps_baselines import pipeline

t, p = pipeline("linear", steps=100)  # 101 time points, 9 columns in node order
```

The calculation uses the pressure update in the four `myStateTransitionFcn*.m`
files. It evaluates each pipe once per step and accumulates opposing endpoint
flows. This replaces the dense node-pair calculation and avoids undefined
products for absent pipes. Edge geometry stays fixed across steps.

| Case | Nodes | Step | Initial reference | Final outlet after 100 steps |
| --- | ---: | ---: | --- | ---: |
| `four_node` | 4 | 0.05 s | Calculated equilibrium | 50.000000 |
| `linear` | 9 | 0.001 s | P_eq_linear.mat | −0.900490 |
| `tree` | 11 | 0.001 s | P_eq_tree.mat | −1.452664 |
| `cyclic` | 13 | 0.001 s | P_eq_cyclic.mat | −1.402456 |

The four-node check starts at the equilibrium calculated in
`run_pipeline_system.m` instead of the startup vector of zeros. The other
three cases use the archived `P_eq` arrays and hold `w_eq` constant. Their
outlet entries start at zero and become negative. These are raw numerical
outputs of a fixed-flow check. They do not establish physical operating
pressures or a steady state for the full closed-loop model.

The linear case specifies two different diameters. The default
`source="setup"` follows `run_pipeline_system_linear.m` (1.5).
Use `pipeline("linear", source="transition")` to check
`myStateTransitionFcnLinear.m` (0.8). The latter gives −1.197308 at 0.1 s.
The archive does not identify whether the difference was deliberate.

## IEEE 14-bus system

[Grid example](examples/ieee14.py) · [PyTorch source](src/cps_baselines/grid.py)

```python
from cps_baselines import ieee14

t, x = ieee14()                 # 801 samples from 0 to 8 seconds
delta, omega = x.split(5, dim=1)  # generator bus order 1, 2, 3, 6, 8
```

The example starts from zero generator state and holds generator input
deviations at zero. It uses the deterministic demand profile stored in the
Signal Builder block of `bus_system.slx`, without noise or controller feedback.

- `bus14_PSCAD.m` supplies the branch reactances and generator parameters.
- `run_bus_system.m` defines the generator-first bus ordering and state
  matrices. The network Laplacian retains the script's reactance weights.
  One linear solve supplies both coupling terms by symmetry.
- `discretize_linear_model.m` uses a matrix exponential for the state
  transition and trapezoidal integration for the input term at 0.01 s.

## Numerical verification

The [independent comparison](tests/validate_archive.py) reads the MATLAB
tables, MAT files and archived Signal Builder breakpoints directly. It uses
dense NumPy operations and SciPy's matrix exponential to compare every time
step for the three larger pipeline cases and the IEEE 14-bus response.
The [unit tests](tests/test_baselines.py) also check the four-node equilibrium,
diameter variants, discretizer, load breakpoints and selected trajectory values.

To repeat the independent check from this repository, use the exact archive
revision because the Signal Builder record layout is specific to that file.

```bash
git worktree add --detach ../matlab-reference 6702e51c67ca2f5da9844d699265e87ea4baedff
python -m pip install scipy
python tests/validate_archive.py ../matlab-reference
```

The comparison reports the maximum absolute difference for each run and
fails above 1e-11. This checks two implementations of the same equations.
Direct comparison with MATLAB and Simulink trajectories remains unverified.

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
