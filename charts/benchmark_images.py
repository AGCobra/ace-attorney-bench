"""The final chart set for the main (reworded, V2) benchmark, one file each, in benchmark_images/.

    python3 charts/benchmark_images.py

The two release-date charts share one y scale (20-100%) so they compare directly.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import params_chart  # noqa: E402
from all_results import load  # noqa: E402
from release_chart import chart  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "benchmark_images"

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    runs = load()
    chart("main", runs, OUT / "score_by_release_date.png", ylim=(20, 100))
    chart("main", runs, OUT / "score_by_release_date_0_penalties.png", clean=True, ylim=(20, 100))
    params_chart.main("main", OUT / "open_weight_score_by_parameters.png")
    params_chart.main("main", OUT / "open_weight_score_by_parameters_0_penalties.png", clean=True)
