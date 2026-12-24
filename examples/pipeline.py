"""Check the archived pressure references under fixed flows."""

from cps_baselines import pipeline


def main():
    print(
        "case        diameter source    time (s)   outlet start   outlet end   max |change|"
    )
    for case in ("four_node", "linear", "tree", "cyclic"):
        sources = ("setup", "transition") if case == "linear" else ("setup",)
        for source in sources:
            time, pressure = pipeline(case, source=source)
            change = (pressure - pressure[0]).abs().max()
            print(
                f"{case:12}{source:18}{time[-1]:9.3f}{pressure[0, -1]:15.6f}"
                f"{pressure[-1, -1]:13.6f}{change:15.6f}"
            )
    print(
        "Negative outlet values indicate drift from the stored reference under fixed flows."
    )


if __name__ == "__main__":
    main()
