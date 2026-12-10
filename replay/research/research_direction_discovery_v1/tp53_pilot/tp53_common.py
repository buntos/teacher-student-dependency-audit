"""Shared loaders for the TP53 LUAD baseline pilot.

Sealed-test policy: patient_splits.csv is read first and every downstream table is
filtered to train/validation IDs BEFORE label, clinical, QC or feature joins.
No *_SEALED* file is opened anywhere in this package.
"""
import csv, json, re, collections, hashlib
import numpy as np

ROOT = "C:/research/mm_oncology_efficiency/"
RD = ROOT + "results/research_direction_discovery_v1/"
OUT = RD + "tp53_pilot/"
S33 = ROOT + "results/multimodal_encoder_updates_v1/stage33/"
GDC = RD + "endpoint_audit/raw/gdc/"
SPLITS = ROOT + "results/wsi_patch_budget_v1/patient_splits.csv"
TILE_MANIFEST = ROOT + "data/manifests/production_final_v2_tissue080/batches/final_full_cohort_v1_tile_manifest.csv"
TP53_ENSG = "ENSG00000141510"
EGFR_POINT = {"L858R", "T790M", "L861Q", "S768I"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def dev_split():
    rows = {r["case_submitter_id"]: r for r in csv.DictReader(open(SPLITS))}
    dev = {p: r for p, r in rows.items() if r["split"] in ("train", "validation")}
    return rows, dev


def wxs_tested(dev_ids):
    """patient -> list of (file_id, tumour sample submitter_id, file_size) for open masked WXS MAFs."""
    t = collections.defaultdict(list)
    for f in json.load(open(GDC + "masked_maf_files.json"))["data"]["hits"]:
        if f.get("experimental_strategy") != "WXS":
            continue
        for c in f.get("cases", []):
            p = c["submitter_id"]
            if p not in dev_ids:
                continue
            tum = [s["submitter_id"] for s in c.get("samples", []) if s.get("sample_type") == "Primary Tumor"]
            t[p].append((f["file_id"], tum, f.get("file_size"), f["analysis"]["workflow_type"]))
    return t


def tp53_calls(dev_ids):
    """patient -> dict with nonsilent flag and list of (aa_change, consequence, impact). Rules = ea_02."""
    calls = collections.defaultdict(lambda: {"nonsilent": False, "variants": []})
    for h in json.load(open(GDC + "ssm_occurrences_selected_genes.json"))["data"]["hits"]:
        p = h["case"]["submitter_id"]
        if p not in dev_ids:
            continue
        for c in h["ssm"].get("consequence", []):
            tr = c.get("transcript", {})
            if (tr.get("gene") or {}).get("symbol") != "TP53" or not tr.get("is_canonical"):
                continue
            imp = (tr.get("annotation") or {}).get("vep_impact")
            calls[p]["variants"].append((tr.get("aa_change"), tr.get("consequence_type"), imp))
            if imp in ("HIGH", "MODERATE"):
                calls[p]["nonsilent"] = True
    return calls


SMOKE = {"Lifelong Non-Smoker": "never", "Current Smoker": "current",
         "Current Reformed Smoker for > 15 yrs": "reformed_gt15",
         "Current Reformed Smoker for < or = 15 yrs": "reformed_le15",
         "Current Reformed Smoker, Duration Not Specified": "reformed_le15"}


def cdr_sex_age(dev_ids):
    """Only bcr_patient_barcode, gender, age_at_initial_pathologic_diagnosis are kept from TCGA-CDR;
    all other (outcome) columns are discarded at parse time."""
    import sys
    sys.path.insert(0, ROOT + "research/research_direction_discovery_v1/endpoint_audit")
    from ea_xlsx import read_sheet
    rows = read_sheet(RD + "endpoint_audit/raw/cdr/TCGA-CDR-SupplementalTableS1.xlsx", "TCGA-CDR")
    hdr = rows[0]; ib, ig, ia = hdr.index("bcr_patient_barcode"), hdr.index("gender"), hdr.index("age_at_initial_pathologic_diagnosis")
    out = {}
    for r in rows[1:]:
        r = r + [""] * (len(hdr) - len(r))
        if r[ib] in dev_ids:
            try:
                a = float(r[ia])
            except ValueError:
                a = None
            out[r[ib]] = {"male": {"MALE": 1, "FEMALE": 0}.get(r[ig].strip().upper()), "age": a}
    return out


def clinical(dev_ids):
    """Pre-specified clinical covariates only: age, sex, smoking, pack-years, pathologic stage.
    Vital status, follow-up and death fields are never read. Sex from TCGA-CDR (GDC query lacked it);
    age from GDC, falling back to TCGA-CDR."""
    cdr = cdr_sex_age(dev_ids)
    out = {}
    for h in json.load(open(GDC + "cases_clinical.json"))["data"]["hits"]:
        p = h["submitter_id"]
        if p not in dev_ids:
            continue
        dx = [d for d in h.get("diagnoses", []) if d.get("diagnosis_is_primary_disease")]
        d = dx[0] if dx else {}
        ex = (h.get("exposures") or [{}])[0]
        st = d.get("ajcc_pathologic_stage") or ""
        m = re.match(r"Stage (IV|III|II|I)", st)
        age = (d.get("age_at_diagnosis") / 365.25) if d.get("age_at_diagnosis") else (cdr.get(p) or {}).get("age")
        out[p] = {"age": age,
                  "male": (cdr.get(p) or {}).get("male"),
                  "smoke": SMOKE.get(ex.get("tobacco_smoking_status"), "unknown"),
                  "pack_years": ex.get("pack_years_smoked"),
                  "stage": {"I": 1, "II": 2, "III": 3, "IV": 4}.get(m.group(1)) if m else None}
    return out


def load_cohort():
    """Returns the frozen pilot cohort: ids (sorted), labels, tss, and aligned inputs."""
    allrows, dev = dev_split()
    dev_ids = set(dev)
    luad = {p for p in dev_ids if dev[p]["class_label"] == "LUAD"}
    v2 = np.load(RD + "p_rep/p_rep_v2_mean.npz")
    v2_ids = [str(x) for x in v2["ids"]]
    tested = wxs_tested(dev_ids)
    ids = sorted(p for p in luad if p in set(v2_ids) and p in tested)
    calls = tp53_calls(dev_ids)
    y = np.array([int(calls[p]["nonsilent"]) for p in ids])
    tss = np.array([dev[p]["tss"] for p in ids])
    pos = {p: i for i, p in enumerate(v2_ids)}
    Xw = v2["mean"][[pos[p] for p in ids]].astype(np.float64)
    idx = list(csv.DictReader(open(S33 + "rna_features_trainval_index.csv")))
    rpos = {r["case_submitter_id"]: int(r["row"]) for r in idx}
    counts = np.load(S33 + "rna_counts_universe_trainval.npy", mmap_mode="r")
    C = np.asarray(counts[[rpos[p] for p in ids]], dtype=np.float64)
    genes = [r["gene_id_unversioned"] for r in csv.DictReader(open(S33 + "rna_gene_params.csv"))]
    return {"ids": ids, "y": y, "tss": tss, "Xw": Xw, "counts": C, "genes": genes,
            "dev": dev, "tested": tested, "calls": calls, "v2_ids": v2_ids, "rna_rows": rpos}


def site_folds(tss, y, k, seed, max_tries=1000, size_tol=(0.12, 0.28), prev_tol=0.15):
    """Randomised greedy site->fold assignment. Accept if every fold holds 12-28% of patients
    and its mutant fraction is within +-0.15 of the overall rate. Returns fold array and tries used."""
    sites = sorted(set(tss.tolist()))
    n = len(tss); P = y.mean()
    size = {s: int((tss == s).sum()) for s in sites}
    for t in range(max_tries):
        rng = np.random.RandomState(seed * 10007 + t)
        order = [sites[i] for i in rng.permutation(len(sites))]
        load = np.zeros(k); fmap = {}
        for s in order:
            j = int(np.argmin(load + rng.uniform(0, 1e-6, k))); fmap[s] = j; load[j] += size[s]
        f = np.array([fmap[s] for s in tss])
        ok = all(size_tol[0] * n <= (f == j).sum() <= size_tol[1] * n and abs(y[f == j].mean() - P) <= prev_tol
                 for j in range(k))
        if ok:
            return f, t
    raise RuntimeError("no feasible site-grouped assignment")
