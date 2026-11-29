# -*- coding: utf-8 -*-
"""Chi so xac minh cap anh (LFW), khong phu thuoc OpenCV hay webcam.

Diem cao hon la giong hon (cosine). Du doan "cung nguoi" khi diem >= nguong.
Nhan: 1 = cap that (genuine), 0 = cap gia (impostor).
"""

try:
    import numpy as np
except ImportError:  # suite van chay neu may chua cai numpy
    np = None

# Diem gan cho cap khong trich duoc vector. Nam ngoai [-1, 1] de khong trung cosine that.
FAIL_SCORE = -2.0


def _need_np():
    if np is None:
        raise RuntimeError("Thieu numpy")
    return np


def _as_float(scores):
    return _need_np().asarray(scores, dtype=np.float64)


def _as_label(labels):
    labels = _need_np().asarray(labels, dtype=np.int32)
    if labels.size and not np.isin(labels, (0, 1)).all():
        raise ValueError("nhan chi duoc 0 hoac 1")
    return labels


def rates_at_threshold(scores, labels, threshold):
    """Accuracy, FAR, FRR, TAR tai mot nguong.

    FAR: ti le cap gia bi nhan (nguoi la duoc chap nhan).
    FRR: ti le cap that bi tu choi.
    TAR: 1 - FRR.
    """
    scores = _as_float(scores)
    labels = _as_label(labels)
    if scores.shape != labels.shape:
        raise ValueError("scores va labels khac do dai")
    pred = scores >= float(threshold)
    pos = labels == 1
    neg = ~pos
    tp = int(np.sum(pred & pos))
    fn = int(np.sum(~pred & pos))
    fp = int(np.sum(pred & neg))
    tn = int(np.sum(~pred & neg))
    n_pos = int(pos.sum())
    n_neg = int(neg.sum())
    n = int(labels.size)
    return {
        "n": n,
        "n_genuine": n_pos,
        "n_impostor": n_neg,
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "accuracy": (tp + tn) / n if n else float("nan"),
        "far": fp / n_neg if n_neg else float("nan"),
        "frr": fn / n_pos if n_pos else float("nan"),
        "tar": tp / n_pos if n_pos else float("nan"),
    }


def roc_curve(scores, labels):
    """Duong ROC. Diem cao = duong tinh. Tra ve fpr, tpr, thresholds (giam dan)."""
    scores = _as_float(scores)
    labels = _as_label(labels)
    if scores.shape != labels.shape:
        raise ValueError("scores va labels khac do dai")
    if scores.size == 0:
        empty = np.zeros(0, dtype=np.float64)
        return empty, empty, empty
    order = np.argsort(-scores, kind="mergesort")
    ordered_scores = scores[order]
    ordered_labels = labels[order]
    # Gom diem bang nhau: moi nguong mot diem, sau khi tinh ca nhom hoa.
    if ordered_scores.size == 1:
        distinct = np.array([], dtype=int)
    else:
        distinct = np.flatnonzero(np.diff(ordered_scores))
    last = np.r_[distinct, ordered_scores.size - 1]
    tps = np.cumsum(ordered_labels == 1, dtype=np.float64)[last]
    fps = np.cumsum(ordered_labels == 0, dtype=np.float64)[last]
    n_pos = int((labels == 1).sum())
    n_neg = int((labels == 0).sum())
    tpr = tps / n_pos if n_pos else np.zeros_like(tps)
    fpr = fps / n_neg if n_neg else np.zeros_like(fps)
    thresholds = ordered_scores[last]
    tpr = np.r_[0.0, tpr]
    fpr = np.r_[0.0, fpr]
    thresholds = np.r_[float(thresholds[0]) + 1.0, thresholds]
    return fpr, tpr, thresholds


def _trapezoid(y, x):
    xp = _need_np()
    if hasattr(xp, "trapezoid"):
        return float(xp.trapezoid(y, x))
    return float(xp.trapz(y, x))


def roc_auc(scores, labels):
    """Dien tich duoi ROC (quy tac hinh thang)."""
    labels = _as_label(labels)
    if not np.any(labels == 1) or not np.any(labels == 0):
        return float("nan")
    fpr, tpr, _ = roc_curve(scores, labels)
    if fpr.size < 2:
        return float("nan")
    return _trapezoid(tpr, fpr)


