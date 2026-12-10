"""RNA-guided learning under sparse WSI tile budgets (exploratory protocol SB-1): shared core.

Read-only import of the frozen v2 helpers (cv_core: ABMIL student, train_student, predict, self_teacher_xfit,
RNA teacher_xfit, site_folds, load_cohort). Nothing in the v2 directory is modified.

Tile budgets: the 64 stored Virchow2 tiles per patient are an approximately uniform random sample of QC-passing tissue.
For draw d in {0,1,2} each patient's 64 tiles are permuted by a patient/draw-specific RNG; the budget-K bag is the first
K tiles of that permutation (nested: K=8 within 16 within 32 within 64). The SAME bag is used whenever that patient is in a
training partition and when it is evaluated, for every arm (matched budgets). Draw d is tied to training seed d.
"""
import os, sys, hashlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "rna_guided_wsi_cv"))
from cv_core import (ROOT, RD, site_folds, load_cohort, sha256_file, auc, teacher_xfit, train_student, predict,   # noqa: F401
                     self_teacher_xfit, AXIS, KD_AXIS, WD, EP, DROP0)

OUTS = RD + "rna_sparse_budget/"
KS = [8, 16, 32, 64]
SEEDS = [0, 1, 2]                       # seed s also selects tile draw s
REPEATS = 5
SB_AXIS = {"A2": AXIS["A2"], "C": AXIS["A5"], "A7": AXIS["A5"], "B2": AXIS["B2"], "B2w": AXIS["B2"]}  # 4 values each
RNA_FREE_MATCHED = ["A2", "C"]          # R* candidates (tie order)


def arms_for(K):
    # A7 (dense 64-tile WSI teacher) is identical to C at K=64, so it is only run for K<64
    return ["A2", "C", "B2", "B2w"] + (["A7"] if K < 64 else [])


def draw_perm(pid, d):
    s = int(hashlib.sha256(f"sb1|{pid}|{d}".encode()).hexdigest()[:8], 16)
    return np.random.RandomState(s).permutation(64)


def subset_index(ids, K, d):
    """[n_patients, K] tile indices for draw d (nested in K)."""
    return np.stack([draw_perm(p, d)[:K] for p in ids])


def bag(Tg, SUB):
    """Gather per-patient K-tile bags from the [n,64,p] GPU tensor."""
    import torch
    ix = torch.as_tensor(SUB, device=Tg.device).unsqueeze(-1).expand(-1, -1, Tg.shape[2])
    return torch.gather(Tg, 1, ix)
