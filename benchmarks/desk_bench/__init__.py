"""Benchmarks: detection under lighting conditions (COCO), tracking on video (Objectron), runtime latency. See docs/testing/benchmark.md."""

from pathlib import Path

BENCH_HOME = Path(__file__).resolve().parent.parent     # benchmarks/: holds data/ and results/