def auc_mann_whitney(scores, labels):
    """AUC = P(diem that > diem gia) + 0.5 P(bang). Dung de kiem tra roc_auc."""
    scores = _as_float(scores)
    labels = _as_label(labels)
    pos = scores[labels == 1]
    neg = scores[labels == 0]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    diff = pos[:, None] - neg[None, :]
    return float((np.sum(diff > 0) + 0.5 * np.sum(diff == 0)) / diff.size)


def equal_error_rate(scores, labels):
    """EER: noi suy cho FAR = FRR tren ROC. Kem diem roi rac gan nhat.

    eer la gia tri noi suy. discrete_eer = min max(FAR, FRR) tren cac diem ROC,
    discrete_threshold la nguong tuong ung (cao nhat neu hoa).
    """
    fpr, tpr, thresholds = roc_curve(scores, labels)
    if fpr.size == 0:
        return {"eer": float("nan"), "far": float("nan"), "frr": float("nan"),
                "discrete_eer": float("nan"), "discrete_threshold": float("nan")}
    fnr = 1.0 - tpr
    diff = fpr - fnr
    zeros = np.flatnonzero(np.abs(diff) <= 1e-12)
    if zeros.size:
        j = int(zeros[0])
        eer = float(fpr[j])
        far, frr = eer, eer
    else:
        sign = np.sign(diff)
        cross = np.flatnonzero(sign[:-1] * sign[1:] < 0)
        if cross.size == 0:
            j = int(np.argmin(np.abs(diff)))
            eer = float((fpr[j] + fnr[j]) / 2.0)
            far, frr = float(fpr[j]), float(fnr[j])
        else:
            i = int(cross[0])
            d0, d1 = float(diff[i]), float(diff[i + 1])
            alpha = 0.0 if d1 == d0 else d0 / (d0 - d1)
            far = float(fpr[i] + alpha * (fpr[i + 1] - fpr[i]))
            frr = float(fnr[i] + alpha * (fnr[i + 1] - fnr[i]))
            eer = float((far + frr) / 2.0)
    # Diem roi rac: uu tien |FAR-FRR| nho, roi eer nho, roi nguong cao.
    gap = np.maximum(fpr, fnr)
    best_i = 0
    best_key = None
    for i in range(gap.size):
        key = (float(gap[i]), abs(float(diff[i])), -float(thresholds[i]))
        if best_key is None or key < best_key:
            best_key = key
            best_i = i
    return {
        "eer": eer,
        "far": far,
        "frr": frr,
        "discrete_eer": float(gap[best_i]),
        "discrete_far": float(fpr[best_i]),
        "discrete_frr": float(fnr[best_i]),
        "discrete_threshold": float(thresholds[best_i]),
    }


def tar_at_far_cap(scores, labels, far_target):
    """TAR lon nhat voi mot nguong that sao cho FAR <= far_target.

    Nguong thap nhat thoa man (TAR khong giam khi ha nguong).
    Tra ve tar, far, threshold. None neu khong co cap.
    """
    scores = _as_float(scores)
    labels = _as_label(labels)
    if scores.size == 0:
        return None
    pos = scores[labels == 1]
    neg = scores[labels == 0]
    if pos.size == 0 or neg.size == 0:
        return None
    candidates = np.unique(scores)
    hi = float(np.nextafter(candidates.max(), np.float64(np.inf)))
    ordered = np.r_[candidates, hi]
    ordered.sort()
    target = float(far_target)
    chosen = None
    for threshold in ordered:
        t = float(threshold)
        far = float(np.mean(neg >= t))
        if far <= target + 1e-15:
            tar = float(np.mean(pos >= t))
            chosen = {"tar": tar, "far": far, "threshold": t}
            break
    return chosen


