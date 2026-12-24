"""Summarize the deterministic open-loop response of the five generators."""

from cps_baselines import ieee14


def main():
    time, state = ieee14()
    peaks, indices = state[:, 5:].abs().max(dim=0)
    print("bus   peak |omega|   time (s)   final delta")
    for k, bus in enumerate((1, 2, 3, 6, 8)):
        print(f"{bus:3d}{peaks[k]:15.7f}{time[indices[k]]:11.2f}{state[-1, k]:14.7f}")


if __name__ == "__main__":
    main()
