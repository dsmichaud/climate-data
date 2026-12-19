# Station temperature corrections

Run from the repository root with Python 3.12 and NumPy.

    python forecast/bias/train.py
    python forecast/bias/adapt.py
    python forecast/bias/apply.py ndfd-2026-07-01-2026-12-19.zip > comparison.csv

Use a [reconstruction ZIP](https://github.com/dsmichaud/climate-data/releases/tag/ndfd-temp-v1). The export keeps original forecasts and adds corrected_f for eligible midday NDFD 2 m forecasts from 2025 onward. Blank means no correction. Run python forecast/bias/live.py with the recovery dependencies to produce latest.json. GitHub checks at 13:27 and 16:27 UTC and saves distinct snapshots to the forecast-preview branch. Station Climate displays them separately for up to 27 hours, preserving the official NWS forecast.

Each airport uses a robust regularized regression of observation minus forecast, capped at ±6°F. Candidates use a constant, seasonal and local-hour harmonics, or additional forecast temperature and lead interactions. Train on April 2020–December 2023, choose lowest MAE on 2024, refit through 2024. A three-day buffer at each year boundary prevents future targets leaking into training. The test uses matched local valid times from January 2025 through the last available December 2026 observation. The model file reports n, bias, MAE, RMSE and fraction of misses ≥5°F. Bias is forecast minus observation.

Eligibility requires ≥1% validation MAE improvement and a positive lower endpoint for the 95% paired test MAE improvement interval (2,500 weekly block bootstrap samples per station, no multiplicity adjustment). Test data informed eligibility, so performance for the selected group needs prospective confirmation.

The adaptive results are exploratory, developed after reviewing the fixed test. They use short-range residuals from a 45-day rolling window ending 24 hours before forecast reference time. Historical observations may have been revised. No adaptive adjustment is applied by the export.
