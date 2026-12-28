"""Statistics and plotting helpers shared by plots.ipynb and task1_and_task2.ipynb.

One simulation run is a list of patient records: [patient type, logs, waiting time, total time].
"""
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter

from main import run_simulation

BLUE = "#4C78A8"
ORANGE = "#F58518"
GREEN = "#54A24B"
RED = "#E45756"

STATION_COLORS = {
    "Registration": BLUE,
    "Casualty Ward": ORANGE,
    "XRay": GREEN,
    "Plaster": RED,
}

PATIENT_TYPES = [1, 2, 3, 4]
CW2_LIMITS = [0, 1, 2, 3, 4, 5, 6, 8, 10, None]  # None = unlimited queue

SIMULATION_START = 7 * 60 + 30  # 07:30 in minutes after midnight


# --- Simulation -----------------------------------------------------------------------------

def simulate_runs(
    n_runs, n_patients, arrival_rate, cw2_queue_limit=None, first_seed=None, priority_rule=None
):
    """Yield (logs, stats) for n_runs independent runs.

    With first_seed, run i uses the seed first_seed + i. Without it, the runs are not reproducible.
    Without priority_rule, patients are served first come, first served.
    """
    for i in range(n_runs):
        if first_seed is None:
            np.random.seed()  # reseed numpy from system entropy
            seed = None
        else:
            seed = first_seed + i
        yield run_simulation(
            n_patients,
            arrival_rate,
            cw2_queue_limit=cw2_queue_limit,
            seed=seed,
            return_stats=True,
            priority_rule=priority_rule,
        )


# --- Statistics -----------------------------------------------------------------------------

def _records(logs, patient_type):
    """Return the records of one patient type, or all records for "All"."""
    if patient_type == "All":
        return logs
    return [record for record in logs if int(record[0]) == patient_type]


def total_times(logs, patient_type="All"):
    return [total_time for _, _, _, total_time in _records(logs, patient_type)]


def waiting_times(logs, patient_type="All"):
    return [waiting_time for _, _, waiting_time, _ in _records(logs, patient_type)]


def service_times(logs, patient_type="All"):
    return [total_time - waiting_time for _, _, waiting_time, total_time in _records(logs, patient_type)]


def ci_half_width(values):
    """Half width of the 95 % confidence interval of the mean."""
    return 1.96 * np.std(values, ddof=1) / np.sqrt(len(values))


def summarize_limit(limit, runs, baseline_totals=None):
    """Summarize the (logs, stats) runs simulated with one CW2 queue limit.

    baseline_totals: mean total time of each baseline run. If given, the result also contains
    the run-by-run difference to it (negative = faster than the baseline).
    """
    mean_totals, mean_waits, sd_totals = [], [], []
    redirects, cw1_max_queues, cw2_max_queues, cw1_shares = [], [], [], []

    for logs, stats in runs:
        totals = total_times(logs)
        mean_totals.append(np.mean(totals))
        sd_totals.append(np.std(totals, ddof=1))
        mean_waits.append(np.mean(waiting_times(logs)))
        redirects.append(stats["redirected_to_cw1"])
        cw1_max_queues.append(stats["cw1_max_queue"])
        cw2_max_queues.append(stats["cw2_max_queue"])
        cw1_shares.append(100 * stats["cw1_patients"] / (stats["cw1_patients"] + stats["cw2_patients"]))

    summary = {
        "limit": limit,
        "label": str(limit),
        "mean_total": np.mean(mean_totals),
        "ci_total": ci_half_width(mean_totals),
        "mean_wait": np.mean(mean_waits),
        "mean_sd": np.mean(sd_totals),
        "mean_redirects": np.mean(redirects),
        "max_cw1_q": max(cw1_max_queues),
        "max_cw2_q": max(cw2_max_queues),
        "cw1_share": np.mean(cw1_shares),
    }
    if baseline_totals is not None:
        diffs = np.array(mean_totals) - np.array(baseline_totals)
        summary["mean_diff"] = np.mean(diffs)
        summary["ci_diff"] = ci_half_width(diffs)
    return summary


# --- Plotting -------------------------------------------------------------------------------

def type_labels(patient_types):
    return [f"Type {patient_type}" for patient_type in patient_types]


def style_axes(ax, xlabel, ylabel, title, grid_axis="y"):
    """Set the axis labels, the title and the dashed grid used in all plots."""
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(axis=grid_axis, linestyle="--", alpha=0.3)


def format_clock_axis(ax):
    """Show simulation minutes on the x-axis as time of day (HH:MM)."""
    def to_clock(minutes, _):
        minutes_of_day = SIMULATION_START + minutes
        return f"{int(minutes_of_day // 60) % 24:02d}:{int(minutes_of_day) % 60:02d}"

    ax.xaxis.set_major_formatter(FuncFormatter(to_clock))


def plot_limit_overview(results, time_title, redirect_title):
    """Plot mean total time (95 % CI) and number of redirections per CW2 queue limit."""
    labels = [r["label"] for r in results]
    x = np.arange(len(labels))
    fig, (time_ax, redirect_ax) = plt.subplots(1, 2, figsize=(13, 5))

    time_ax.errorbar(
        x,
        [r["mean_total"] for r in results],
        yerr=[r["ci_total"] for r in results],
        fmt="-o",
        color=BLUE,
        capsize=4,
    )
    time_ax.set_xticks(x, labels)
    style_axes(time_ax, "CW2 queue limit", "Mean overall treatment time [min]", time_title)

    bars = redirect_ax.bar(x, [r["mean_redirects"] for r in results], color=ORANGE)
    redirect_ax.bar_label(bars, fmt="%.1f")
    redirect_ax.set_xticks(x, labels)
    style_axes(redirect_ax, "CW2 queue limit", "Average redirected visits per run", redirect_title)

    fig.tight_layout()
    plt.show()


def plot_paired_difference(results, optimal_limit=None):
    """Plot the difference to the unlimited baseline for every limited CW2 queue.

    If optimal_limit is given, that limit is highlighted and explained in the legend.
    """
    limited = [r for r in results if r["limit"] is not None]
    labels = [r["label"] for r in limited]
    diffs = [r["mean_diff"] for r in limited]
    x = np.arange(len(labels))
    highlight = optimal_limit is not None

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.axhline(0, color="black", linestyle="--", linewidth=1, label="Unlimited CW2 baseline")
    ax.errorbar(
        x,
        diffs,
        yerr=[r["ci_diff"] for r in limited],
        fmt="-o",
        color=BLUE,
        capsize=4,
        label="Paired difference (95% CI)" if highlight else None,
    )
    if highlight:
        position = labels.index(str(optimal_limit))
        ax.scatter(
            [position],
            [diffs[position]],
            color=RED,
            s=70,
            zorder=5,
            label=f"Optimal limit (L = {optimal_limit})",
        )
    ax.set_xticks(x, labels)
    style_axes(
        ax,
        "CW2 queue limit",
        "Change in mean overall treatment time [min]",
        "Paired difference vs. unlimited CW2 baseline (500 replications, 95% CI)",
    )
    ax.legend(loc="lower right" if highlight else "best")
    fig.tight_layout()
    plt.show()
