# Changelog

## v0.1.1 (2026-12-10): documentation-only patch

- `README.md`, headline-results table: the v0.1.0 row labelled "Fixed-prediction diagnostic" quoted the
  LOSO values (B2 0.039 / 0.021, A6 0.066 / 0.044). It is now split into two rows:
  - recipient-block-excluded selection using LOSO (`loso_vs_ref`): B2 0.039 / 0.021, A6 0.066 / 0.044 at T = 2 / 4;
  - fixed-prediction selection diagnostic (`diag_vs_ref`): B2 0.018 / 0.010, A6 0.034 / 0.021 at T = 2 / 4.

  Both are medians over 20 fold × key unit-level medians, with 4,200 target instances per teacher and comparison.
  The values were taken from the unchanged `evidence/diag_targets.csv` and are checked by `verify_saved_evidence.py`.
- `README.md`, `CITATION.cff`: version updated to 0.1.1. `CHANGELOG.md` added. `manifest_sha256.json` regenerated.
- No code, evidence, protocol or configuration file changed. No experiments were rerun.

## v0.1.0 (2026-12-10)

- Initial public research-code snapshot.