def best_accuracy_threshold(scores, labels):
    """Nguong cao nhat dat accuracy toi da tren tap nay.

    Du doan khop khi diem >= nguong. Hoa accuracy thi giu nguong cao hon
    (it chap nhan nham hon). Nguong "cao hon moi diem" la tu choi het.
    """
    scores = _as_float(scores)
    labels = _as_label(labels)
    n = int(scores.size)
    if n == 0:
        return {"threshold": 0.0, "accuracy": float("nan")}
    order = np.argsort(scores, kind="mergesort")
    ordered = scores[order]
    y = labels[order]
    n_pos = int(y.sum())
    n_neg = n - n_pos
    best_acc = n_neg / n
    best_t = float(np.nextafter(ordered[-1], np.float64(np.inf)))
    tp = 0
    fp = 0
    i = n - 1
    while i >= 0:
        t = float(ordered[i])
        while i >= 0 and ordered[i] == t:
            if y[i] == 1:
                tp += 1
            else:
                fp += 1
            i -= 1
        acc = (tp + (n_neg - fp)) / n
        if acc > best_acc:
            best_acc = acc
            best_t = t
    return {"threshold": best_t, "accuracy": float(best_acc)}


def kfold_verification(scores, labels, folds, n_folds=10):
    """Accuracy 10 fold: nguong chon tren 9 fold, do tren fold con lai."""
    scores = _as_float(scores)
    labels = _as_label(labels)
    folds = _need_np().asarray(folds, dtype=np.int32)
    if not (scores.shape == labels.shape == folds.shape):
        raise ValueError("scores, labels, folds khac do dai")
    rows = []
    for fold in range(int(n_folds)):
        test = folds == fold
        train = ~test
        if not np.any(test) or not np.any(train):
            raise ValueError("fold %d trong" % fold)
        chosen = best_accuracy_threshold(scores[train], labels[train])
        row = rates_at_threshold(scores[test], labels[test], chosen["threshold"])
        row["fold"] = fold
        row["threshold"] = chosen["threshold"]
        row["train_accuracy"] = chosen["accuracy"]
        rows.append(row)
    acc = np.array([row["accuracy"] for row in rows], dtype=np.float64)
    return _summarize_folds(acc, rows)


def _summarize_folds(acc, rows):
    acc = _need_np().asarray(acc, dtype=np.float64)
    std_sample = float(acc.std(ddof=1)) if acc.size > 1 else 0.0
    std_pop = float(acc.std(ddof=0))
    return {
        "mean": float(acc.mean()) if acc.size else float("nan"),
        "std_sample": std_sample,
        "std_population": std_pop,
        "se_mean": float(std_sample / np.sqrt(acc.size)) if acc.size else float("nan"),
        "folds": rows,
    }


def project_threshold(impostor_scores, far_target=0.0, margin=0.03, floor=0.363):
    """Cung cong thuc yolohome.face.evaluate.pick_threshold.

    Nguong nho nhat de FAR tren cac diem nay <= far_target, cong margin,
    khong thap hon floor, lam tron 3 chu so thap phan.
    """
    strangers = np.sort(_as_float(impostor_scores))
    if strangers.size == 0:
        return None
    allowed = int(np.floor(float(far_target) * strangers.size))
    if allowed >= strangers.size:
        base = 0.0
    else:
        base = float(strangers[strangers.size - 1 - allowed]) + 1e-6
    return round(float(max(base + float(margin), float(floor))), 3)


def kfold_project_threshold(scores, labels, folds, n_folds=10, far_target=0.0,
                            margin=0.03, floor=0.363):
    """Moi fold: chon nguong bang project_threshold tren nguoi la cua 9 fold kia."""
    scores = _as_float(scores)
    labels = _as_label(labels)
    folds = _need_np().asarray(folds, dtype=np.int32)
    rows = []
    for fold in range(int(n_folds)):
        test = folds == fold
        train = ~test
        impostors = scores[train & (labels == 0)]
        threshold = project_threshold(impostors, far_target, margin, floor)
        if threshold is None:
            raise ValueError("fold %d khong co nguoi la de chon nguong" % fold)
        row = rates_at_threshold(scores[test], labels[test], threshold)
        row["fold"] = fold
        row["threshold"] = threshold
        rows.append(row)
    acc = np.array([row["accuracy"] for row in rows], dtype=np.float64)
    far = np.array([row["far"] for row in rows], dtype=np.float64)
    frr = np.array([row["frr"] for row in rows], dtype=np.float64)
    out = _summarize_folds(acc, rows)
    out["far_mean"] = float(far.mean())
    out["far_std_sample"] = float(far.std(ddof=1)) if far.size > 1 else 0.0
    out["frr_mean"] = float(frr.mean())
    out["frr_std_sample"] = float(frr.std(ddof=1)) if frr.size > 1 else 0.0
    return out


