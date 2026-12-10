"""RNA-guided WSI-only baseline pilot: shared core.

Leakage rules enforced here:
  * every RNA quantity (teacher logits, PCs, CPM/HVG/z) is computed from the counts of the
    training partition passed in, and from the labels of that partition only;
  * students take WSI tile embeddings only at prediction time (no RNA argument exists);
  * tile z-scoring is fitted on training-partition tiles only.
"""
import os, sys, time, warnings
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tp53_pilot"))
from tp53_common import ROOT, RD, site_folds, load_cohort, sha256_file, TP53_ENSG   # noqa: F401
from scipy.stats import rankdata

OUT2 = RD + "rna_guided_wsi/"

# ---------------- frozen hyper-parameters (mirrored in RNA_GUIDED_WSI_BASELINE_PROTOCOL.md)
GRID_T = np.logspace(-6, 1, 15)        # RNA teacher L2-logistic C
GRID_LIN = np.logspace(-6, 1, 15)      # linear WSI student C (arms E0/E/Es)
WD = [1e-4, 1e-2]                      # ABMIL weight decay
EP = [10, 20, 40, 80]                  # ABMIL epoch checkpoints (selected by inner CV)
LR, BS, HID, NPC = 5e-4, 32, 128, 32
ALPHA_KD, T_KD = 0.5, 2.0              # arm B
LAM_AUX = 0.5                          # arm C
LAM_CON, TAU = 0.2, 0.1                # arm D
LAM_GD = 0.5                           # arm E (generalised distillation, linear student)


def auc(y, s):
    y = np.asarray(y); r = rankdata(s); n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


# ---------------- RNA preprocessing (training-partition fits; identical to TP53 pilot)
def zfit(X):
    m = X.mean(0); s = X.std(0, ddof=1); s[s < 1e-8] = 1.0
    return m, s


def rna_fit(C):
    lib = C.sum(1, keepdims=True); cpm = C / lib * 1e6
    ok = (cpm >= 1.0).mean(0) >= 0.2
    lc = np.log2(cpm[:, ok] + 1); var = lc.var(0, ddof=1)
    order = np.lexsort((np.arange(len(var)), -var))[:2048]
    sel = np.where(ok)[0][order]
    m, s = zfit(np.log2(cpm[:, sel] + 1))
    return {"sel": sel, "m": m, "s": s}


def rna_apply(P, C):
    lib = C.sum(1, keepdims=True)
    return (np.log2(C[:, P["sel"]] / lib * 1e6 + 1) - P["m"]) / P["s"]


def logit_fit(X, y, C, w=None):
    from sklearn.linear_model import LogisticRegression
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return LogisticRegression(C=C, max_iter=5000, solver="lbfgs").fit(X, y, sample_weight=w)


def split3(y, tss, seed):
    """3-fold site-grouped split inside a training partition; documented fallback to stratified patient folds."""
    try:
        f, _ = site_folds(tss, y, 3, seed=seed, size_tol=(0.20, 0.47), prev_tol=0.20)
        return f, "site"
    except RuntimeError:
        rng = np.random.RandomState(seed); f = np.zeros(len(y), int)
        for c in (0, 1):
            ix = rng.permutation(np.where(y == c)[0]); f[ix] = np.arange(len(ix)) % 3
        return f, "stratified_fallback"


def teacher_xfit(C, y, tss, seed):
    """Cross-fitted RNA-teacher logits for every patient of this training partition.
    C (counts) and y belong to the partition only. Returns (oof_logits, chosen_C, split_kind, edge)."""
    f, kind = split3(y, tss, seed)
    blocks = []
    for j in range(3):
        a, b = f != j, f == j
        P = rna_fit(C[a]); blocks.append((rna_apply(P, C[a]), y[a], rna_apply(P, C[b]), b))
    best, bestC, bestS = -1, None, None
    for Cc in GRID_T:
        s = np.zeros(len(y))
        for Xa, ya, Xb, b in blocks:
            s[b] = logit_fit(Xa, ya, Cc).decision_function(Xb)
        a_ = auc(y, s)
        if a_ > best + 1e-12:
            best, bestC, bestS = a_, Cc, s
    return bestS, bestC, kind, bool(bestC in (GRID_T[0], GRID_T[-1]))


def teacher_reference(Ctr, ytr, tsstr, Cte, seed):
    """RNA-only reference (NOT eligible for WSI-only inference): C from cross-fit on training, refit on all training."""
    _, Cc, _, _ = teacher_xfit(Ctr, ytr, tsstr, seed)
    P = rna_fit(Ctr)
    return logit_fit(rna_apply(P, Ctr), ytr, Cc).decision_function(rna_apply(P, Cte))


