"""Offline simulator for checking the rating system against a known truth.

Builds a fake world where every photo's true score is known, lets fake
voters (each with their own fixed tastes) vote, runs the real rating math on
those votes, and measures whether the confidence ranges actually contain the
truth as often as they claim to. Run it with `python -m sim.run`.
"""