def distribution(scores):
    """Tom tat phan bo diem cosine."""
    scores = _as_float(scores).reshape(-1)
    if scores.size == 0:
        return {"n": 0}
    percentiles = (0, 1, 5, 25, 50, 75, 95, 99, 99.9, 100)
    values = np.percentile(scores, percentiles)
    return {
        "n": int(scores.size),
        "mean": float(scores.mean()),
        "std_sample": float(scores.std(ddof=1)) if scores.size > 1 else 0.0,
        "min": float(scores.min()),
        "max": float(scores.max()),
        "percentiles": {str(p): float(v) for p, v in zip(percentiles, values)},
    }


def binomial_at_least(p, votes, window):
    """P(X >= votes) voi X ~ Binomial(window, p). Uoc luong ly thuyet, khung doc lap."""
    from math import comb

    votes = int(votes)
    window = int(window)
    p = float(p)
    if window < 0 or votes < 0:
        raise ValueError("votes va window phai khong am")
    if votes > window:
        return 0.0
    if p <= 0.0:
        return 1.0 if votes == 0 else 0.0
    if p >= 1.0:
        return 1.0
    total = 0.0
    for k in range(votes, window + 1):
        total += comb(window, k) * (p ** k) * ((1.0 - p) ** (window - k))
    return float(total)


def image_relpath(name, number):
    """Ten file LFW: Name/Name_0001.jpg. So trong pairs.txt la so tren ten file."""
    number = int(number)
    if number < 1:
        raise ValueError("so anh phai bat dau tu 1")
    return "%s/%s_%04d.jpg" % (name, name, number)


def parse_pairs(text):
    """Doc pairs.txt (View 2): dong dau '10 300', moi fold 300 cap that roi 300 cap gia.

    Tra ve list dict: fold, path1, path2, label (1 that, 0 gia).
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("pairs.txt rong")
    header = lines[0].split()
    if len(header) != 2:
        raise ValueError("dong dau pairs.txt phai la so fold va so cap")
    n_folds = int(header[0])
    per_class = int(header[1])
    if n_folds < 1 or per_class < 1:
        raise ValueError("header pairs.txt khong hop le")
    body = lines[1:]
    expected = n_folds * per_class * 2
    if len(body) != expected:
        raise ValueError("pairs.txt co %d dong cap, mong doi %d" % (len(body), expected))
    pairs = []
    row = 0
    for fold in range(n_folds):
        for _ in range(per_class):
            parts = body[row].split()
            row += 1
            if len(parts) != 3:
                raise ValueError("fold %d cap that sai o dong %d: %r" % (fold, row, parts))
            name, a, b = parts
            pairs.append({
                "fold": fold,
                "path1": image_relpath(name, a),
                "path2": image_relpath(name, b),
                "label": 1,
            })
        for _ in range(per_class):
            parts = body[row].split()
            row += 1
            if len(parts) != 4:
                raise ValueError("fold %d cap gia sai o dong %d: %r" % (fold, row, parts))
            name1, a, name2, b = parts
            pairs.append({
                "fold": fold,
                "path1": image_relpath(name1, a),
                "path2": image_relpath(name2, b),
                "label": 0,
            })
    return pairs


def pack_metrics(scores, labels, folds, n_folds=10):
    """Bo chi so day du cho mot tap cap (da gan diem, ke ca diem loi phat hien)."""
    scores = _as_float(scores)
    labels = _as_label(labels)
    folds = _need_np().asarray(folds, dtype=np.int32)
    kfold = kfold_verification(scores, labels, folds, n_folds=n_folds)
    eer = equal_error_rate(scores, labels)
    auc = roc_auc(scores, labels)
    check = auc_mann_whitney(scores, labels)
    tar_1 = tar_at_far_cap(scores, labels, 0.01)
    tar_01 = tar_at_far_cap(scores, labels, 0.001)
    return {
        "n": int(scores.size),
        "n_genuine": int((labels == 1).sum()),
        "n_impostor": int((labels == 0).sum()),
        "kfold_accuracy": kfold,
        "roc_auc": auc,
        "roc_auc_mann_whitney": check,
        "eer": eer,
        "tar_at_far_0.01": tar_1,
        "tar_at_far_0.001": tar_01,
    }