def rna_pcs(C):
    """Training-partition RNA representation: top-NPC principal-component scores of the z-scored HVG matrix, unit variance."""
    Z = rna_apply(rna_fit(C), C); Z = Z - Z.mean(0)
    U, S, _ = np.linalg.svd(Z, full_matrices=False)
    sc = U[:, :NPC] * S[:NPC]
    return sc / sc.std(0, ddof=1)


def privileged(C, y, tss, seed):
    t, Cc, kind, edge = teacher_xfit(C, y, tss, seed)
    return {"t": t, "pcs": rna_pcs(C), "teacher_C": Cc, "split_kind": kind, "teacher_edge": edge}


# ---------------- ABMIL student (identical architecture for arms A, B, C, D and shuffled controls)
def make_net(p):
    import torch
    nn = torch.nn

    class ABMIL(nn.Module):
        def __init__(s):
            super().__init__()
            s.enc = nn.Sequential(nn.Linear(p, HID), nn.ReLU(), nn.Dropout(0.25))
            s.V, s.U, s.w = nn.Linear(HID, 64), nn.Linear(HID, 64), nn.Linear(64, 1)
            s.head = nn.Linear(HID, 1)
            s.aux = nn.Linear(HID, NPC)                       # training-only head (arm C)
            s.pw, s.pr = nn.Linear(HID, 64), nn.Linear(NPC, 64)  # training-only projections (arm D)

        def embed(s, x):
            h = s.enc(x)
            a = torch.softmax(s.w(torch.tanh(s.V(h)) * torch.sigmoid(s.U(h))).squeeze(-1), 1)
            return (a.unsqueeze(-1) * h).sum(1)

        def forward(s, x):                                    # WSI-only inference path
            return s.head(s.embed(x)).squeeze(-1)
    return ABMIL()


def train_student(Xtr, ytr, mode, priv, wd, seed, Xev=None, eval_at=(), epochs=None, dev="cuda"):
    """Xtr/Xev: torch tensors (N,64,p) on dev. mode in {erm, kd, aux, con}. priv: dict from privileged() or None.
    Returns net and {epoch: eval logits}. Prediction never sees RNA."""
    import torch
    F = torch.nn.functional
    torch.manual_seed(seed); rng = np.random.RandomState(seed)
    net = make_net(Xtr.shape[2]).to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=wd)
    yt = torch.tensor(ytr, dtype=torch.float32, device=dev)
    if mode in ("kd",):
        soft = torch.sigmoid(torch.tensor(priv["t"], dtype=torch.float32, device=dev) / T_KD)
    if mode in ("aux", "con"):
        pc = torch.tensor(priv["pcs"], dtype=torch.float32, device=dev)
    N = len(ytr); nb = int(np.ceil(N / BS)); epochs = epochs or max(eval_at); evals = {}
    for ep in range(1, epochs + 1):
        net.train()
        for bi in np.array_split(rng.permutation(N), nb):
            bi = torch.tensor(bi, device=dev)
            z = net.embed(Xtr[bi]); lg = net.head(z).squeeze(-1)
            bce = F.binary_cross_entropy_with_logits(lg, yt[bi])
            if mode == "erm":
                loss = bce
            elif mode == "kd":
                loss = (1 - ALPHA_KD) * bce + ALPHA_KD * T_KD ** 2 * F.binary_cross_entropy_with_logits(lg / T_KD, soft[bi])
            elif mode == "aux":
                loss = bce + LAM_AUX * F.mse_loss(net.aux(z), pc[bi])
            elif mode == "con":
                a = F.normalize(net.pw(z), dim=1); b = F.normalize(net.pr(pc[bi]), dim=1)
                L = a @ b.T / TAU; tg = torch.arange(len(bi), device=dev)
                loss = bce + LAM_CON * 0.5 * (F.cross_entropy(L, tg) + F.cross_entropy(L.T, tg))
            opt.zero_grad(); loss.backward(); opt.step()
        if ep in eval_at:
            evals[ep] = predict(net, Xev)
    net.eval()
    return net, evals


def predict(net, X):
    import torch
    net.eval()
    with torch.no_grad():
        out = torch.cat([net(X[i:i + 64]) for i in range(0, X.shape[0], 64)]).cpu().numpy()
    net.train()
    return out


# ---------------- linear WSI student (arms E0 / E / Es): generalised distillation (Lopez-Paz et al. 2016)
def lin_fit(X, y, t, lam, C):
    s = (1 - lam) * y + lam * (1 / (1 + np.exp(-t / T_KD))) if lam > 0 else y.astype(float)
    X2 = np.vstack([X, X]); y2 = np.r_[np.ones(len(y)), np.zeros(len(y))]; w = np.r_[s, 1 - s]
    keep = w > 0
    return logit_fit(X2[keep], y2[keep], C, w[keep])
