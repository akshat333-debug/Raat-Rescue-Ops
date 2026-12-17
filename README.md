# Raat Basera Live

Which Delhi night shelter has a bed tonight? Built for WeMakeDevs Winter Hacks (Dec 17-20, 2026).

- `pipeline/scrape.py`: pulls DUSIB's public nightly occupancy report (382 shelters, 30-night history).
- `pipeline/backtest.py`: forecast baselines scored on real data with a frozen dev/test split.
- `pipeline/geocheck.py`: shelter coordinates, gaps filled with Amazon Location.

Raw HTML is not committed (it lists staff phone numbers).
