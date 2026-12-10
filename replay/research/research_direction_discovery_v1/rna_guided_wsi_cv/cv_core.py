"""RNA-guided WSI controlled validation (protocol v2): shared core.

Re-uses (read-only import) the frozen v1 helpers for cohort loading, folds, RNA preprocessing and the RNA teacher.
Leakage rules:
  * every teacher (RNA, linear-WSI, ABMIL self-distillation) produces CROSS-FITTED logits for the patients of the
    training partition passed in, using only that partition's features and labels;
  * students take WSI tile embeddings only at prediction time (predict(net, X));
  * tile z-scoring is fitted on training-partition tiles only.
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rna_guided_wsi"))
from rgw_core import (ROOT, RD, site_folds, load_cohort, sha256_file, auc, zfit, logit_fit, split3,   # noqa: F401
                      teacher_xfit, rna_fit, rna_apply, GRID_T, HID)

OUT3 = RD + "rna_guided_wsi_cv/"

# ---------------- frozen hyper-parameters (mirrored in RNA_GUIDED_WSI_CONTROLLED_PROTOCOL.md)
LR, BS = 5e-4, 32
WD = [1e-4, 1e-1]                              # shared weight-decay axis (all arms)
EP = [1, 2, 3, 5, 8, 12, 20, 30]               # shared epoch checkpoints (all arms)
DROP0 = 0.25                                   # dropout for every arm except A2 (which tunes it)
AXIS = {                                       # arm-specific axis: exactly 4 values per arm
    "A2": [("drop", 0.0), ("drop", 0.25), ("drop", 0.5), ("drop", 0.75)],
    "A3": [("eps", 0.05), ("eps", 0.10), ("eps", 0.20), ("eps", 0.30)],
}
KD_AXIS = [(0.25, 2.0), (0.5, 2.0), (0.75, 2.0), (0.5, 4.0)]   # (alpha, T) shared by ALL distillation arms
for a in ("A4", "A5", "A6", "B2", "B2w"):
    AXIS[a] = [("kd", at) for at in KD_AXIS]
TF_LOGIT = float(np.log(0.8 / 0.2))            # A4 class-conditional constant teacher logit (+/-)
RNA_FREE = ["A2", "A3", "A4", "A5", "A6"]      # order also = tie-break order for R*
ARMS = RNA_FREE + ["B2", "B2w"]


def make_net(p, drop):
    import torch
    nn = torch.nn

    class ABMIL(nn.Module):
        def __init__(s):
            super().__init__()
            s.enc = nn.Sequential(nn.Linear(p, HID), nn.ReLU(), nn.Dropout(drop))
            s.V, s.U, s.w = nn.Linear(HID, 64), nn.Linear(HID, 64), nn.Linear(64, 1)
            s.head = nn.Linear(HID, 1)

        def forward(s, x):                    # WSI-only inference path
            h = s.enc(x)
            a = torch.softmax(s.w(torch.tanh(s.V(h)) * torch.sigmoid(s.U(h))).squeeze(-1), 1)
            return s.head((a.unsqueeze(-1) * h).sum(1)).squeeze(-1)
    return ABMIL()


def predict(net, X):
    import torch
    net.eval()
    with torch.no_grad():
        out = torch.cat([net(X[i:i + 64]) for i in range(0, X.shape[0], 64)]).cpu().numpy()
    net.train()
    return out


def train_student(Xtr, ytr, cfg, t, wd, seed, Xev=None, eval_at=(), epochs=None, dev="cuda"):
    """cfg = (kind, value) from AXIS. kind: drop -> ERM with that dropout; eps -> label smoothing;
    kd -> (alpha, T) distillation from teacher logits t (numpy, training patients only). Prediction never sees t."""
    import torch
    F = torch.nn.functional
    kind, val = cfg
    torch.manual_seed(seed); rng = np.random.RandomState(seed)
    net = make_net(Xtr.shape[2], val if kind == "drop" else DROP0).to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=wd)
    yt = torch.tensor(ytr, dtype=torch.float32, device=dev)
    if kind == "eps":
        yt = yt * (1 - val) + val / 2
    if kind == "kd":
        al, T = val; soft = torch.sigmoid(torch.tensor(t, dtype=torch.float32, device=dev) / T)
    N = len(ytr); nb = int(np.ceil(N / BS)); epochs = epochs or max(eval_at); evals = {}
    for ep in range(1, epochs + 1):
        net.train()
        for bi in np.array_split(rng.permutation(N), nb):
            bi = torch.tensor(bi, device=dev)
            lg = net(Xtr[bi]); loss = F.binary_cross_entropy_with_logits(lg, yt[bi])
            if kind == "kd":
                loss = (1 - al) * loss + al * T ** 2 * F.binary_cross_entropy_with_logits(lg / T, soft[bi])
            opt.zero_grad(); loss.backward(); opt.step()
        if ep in eval_at:
            evals[ep] = predict(net, Xev)
    net.eval()
    return net, evals


# ---------------- RNA-free teachers (cross-fitted inside the training partition, same split3 as the RNA teacher)
def lin_wsi_teacher_xfit(Xm, y, tss, seed):
    """A6: L2-logistic on z-scored mean-pooled WSI embeddings; same cross-fit/C-selection pipeline as the RNA teacher."""
    f, kind = split3(y, tss, seed)
    blocks = []
    for j in range(3):
        a, b = f != j, f == j; m, s = zfit(Xm[a]); blocks.append(((Xm[a] - m) / s, y[a], (Xm[b] - m) / s, b))
    best, bestC, bestS = -1, None, None
    for Cc in GRID_T:
        sc = np.zeros(len(y))
        for Xa, ya, Xb, b in blocks:
            sc[b] = logit_fit(Xa, ya, Cc).decision_function(Xb)
        a_ = auc(y, sc)
        if a_ > best + 1e-12:
            best, bestC, bestS = a_, Cc, sc
    return bestS, {"C": bestC, "kind": kind, "edge": bool(bestC in (GRID_T[0], GRID_T[-1])), "xfit_auroc": best}


def self_teacher_xfit(Xp, y, tss, seed, dev):
    """A5: born-again / self-distillation teacher = same ABMIL (ERM, dropout DROP0, wd 1e-4), cross-fitted inside the
    partition; teacher epoch chosen from EP by pooled cross-fit AUROC (mirrors the RNA teacher's C selection)."""
    import torch
    f, kind = split3(y, tss, seed); sc = {e: np.zeros(len(y)) for e in EP}
    for j in range(3):
        a, b = np.where(f != j)[0], np.where(f == j)[0]
        X = Xp[torch.tensor(a, device=dev)]; m = X.mean((0, 1)); s = X.std((0, 1)); s[s < 1e-6] = 1.0
        _, ev = train_student((X - m) / s, y[a], ("drop", DROP0), None, 1e-4, 7000 + seed,
                              Xev=(Xp[torch.tensor(b, device=dev)] - m) / s, eval_at=EP, dev=dev)
        for e in EP:
            sc[e][b] = ev[e]
    best = max(EP, key=lambda e: (auc(y, sc[e]), -e))
    return sc[best], {"epoch": best, "kind": kind, "xfit_auroc": auc(y, sc[best])}


def teachers(idx, y, tss, counts, Xm, Tg, key, dev):
    """All teacher targets for training partition idx. Returns {arm: logits or None} and diagnostics."""
    k = key; out, diag = {}, {}
    t_rna, C, kind, edge = teacher_xfit(counts[idx], y[idx], tss[idx], 3000 + k)
    out["B2"] = t_rna; diag["rna"] = {"C": C, "kind": kind, "edge": edge, "xfit_auroc": auc(y[idx], t_rna)}
    w = t_rna.copy(); rng = np.random.RandomState(600000 + k)       # within-class permutation: same per-class
    for c in (0, 1):                                                 # soft-target distribution, no patient link
        ix = np.where(y[idx] == c)[0]; w[ix] = t_rna[rng.permutation(ix)]
    out["B2w"] = w; diag["rna_w_xfit_auroc"] = auc(y[idx], w)
    out["A4"] = np.where(y[idx] == 1, TF_LOGIT, -TF_LOGIT)
    out["A6"], diag["lin_wsi"] = lin_wsi_teacher_xfit(Xm[idx], y[idx], tss[idx], 3000 + k)
    import torch
    out["A5"], diag["self"] = self_teacher_xfit(Tg[torch.tensor(idx, device=dev)].float(), y[idx], tss[idx], 3000 + k, dev)
    out["A2"] = out["A3"] = None
    return out, diag
