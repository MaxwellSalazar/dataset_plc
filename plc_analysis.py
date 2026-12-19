"""Reproducible descriptive checks for the revised PLC article.

Reads only plc_data.csv. Outputs are derived summaries, never new measurements.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import statsmodels.api as sm
import statsmodels.formula.api as smf


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "plc_data.csv"
OUT = ROOT / "plc_results"
OUT.mkdir(exist_ok=True)
ORDER = ["Foco", "Motor", "Capacitor", "Carga inductiva"]
RATE = "Tasa powerline [Mbps]"
UPLOAD = "Subida [Mbps]"
DOWNLOAD = "Bajada [Mbps]"
POSITION = "Distancia [m]"

df = pd.read_csv(DATA, encoding="utf-8-sig")
expected_columns = ["Prueba N°", "Carga", POSITION, "Paquetes perdidos", UPLOAD,
                    DOWNLOAD, RATE, "Archivo origen"]
if list(df.columns) != expected_columns:
    raise ValueError("Unexpected CSV schema")
if len(df) != 3600 or set(df["Carga"]) != set(ORDER):
    raise ValueError("Unexpected dataset size or load labels")
if sorted(df[POSITION].unique()) != list(range(20, 101, 10)):
    raise ValueError("Unexpected position levels")
sizes = df.groupby(["Carga", POSITION], observed=True).size()
if len(sizes) != 36 or not sizes.eq(100).all():
    raise ValueError("Expected 100 rows in each of 36 labeled cells")

cells = df.groupby(["Carga", POSITION], observed=True)[RATE].agg(
    n="size", mean="mean", sd="std", minimum="min", maximum="max"
).reset_index()
cells["cv_percent"] = 100 * cells["sd"] / cells["mean"]
cells["nominal_separation_m"] = cells[POSITION] - 10
cells.to_csv(OUT / "cell_stats.csv", index=False)

models = []
for load in ORDER:
    sub = cells[cells["Carga"] == load].sort_values(POSITION)
    x = sub["nominal_separation_m"].to_numpy(dtype=float)
    y = sub["mean"].to_numpy(dtype=float)
    linear = sm.OLS(y, sm.add_constant(x)).fit()
    logarithmic = sm.OLS(y, sm.add_constant(np.log(x))).fit()
    pieces = [(float(sm.OLS(y, np.column_stack([np.ones(len(x)), x,
                np.maximum(x-k, 0)])).fit().aic), int(k)) for k in x[1:-1]]
    knot = min(pieces)[1]
    models.append({
        "Carga": load,
        "slope_Mbps_per_m": float(linear.params[1]),
        "slope_model_low95": float(linear.conf_int()[1, 0]),
        "slope_model_high95": float(linear.conf_int()[1, 1]),
        "linear_r2": float(linear.rsquared), "log_r2": float(logarithmic.rsquared),
        "linear_aic": float(linear.aic), "log_aic": float(logarithmic.aic),
        "relative_change_percent": float(100 * (y[-1] / y[0] - 1)),
        "piecewise_knot_nominal_m": knot,
    })
pd.DataFrame(models).to_csv(OUT / "regression_by_series.csv", index=False)

associations = []
for metric in [RATE, UPLOAD, DOWNLOAD]:
    y = df[metric].to_numpy(dtype=float)
    group_mean = df.groupby(POSITION, observed=True)[metric].transform("mean").to_numpy()
    eta2 = float(((group_mean - y.mean()) ** 2).sum() / ((y - y.mean()) ** 2).sum())
    rho = float(spearmanr(df[POSITION], y).statistic)
    associations.append({"metric": metric, "position_eta2": eta2, "spearman_rho": rho})
pd.DataFrame(associations).to_csv(OUT / "position_association.csv", index=False)

frame = df.rename(columns={RATE: "rate", POSITION: "position", "Carga": "condition"}).copy()
for outcome in ["rate", "rank_rate"]:
    if outcome == "rank_rate":
        frame[outcome] = frame["rate"].rank()
    fit = smf.ols(f"{outcome} ~ C(position) * C(condition)", data=frame).fit()
    anova = sm.stats.anova_lm(fit, typ=2)
    anova["share_of_total"] = anova["sum_sq"] / anova["sum_sq"].sum()
    anova.to_csv(OUT / f"anova_{outcome}.csv")

q = df.groupby(["Carga", POSITION], observed=True)[RATE]
q1 = q.transform(lambda x: x.quantile(.25))
q3 = q.transform(lambda x: x.quantile(.75))
flag = (df[RATE] < q1 - 1.5 * (q3 - q1)) | (df[RATE] > q3 + 1.5 * (q3 - q1))
flagged_cells = df.loc[flag].groupby(["Carga", POSITION], observed=True).size()
max_slope_change = 0.0
for load in ORDER:
    before = cells[cells["Carga"] == load].sort_values(POSITION)
    after = df.loc[(df["Carga"] == load) & ~flag].groupby(POSITION)[RATE].mean()
    x = before["nominal_separation_m"].to_numpy()
    slope_before = sm.OLS(before["mean"].to_numpy(), sm.add_constant(x)).fit().params[1]
    slope_after = sm.OLS(after.to_numpy(), sm.add_constant(x)).fit().params[1]
    max_slope_change = max(max_slope_change, abs(float(slope_after - slope_before)))

means = cells.pivot(index=POSITION, columns="Carga", values="mean")
summary = {
    "rows": len(df), "labeled_cells": len(sizes), "rows_per_cell": 100,
    "conditions": ORDER, "positions_m": sorted(int(x) for x in df[POSITION].unique()),
    "reported_rate_min_Mbps": float(df[RATE].min()),
    "reported_rate_max_Mbps": float(df[RATE].max()),
    "within_cell_cv_median_percent": float(cells["cv_percent"].median()),
    "within_cell_cv_max_percent": float(cells["cv_percent"].max()),
    "upload_median_Mbps": float(df[UPLOAD].median()),
    "download_median_Mbps": float(df[DOWNLOAD].median()),
    "upload_95_5_count": int(df[UPLOAD].eq(95.5).sum()),
    "download_95_5_count": int(df[DOWNLOAD].eq(95.5).sum()),
    "upload_at_least_90_fraction": float(df[UPLOAD].ge(90).mean()),
    "download_at_least_90_fraction": float(df[DOWNLOAD].ge(90).mean()),
    "rows_with_zero_recorded_loss": int(df["Paquetes perdidos"].eq(0).sum()),
    "lamp_motor_cell_mean_correlation": float(means["Foco"].corr(means["Motor"])),
    "tukey_flagged_rows": int(flag.sum()),
    "tukey_flagged_cells": len(flagged_cells),
    "max_slope_change_after_tukey_exclusion_Mbps_per_m": max_slope_change,
}
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
print(f"Validated {len(df)} CSV rows; wrote current descriptive outputs to {OUT}")
