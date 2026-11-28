# Québec AI electricity economic analysis

Open [the four-page revised report](final_economic_analysis_v2.pdf). The [verification report](verification_report.md) gives the calculation audit and source limitations. The [changelog](CHANGELOG.md) records the changes from the original analysis.

## Reproduce the analysis

Use Python 3.10 or newer. Run these commands from this folder. The scripts resolve file paths relative to their own location and use bundled inputs. The calculation and verification scripts use the Python standard library.

```sh
python -m pip install -r scripts/requirements.txt
python -B scripts/model.py
python -B scripts/verify.py
python -B scripts/render.py
```

The model writes full-precision CSVs to `data/`. The renderer writes the final PDF and standalone PNG/PDF figures to `figures/`. The plots and tables round values for display. The dependencies listed are the versions used for this build.

| File | Contents |
| --- | --- |
| `data/model_parameters.csv`, `analysis_settings.json`, `welfare_scenarios.csv` | Frozen inherited inputs, numerical settings and welfare cases. The model applies the revised Lambda scenario and reconstructs the 2025 CER benchmark at runtime. |
| `data/verified_inputs.csv` and source observation CSVs | Reconstructed base allocations and evidence transcriptions for capital, payroll and rental inputs. |
| `data/cer_monthly.csv`, `cer_annual.csv` | Québec exports reconstructed from the bundled raw CER monthly and annual inputs. |
| `data/commercial_scenarios.csv`, `break_even.csv`, `viability_windows.csv` | Original and revised commercial results across cost, rent, financing and tariff cases. Tariff C denotes the proposed two-part Rate CD. Commercial values are per server unless the column identifies a site-wide value. |
| `data/export_comparison.csv`, `break_even_curves.csv`, `one_way_sensitivity.csv` | Revised exhibit inputs and sensitivity endpoints. |
| `data/domestic_welfare.csv`, `welfare_sensitivity.csv` | Site-year welfare, threshold values and ownership-by-power-cost grids. An ownership threshold above one is mathematically implied and institutionally infeasible. A blank threshold means the comparison is undefined, infeasible at any utilization through 100%, or has no realized project, as context indicates. A and B use proxy tariff prices. |
| `data/original_vs_revised.csv` | Metric-level comparison and signed difference. Fractions are in units of one, so multiply a utilization difference by 100 to get percentage points. |
| `data/original_commercial_scenarios.csv`, `original_domestic_welfare.csv` | Archived upstream outputs for independent regression checks. |
| `sources/` | Source captures and a source-by-source evidence record. Links in the archived upstream appendix retain their original relative paths. |

Repository inputs come from commit `fd7620101bfd3e2ee0c2d73c15f4dc882b28aa88`. The original retained-power comparison and model lineage are documented in `sources/original_technical_appendix.md`. The separately named `updated_joint_memo.pdf` was unavailable at preparation. The welfare treatment in this release is independently derived from the repository ledger and cannot be attributed to that memo.
