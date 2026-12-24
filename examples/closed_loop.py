"""Run short noise-free closed-loop checks for the pipeline and IEEE models."""

from cps_baselines import ieee14_closed_loop, pipeline_closed_loop
from cps_baselines.gas import reference_flows


def main():
    print("case        steps   max |p-p_eq|   outlet end   residual max")
    for case, steps in (("four_node", 40), ("linear", 40), ("tree", 40), ("cyclic", 40)):
        result = pipeline_closed_loop(case, steps=steps, observer_bias=False)
        pressure_eq, _ = reference_flows(case)
        drift = (result["pressure"] - pressure_eq).abs().max()
        print(
            f"{case:12}{steps:6d}{drift:15.6e}{result['pressure'][-1, -1]:13.6f}"
            f"{result['residual'].max():15.6e}"
        )
    grid = ieee14_closed_loop()
    print(
        "ieee14 closed-loop peak |delta| "
        f"{grid['estimate'][:, :5].abs().max():.6f}, "
        f"residual max {grid['residual'].max():.3e}"
    )


if __name__ == "__main__":
    main()
