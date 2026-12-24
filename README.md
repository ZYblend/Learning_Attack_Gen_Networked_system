# Nominal pipeline and IEEE 14-bus models

This branch migrates the physical simulation, measurements, observers,
controllers, and noise-free closed-loop dynamics from the
[MATLAB archive](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/matlab-archive)
into a small PyTorch package. Calculations run on CPU in double precision.

Attack generation is not part of this migration. The archive still contains the
original generator, discriminator, attack-policy, and vulnerability-scoring
routines. Those routines were left unmigrated.

| Branch | Contents |
| --- | --- |
| `python-nominal` and this pull request | Python physical models and nominal closed loops |
| [matlab-archive](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/matlab-archive) | Original MATLAB and Simulink studies, cleaned of generated caches |
| [main](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/main) | A separate monitor package that does not reproduce this physical migration |

## Run the checks

Use Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python examples/pipeline.py
python examples/ieee14.py
python examples/closed_loop.py
python -m unittest discover -s tests -v
```

## What is migrated

- Gas-pipeline pressure dynamics for the four-node, linear, tree, and cyclic networks.
- Pipeline measurements, unscented Kalman filter settings, and the archived MPC command.
- IEEE 14-bus plant matrices, generator-frequency and net-power measurements, the PI reference tracker, and the Luenberger observer residual.
- Open-loop checks that hold the archived reference flows or the stored demand profile fixed.

The closed-loop examples turn measurement and process noise off so the runs stay deterministic. The archived Simulink models add band-limited noise.

## Gas pipeline

[Open-loop example](examples/pipeline.py) · [Closed-loop example](examples/closed_loop.py) · [Source](src/cps_baselines/gas.py)

```python
from cps_baselines import pipeline, pipeline_closed_loop

t, p = pipeline("linear", steps=100)
closed = pipeline_closed_loop("four_node", steps=40, observer_bias=False)
```

The open-loop calculation uses the pressure update in the four `myStateTransitionFcn*.m` files and holds the reference flows constant.

| Case | Nodes | Step | Initial reference | Final outlet after 100 steps |
| --- | ---: | ---: | --- | ---: |
| `four_node` | 4 | 0.05 s | Calculated equilibrium | 50.000000 |
| `linear` | 9 | 0.001 s | P_eq_linear.mat | −0.900490 |
| `tree` | 11 | 0.001 s | P_eq_tree.mat | −1.452664 |
| `cyclic` | 13 | 0.001 s | P_eq_cyclic.mat | −1.402456 |

The four-node check starts at the equilibrium calculated in `run_pipeline_system.m`. The other three cases use the archived `P_eq` arrays. Their outlet entries start at zero and become negative under the fixed-flow calculation. Those values are raw numerical outputs. They are not a closed-loop operating point.

The linear case specifies two diameters. `source="setup"` follows `run_pipeline_system_linear.m` (1.5). `source="transition"` follows `myStateTransitionFcnLinear.m` (0.8). The archive does not say whether the difference was deliberate. The closed-loop plant uses the setup diameter, and the linear UKF transition uses 0.8, matching the Simulink wiring.

The closed-loop plant applies the Simulink saturation that clips pressure at zero. The open-loop check does not apply that clip, so the negative outlet values remain visible.

The four-node Simulink model adds 0.1 to the observer pressure estimate from 100 s to 120 s. Pass `observer_bias=False` to omit that window. The larger networks store a zero bias.

## IEEE 14-bus system

[Open-loop example](examples/ieee14.py) · [Source](src/cps_baselines/grid.py)

```python
from cps_baselines import ieee14, ieee14_closed_loop

t, x = ieee14()
closed = ieee14_closed_loop()
```

`ieee14()` holds generator-input deviations at zero and applies the deterministic demand profile from `bus_system.slx`.

`ieee14_closed_loop()` adds the archived PI tracker (`Kp = 2`, `Ki = 0.3`) and the observer residual. The Simulink plant advances from the observer state. MATLAB computed the observer gain with `place`. This package places the same discrete poles on nine independent measurement rows, because `C_obsv` has rank 9.

The archived `nominal_index.mat` stores a historical closed-loop log from 8 March 2023. The reconstructed generator angles follow that file in shape, but the amplitudes differ. The maximum absolute difference is about 0.034. The saved peak is about 0.037, and the reconstructed peak is about 0.071.

That file is not the only archived closed-loop record. Later Simulink logs from 15 March 2023, stored with the IEEE result files, match the Python closed loop through 1 s. The maximum absolute difference on that interval is about 8.2e-5, and each channel is within 0.1 percent of the logged angle at 1 s. `nominal_index.mat` equals those later logs at 0 s and 0.01 s, then diverges. At 1 s its five channels are about 0.47, 0.68, 0.73, 0.52, and 0.63 of the later logged angles, so the gap is not a single scale factor.

The committed demand block, signal profile, PI tracker, and plant equations are the same in the 8 March model and the current archive. Direct Simulink replay was not available, so the reason `nominal_index.mat` left the later logs is still unknown. The Python trajectory was not rescaled to force a match. The noise-free loop also starts at zero, while both saved logs are nonzero at 0.01 s. That first-sample offset is separate from the later amplitude gap.

## Numerical verification

The [independent comparison](tests/validate_archive.py) recomputes the open-loop equations from the archived MATLAB tables. It fails above 1e-11. The [unit tests](tests/test_baselines.py) also check the four-node closed loop, finite saturated pipeline closed loops, and the IEEE closed-loop residual.

```bash
git worktree add --detach ../matlab-reference 6702e51c67ca2f5da9844d699265e87ea4baedff
python -m pip install scipy
python tests/validate_archive.py ../matlab-reference
python -m pip install h5py
python tests/compare_nominal.py ../matlab-reference
```

## Publications and patent application

[Download BibTeX for all three references](references.bib)

- Zheng, Yu, et al. "Generative Vulnerability Assessment for Cyber-Physical Systems." *ACM Transactions on Cyber-Physical Systems* 10.1 (2026): 1-27. [doi:10.1145/3776543](https://doi.org/10.1145/3776543)
- Anubi, Olugbenga Moses, and Yu Zheng. "Systems and methods for assessing the vulnerability of cyber-physical systems." U.S. Patent Application No. 18/916,202.
- Zheng, Yu, and Olugbenga Moses Anubi. "Data-driven vulnerability analysis of networked pipeline system." 2023 IEEE Conference on Control Technology and Applications (CCTA). IEEE, 2023. [doi:10.1109/CCTA54093.2023.10252914](https://doi.org/10.1109/CCTA54093.2023.10252914)
