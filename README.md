# Generative Vulnerability Assessment for Cyber-Physical Systems

**CPS Monitor** learns what normal sensor readings look like and flags unusual
windows. It includes a PyTorch variational autoencoder (VAE), a training loop,
and two small experiments you can run on a CPU.

| Branch | Contents |
| --- | --- |
| [main](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/main) | Python package for nominal signal generation and anomaly detection |
| [matlab-archive](https://github.com/ZYblend/Learning_Attack_Gen_Networked_system/tree/matlab-archive) | Original MATLAB and Simulink studies, input data, and saved results |

The Python package is a new defensive application of generative modeling.
Its objective and synthetic examples differ from the research experiments in
the [publications](#publications-and-patent-application). Use the MATLAB archive
for the historical research files.

## Quick start

Use Python 3.10 or newer with PyTorch 2.2 or newer. The examples generate all
their data locally. They require no MATLAB installation, data downloads, or GPU.

```bash
git clone https://github.com/ZYblend/Learning_Attack_Gen_Networked_system.git
cd Learning_Attack_Gen_Networked_system
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python examples/pressure.py
python examples/voltage.py
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`.
For a regular package installation from the checkout, use `python -m pip install .`.

## What the examples measure

Each script generates 1,024 healthy training windows, 512 independent healthy
calibration windows, and two held-out sets of 256 windows each. A window raises
an alarm when its score exceeds the 99th percentile of calibration scores.

| Example | Synthetic event | Healthy windows flagged | Fault windows flagged |
| --- | --- | ---: | ---: |
| [Pressure](examples/pressure.py) | One of two gauges drifts by 8 kPa over 32 samples | 2 / 256 | 256 / 256 |
| [Voltage](examples/voltage.py) | One phase drops 30% for half a cycle of 48 samples | 1 / 256 | 256 / 256 |

These are single seeded CPU runs using Python 3.12 and PyTorch 2.10.0. The
events are deliberately simple. Results may vary with the runtime and do not
estimate performance on real equipment. The pressure example also samples
nominal windows and compares the average pressure drop with the simulated 12 kPa.

## Use the package

Prepare tensors of shape `(windows, time steps, channels)`. Use a fixed sampling
interval and the same channel order for every split. Split by time or acquisition
run **before** creating overlapping windows to keep observations from crossing
between training, calibration, and testing.

```python
import torch
from cps_monitor import WindowVAE, fit

# train, calibration, and test are float32 tensors with shape (N, 32, 2).
torch.manual_seed(7)
model = WindowVAE(steps=32, channels=2, hidden=64, latent=4)
losses = fit(model, train, epochs=30, batch_size=64, lr=0.003)
threshold = model.calibrate(calibration, quantile=0.99)
scores = model.score(test)       # one continuous score per window
alarms = model.predict(test)     # one Boolean per window
generated = model.sample(16)    # (16, 32, 2), in original units
```

Use only healthy windows for training and calibration. Inputs must be finite
and match the model's device and dtype. Handle missing readings upstream.
Training updates the supplied model in place. Each call to `fit` recomputes
normalization statistics, starts a new optimizer, and clears the old threshold.
Create a new model for an independent run.

### Model and loss

[WindowVAE](src/cps_monitor/model.py) standardizes each channel using the
training mean and population standard deviation. A constant channel uses unit
scale. The encoder flattens a window and predicts a diagonal Gaussian posterior.
During training the decoder reconstructs the window from a sampled latent vector.
For scoring it uses the posterior mean, so repeated scores are deterministic.

The [training objective](src/cps_monitor/training.py) combines three terms.
For standardized inputs $x$ and reconstructions $\hat{x}$, let $e=\hat{x}-x$.

$$
\mathcal{L} = \operatorname{mean}(e^2)
+ \lambda\operatorname{mean}((e_{t+1}-e_t)^2)
+ \frac{\beta}{2}\operatorname{mean}(\mu^2+\exp(v)-1-v)
$$

- The first term measures reconstruction error across all samples and channels.
- The second penalizes errors in the change between consecutive readings.
  Set its weight with `slope_weight` (default 0.25).
- The third regularizes the latent posterior toward a standard normal prior.
  Here $\mu$ is the latent mean, $v$ is the log variance, and `beta` defaults to 0.01.

The alarm score uses **only** the first term, averaged within each window.
A high score indicates a poor fit to the training distribution. It does not
identify a cause. Monitor false alarms on independent healthy data whenever
operating conditions change.

### Save and reload

The state dictionary includes learned weights, channel statistics, and the
calibrated threshold. Construct the same architecture before loading.

```python
torch.save(model.state_dict(), "monitor.pt")
restored = WindowVAE(steps=32, channels=2, hidden=64, latent=4)
restored.load_state_dict(torch.load("monitor.pt", map_location="cpu", weights_only=True))
restored.eval()
alarms = restored.predict(test)
```

## Development

Run the [tests](tests/test_monitor.py) from the checkout after installation.

```bash
python -m unittest discover -s tests -v
python -m pip wheel --no-deps . -w dist
```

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
