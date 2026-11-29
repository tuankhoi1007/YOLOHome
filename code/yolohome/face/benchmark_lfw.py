# -*- coding: utf-8 -*-
"""Danh gia pipeline YuNet + SFace tren LFW (View 2, 6000 cap, 10 fold).

Chay tu thu muc code/:

    python -m yolohome.face.benchmark_lfw

Khong ghi threshold.json, khong sua .env, khong sua gallery.
Anh LFW tai vao code/data/lfw/ (gitignore). Ket qua nam o yolohome/face/eval_lfw/.

Pipeline giong luc mo cua (unlock.py): YuNet, dung mot mat, alignCrop, SFace,
roi tich vo huong sau engine.unit. Anh goc LFW 250x250, chua funnel, de YuNet tu tim mat.
"""

import argparse
import hashlib
import json
import os
import platform
import sys
import tarfile
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from yolohome.face import lfw_metrics
from yolohome.face.lfw_metrics import FAIL_SCORE

# lfw.tgz va pairs.txt: ban goc UMass, ban sao figshare ma scikit-learn dung.
# SHA-256 trung sklearn.datasets._lfw (RemoteFileMetadata).
ARCHIVE_NAME = "lfw.tgz"
ARCHIVE_SHA256 = "055f7d9c632d7370e6fb4afc7468d40f970c34a80d4c6f50ffec63f5a8d536c0"
ARCHIVE_URLS = (
    "https://ndownloader.figshare.com/files/5976018",
    "http://vis-www.cs.umass.edu/lfw/lfw.tgz",
)
PAIRS_NAME = "pairs.txt"
PAIRS_SHA256 = "ea42330c62c92989f9d7c03237ed5d591365e89b3e649747777b70e692dc1592"
PAIRS_URLS = (
    "https://ndownloader.figshare.com/files/5976006",
    "http://vis-www.cs.umass.edu/lfw/pairs.txt",
)
PIPELINE_ID = "yunet-sface-one-face-unit-dot-v1"
MARGIN = 0.03


def _prepare_config_env():
    """config.py bat buoc AIO_USERNAME luc import. Benchmark khong noi Adafruit."""
    root = Path(__file__).resolve().parents[2]
    env_path = root / ".env"
    if env_path.is_file():
        try:
            from dotenv import load_dotenv

            load_dotenv(env_path)
        except ImportError:
            for raw in env_path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    os.environ.setdefault("AIO_USERNAME", "local")
    os.environ.setdefault("AIO_KEY", "local")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(urls, dest, checksum):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and sha256_file(dest) == checksum:
        print("Da co", dest.name)
        return
    if dest.is_file():
        dest.unlink()
    last = None
    for url in urls:
        tmp = dest.with_suffix(dest.suffix + ".part")
        try:
            print("Dang tai", dest.name, "tu", url)
            request = urllib.request.Request(url, headers={"User-Agent": "YOLOHome-lfw-benchmark"})
            with urllib.request.urlopen(request, timeout=180) as response, open(tmp, "wb") as handle:
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    handle.write(chunk)
            got = sha256_file(tmp)
            if got != checksum:
                raise RuntimeError("SHA-256 lech: " + got)
            tmp.replace(dest)
            print("Khop SHA-256", dest.name)
            return
        except Exception as exc:
            last = exc
            print("Tai loi:", exc)
            if tmp.exists():
                tmp.unlink()
    raise RuntimeError("Khong tai duoc %s: %s" % (dest.name, last))


def ensure_dataset(cache):
    archive = cache / ARCHIVE_NAME
    pairs = cache / PAIRS_NAME
    download(ARCHIVE_URLS, archive, ARCHIVE_SHA256)
    download(PAIRS_URLS, pairs, PAIRS_SHA256)
    image_root = cache / "lfw"
    marker = image_root / "George_W_Bush" / "George_W_Bush_0001.jpg"
    if not marker.is_file():
        print("Giai nen", archive.name)
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(cache, filter="data")
    if not marker.is_file():
        raise RuntimeError("Khong thay anh LFW sau khi giai nen: " + str(marker))
    return image_root, pairs


def embed_bgr(face_engine, image):
    """Cung nhanh diem so cua unlock.py: dung 1 mat -> alignCrop -> embed_aligned.

    Anh 112x112 di theo embed_image (coi nhu da can). LFW goc khong vao nhanh nay.
    """
    if image is None:
        return None, "unreadable", -1
    if image.shape[:2] == (112, 112):
        return face_engine.embed_aligned(image), "aligned112", 1
    faces = face_engine.detect(image)
    count = int(len(faces))
    if count != 1:
        return None, ("no_face" if count == 0 else "multi_face"), count
    return face_engine.embed_aligned(face_engine.align(image, faces[0])), "ok", count


def _empty_cache():
    return {
        "paths": [],
        "vectors": [],
        "status": [],
        "n_faces": [],
        "height": [],
        "width": [],
    }


def load_cache(path, manifest_path, manifest):
    if not path.is_file() or not manifest_path.is_file():
        return {}
    try:
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if saved != manifest:
        print("Cache embedding khong cung mo hinh / phien ban OpenCV, tinh lai")
        return {}
    import numpy as np

    with np.load(path, allow_pickle=False) as data:
        paths = [str(rel) for rel in data["paths"].tolist()]
        vectors = np.array(data["vectors"], dtype=np.float32, copy=True)
        status = [str(item) for item in data["status"].tolist()]
        n_faces = [int(item) for item in data["n_faces"].tolist()]
        height = [int(item) for item in data["height"].tolist()]
        width = [int(item) for item in data["width"].tolist()]
    found = {}
    for index, rel in enumerate(paths):
        found[rel] = {
            "vector": vectors[index],
            "status": status[index],
            "n_faces": n_faces[index],
            "height": height[index],
            "width": width[index],
        }
    return found


def save_cache(path, manifest_path, manifest, rows):
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    order = sorted(rows)
    vectors = np.stack([rows[rel]["vector"] for rel in order]).astype(np.float32)
    np.savez_compressed(
        path,
        paths=np.array(order),
        vectors=vectors,
        status=np.array([rows[rel]["status"] for rel in order]),
        n_faces=np.array([rows[rel]["n_faces"] for rel in order], dtype=np.int16),
        height=np.array([rows[rel]["height"] for rel in order], dtype=np.int16),
        width=np.array([rows[rel]["width"] for rel in order], dtype=np.int16),
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def embed_all(face_engine, image_root, rel_paths, cache_path, manifest_path, manifest, recompute):
    import cv2
    import numpy as np

    rows = {} if recompute else load_cache(cache_path, manifest_path, manifest)
    missing = [rel for rel in rel_paths if rel not in rows]
    print("Anh trong protocol:", len(rel_paths), "- tinh moi:", len(missing))
    started = time.perf_counter()
    zero = np.zeros(128, dtype=np.float32)
    for done, rel in enumerate(missing, 1):
        path = image_root / rel
        if not path.is_file():
            raise RuntimeError("Thieu anh trong bo LFW: " + rel)
        image = cv2.imread(str(path))
        height = -1 if image is None else int(image.shape[0])
        width = -1 if image is None else int(image.shape[1])
        vector, status, n_faces = embed_bgr(face_engine, image)
        rows[rel] = {
            "vector": zero if vector is None else np.asarray(vector, dtype=np.float32),
            "status": status,
            "n_faces": int(n_faces),
            "height": height,
            "width": width,
        }
        if done % 250 == 0 or done == len(missing):
            elapsed = time.perf_counter() - started
            print("  %d/%d anh, %.1f ms/anh" % (done, len(missing), 1000.0 * elapsed / done))
    if missing or not cache_path.is_file():
        save_cache(cache_path, manifest_path, manifest, rows)
    elapsed = time.perf_counter() - started
    return rows, elapsed, len(missing)


def score_pairs(pairs, rows, unit):
    import numpy as np

    scores = np.empty(len(pairs), dtype=np.float64)
    labels = np.empty(len(pairs), dtype=np.int32)
    folds = np.empty(len(pairs), dtype=np.int32)
    detected = np.zeros(len(pairs), dtype=bool)
    max_gap = 0.0
    compared = 0
    for index, pair in enumerate(pairs):
        labels[index] = pair["label"]
        folds[index] = pair["fold"]
        left = rows[pair["path1"]]
        right = rows[pair["path2"]]
        if left["status"] != "ok" or right["status"] != "ok":
            scores[index] = FAIL_SCORE
            continue
        raw_left = left["vector"]
        raw_right = right["vector"]
        cooked = float(unit(raw_left) @ unit(raw_right))
        raw = float(np.asarray(raw_left, dtype=np.float32) @ np.asarray(raw_right, dtype=np.float32))
        max_gap = max(max_gap, abs(cooked - raw))
        scores[index] = cooked
        detected[index] = True
        compared += 1
    return scores, labels, folds, detected, {"compared": compared, "max_abs_renorm": max_gap}


def cosine_match_check(face_engine, rows):
    """So mot cap voi cv2.FaceRecognizerSF.match (cosine) neu API con do."""
    import cv2

    ok = [row["vector"] for row in rows.values() if row["status"] == "ok"]
    if len(ok) < 2:
        return None
    flag = getattr(cv2, "FaceRecognizerSF_FR_COSINE", None)
    if flag is None:
        flag = getattr(cv2.FaceRecognizerSF, "FR_COSINE", None)
    if flag is None or not hasattr(face_engine.recognizer, "match"):
        return None
    try:
        official = float(face_engine.recognizer.match(ok[0], ok[1], flag))
    except Exception as exc:
        return {"error": str(exc)}
    from yolohome.face.engine import unit

    ours = float(unit(ok[0]) @ unit(ok[1]))
    return {"opencv_match": official, "engine_unit_dot": ours, "abs_diff": abs(official - ours)}


def _operating(scores, labels, thresholds):
    return {
        ("%.3f" % threshold): lfw_metrics.rates_at_threshold(scores, labels, threshold)
        for threshold in thresholds
    }


def _check_auc(metrics, name):
    auc = metrics["roc_auc"]
    other = metrics["roc_auc_mann_whitney"]
    if abs(auc - other) > 1e-6:
        raise RuntimeError("AUC lech nhau tren %s: %.8f vs %.8f" % (name, auc, other))


def build_result(pairs, rows, scores, labels, folds, detected, score_meta, elapsed, embedded, timings):
    import numpy as np

    from yolohome import config
    from yolohome.face import engine

    protocol_scores = np.array(scores, copy=True)
    protocol_scores[~detected] = FAIL_SCORE
    protocol = lfw_metrics.pack_metrics(protocol_scores, labels, folds, n_folds=10)
    _check_auc(protocol, "protocol")
    kept = detected
    if not np.any(kept):
        raise RuntimeError("Khong co cap nao du mat de tinh diem")
    detected_metrics = lfw_metrics.pack_metrics(scores[kept], labels[kept], folds[kept], n_folds=10)
    _check_auc(detected_metrics, "detected")

    genuine = scores[kept & (labels == 1)]
    impostor = scores[kept & (labels == 0)]
    rule_threshold = lfw_metrics.project_threshold(
        impostor, far_target=0.0, margin=MARGIN, floor=engine.SFACE_LFW_THRESHOLD)
    compare_thresholds = [engine.SFACE_LFW_THRESHOLD, engine.DEFAULT_THRESHOLD]
    if rule_threshold is not None and all(
            abs(float(rule_threshold) - float(item)) > 1e-6 for item in compare_thresholds):
        compare_thresholds.append(float(rule_threshold))
    protocol["operating"] = _operating(protocol_scores, labels, compare_thresholds)
    detected_metrics["operating"] = _operating(scores[kept], labels[kept], compare_thresholds)
    rule_folds = lfw_metrics.kfold_project_threshold(
        scores[kept], labels[kept], folds[kept], n_folds=10,
        far_target=0.0, margin=MARGIN, floor=engine.SFACE_LFW_THRESHOLD)
    rule_detected = lfw_metrics.rates_at_threshold(scores[kept], labels[kept], rule_threshold)
    rule_protocol = lfw_metrics.rates_at_threshold(protocol_scores, labels, rule_threshold)

    image_status = Counter(row["status"] for row in rows.values())
    shapes = Counter("%dx%d" % (row["height"], row["width"]) for row in rows.values() if row["height"] > 0)
    pair_failures = Counter()
    failed_genuine = failed_impostor = 0
    for pair, ok in zip(pairs, detected.tolist()):
        if ok:
            continue
        if pair["label"] == 1:
            failed_genuine += 1
        else:
            failed_impostor += 1
        left = rows[pair["path1"]]["status"]
        right = rows[pair["path2"]]["status"]
        pair_failures["%s + %s" % (left, right)] += 1

    def voting(rates):
        far = float(rates["far"])
        frr = float(rates["frr"])
        tar = float(rates["tar"])
        return {
            "frame_far": far,
            "frame_frr": frr,
            "frame_tar": tar,
            "effective_far": lfw_metrics.binomial_at_least(far, config.FACE_VOTES, config.FACE_WINDOW),
            "effective_tar": lfw_metrics.binomial_at_least(tar, config.FACE_VOTES, config.FACE_WINDOW),
            "effective_frr": 1.0 - lfw_metrics.binomial_at_least(tar, config.FACE_VOTES, config.FACE_WINDOW),
        }

    vote_source = {
        "%.3f" % threshold: detected_metrics["operating"]["%.3f" % threshold]
        for threshold in compare_thresholds
    }
    vote_source["rule"] = rule_detected
    return {
        "protocol": _public_metrics(protocol),
        "detected": _public_metrics(detected_metrics),
        "distributions": {
            "genuine": lfw_metrics.distribution(genuine),
            "impostor": lfw_metrics.distribution(impostor),
        },
        "overlap": {
            "genuine_below_max_impostor": int(np.sum(genuine <= float(np.max(impostor)))) if impostor.size else 0,
            "impostor_above_min_genuine": int(np.sum(impostor >= float(np.min(genuine)))) if genuine.size else 0,
        },
        "rule": {
            "threshold": rule_threshold,
            "margin": MARGIN,
            "floor": engine.SFACE_LFW_THRESHOLD,
            "far_target": 0.0,
            "in_sample_detected": rule_detected,
            "in_sample_protocol": rule_protocol,
            "kfold": _public_kfold_rule(rule_folds),
        },
        "voting": {
            "window": int(config.FACE_WINDOW),
            "votes": int(config.FACE_VOTES),
            "assumption": "binomial_independent_frames_one_identity_detected_pairs_only",
            "at": {name: voting(rates) for name, rates in vote_source.items()},
        },
        "detection": {
            "images": dict(image_status),
            "unique_images": len(rows),
            "pairs": int(len(pairs)),
            "pairs_detected": int(detected.sum()),
            "pairs_failed": int((~detected).sum()),
            "pairs_failed_genuine": failed_genuine,
            "pairs_failed_impostor": failed_impostor,
            "pair_failure_combinations": dict(pair_failures),
            "shapes": dict(shapes),
        },
        "timing": {
            "embed_seconds": elapsed,
            "images_computed": embedded,
            "ms_per_computed_image": (1000.0 * elapsed / embedded) if embedded else 0.0,
        },
        "similarity_qa": score_meta,
        "curves": {
            "protocol_scores": protocol_scores,
            "scores": scores,
            "labels": labels,
            "detected": detected,
        },
        "timings_note": timings,
    }


def _strip_folds(kfold):
    """Giu fold gon cho JSON: bo bot truong trung lap qua dai khong can."""
    folds = []
    for row in kfold["folds"]:
        folds.append({
            "fold": row["fold"],
            "threshold": row["threshold"],
            "accuracy": row["accuracy"],
            "far": row["far"],
            "frr": row["frr"],
            "tar": row["tar"],
            "n": row["n"],
            "tp": row["tp"],
            "tn": row["tn"],
            "fp": row["fp"],
            "fn": row["fn"],
            "train_accuracy": row.get("train_accuracy"),
        })
    return {
        "mean": kfold["mean"],
        "std_sample": kfold["std_sample"],
        "std_population": kfold["std_population"],
        "se_mean": kfold["se_mean"],
        "folds": folds,
    }


def _public_kfold_rule(kfold):
    out = _strip_folds(kfold)
    out["far_mean"] = kfold["far_mean"]
    out["far_std_sample"] = kfold["far_std_sample"]
    out["frr_mean"] = kfold["frr_mean"]
    out["frr_std_sample"] = kfold["frr_std_sample"]
    return out


def _public_metrics(metrics):
    eer = dict(metrics["eer"])
    return {
        "n": metrics["n"],
        "n_genuine": metrics["n_genuine"],
        "n_impostor": metrics["n_impostor"],
        "kfold_accuracy": _strip_folds(metrics["kfold_accuracy"]),
        "roc_auc": metrics["roc_auc"],
        "eer": eer,
        "tar_at_far_0.01": metrics["tar_at_far_0.01"],
        "tar_at_far_0.001": metrics["tar_at_far_0.001"],
        "operating": metrics["operating"],
    }


def _jsonable(value):
    import numpy as np

    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def comma(value, digits):
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if number != number:
        return "n/a"
    return ("%.*f" % (digits, number)).replace(".", ",")


def pct(value, digits=2):
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if number != number:
        return "n/a"
    return comma(100.0 * number, digits) + "%"


def pct_flex(value, digits=4):
    """Phan tram. 0 dung la 0%. So duong nho hon mot don vi o chu so cuoi thi ghi dang khoa hoc."""
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if number != number:
        return "n/a"
    if number == 0.0:
        return "0%"
    percent = number * 100.0
    if abs(percent) < 0.5 * (10 ** (-digits)):
        return ("%.2e%%" % percent).replace(".", ",").replace("e", "e")
    return pct(value, digits)


def rate_count(rate, count, total, digits=2):
    return "%s (%d/%d)" % (pct(rate, digits), int(count), int(total))


def _op(block, threshold):
    return block["operating"]["%.3f" % threshold]


def render_report(payload):
    protocol = payload["metrics"]["protocol"]
    detected = payload["metrics"]["detected"]
    rule = payload["metrics"]["rule"]
    voting = payload["metrics"]["voting"]
    detection = payload["metrics"]["detection"]
    dist = payload["metrics"]["distributions"]
    env = payload["environment"]
    method = payload["method"]
    data = payload["dataset"]
    t_rule = rule["threshold"]
    t_sface = method["sface_threshold"]
    t_door = method["default_threshold"]
    lines = []
    add = lines.append
    add("# Đánh giá YuNet + SFace trên LFW")
    add("")
    add("Ngày chạy: %s." % payload["run"]["started_utc"])
    add("")
    add("Bài này đo pipeline nhận diện **đang dùng để mở cửa**, trên giao thức xác minh LFW View 2. "
        "Benchmark không ghi `threshold.json`, không sửa `.env`, không dùng ảnh này làm mẫu đăng ký. "
        "Ngưỡng mặc định trong code lúc chạy là %s." % comma(t_door, 3))
    add("")
    add("## Phương pháp")
    add("")
    add("- Phát hiện: YuNet `%s`, `cv2.FaceDetectorYN` với ngưỡng điểm %.3f, NMS %.3f, top %d. "
        "Đúng tham số trong `FaceEngine`." % (
            method["detect_model"], method["score_threshold"], method["nms_threshold"], method["top_k"]))
    add("- Ảnh đưa vào detector là ảnh gốc, không resize, không cắt sẵn. Kích thước gặp trong protocol: %s." % (
        ", ".join("%s (%d)" % (name, count) for name, count in sorted(detection["shapes"].items()))))
    add("- Một ảnh chỉ có vector khi YuNet trả **đúng một** mặt, rồi `alignCrop` và `FaceRecognizerSF.feature`. "
        "Đây là nhánh tính điểm trong `unlock.py` (khung 0 mặt hoặc từ 2 mặt bị bỏ). "
        "`embed_image` cũng trả `None` trong các ca đó. Ảnh 112×112 mới đi tắt, coi như đã căn; LFW không dùng đường tắt.")
    add("- Lúc **đăng ký**, cửa còn loại mặt nhỏ hơn %g px hoặc ảnh mờ (Laplacian < %g). "
        "Lúc **quét mở cửa** không có hai chặn đó. Benchmark theo lúc quét." % (
            method["enroll_min_size"], method["enroll_min_sharp"]))
    add("- Vector 128 chiều chuẩn hóa L2 bằng `engine.unit`. Điểm cặp là tích vô hướng của hai vector đã chuẩn hóa, "
        "cùng phép `Gallery.scores` (cosine, 1 là trùng hướng). Không có mẫu trung bình: LFW là ảnh với ảnh, "
        "đúng kiểu ngưỡng 0,363 của OpenCV được ghi trong `engine.py`.")
    add("- Chênh lớn nhất giữa tích vô hướng trước và sau lần `unit` thứ hai trên các cặp đo được: %s. "
        "`FaceRecognizerSF.match` (cosine) lệch %s trên một cặp kiểm tra." % (
            comma(payload["metrics"]["similarity_qa"]["max_abs_renorm"], 8),
            _match_diff_text(payload["metrics"].get("match_check"))))
    add("- Mô hình: `%s` (SHA-256 `%s…`), `%s` (SHA-256 `%s…`)." % (
        method["detect_model"], method["detect_sha256"][:16],
        method["recog_model"], method["recog_sha256"][:16]))
    add("")
    add("## Môi trường")
    add("")
    add("| | |")
    add("| --- | --- |")
    add("| Python | %s |" % env["python"])
    add("| OpenCV | %s |" % env["opencv"])
    add("| NumPy | %s |" % env["numpy"])
    add("| Matplotlib | %s |" % env["matplotlib"])
    add("| Máy | %s, %d CPU |" % (env["platform"], env["cpu_count"]))
    timing = payload["metrics"]["timing"]
    if timing.get("ms_per_computed_image"):
        cached = " Số này đo lúc trích vector; lần ghi báo cáo dùng cache." if timing.get("from_cache") else ""
        add("| Thời gian trích vector | %s ms/ảnh trên %d ảnh.%s |" % (
            comma(timing["ms_per_computed_image"], 1), timing["images_computed"], cached))
    else:
        add("| Thời gian trích vector | không đo trong lần chạy này |")
    add("")
    add("## Dữ liệu")
    add("")
    add("Dùng **LFW gốc, chưa funnel** (`lfw.tgz`, không phải `lfw-funneled` và không phải ảnh đã cắt 112). "
        "Funnel là một bước căn thêm mà cửa không làm. Ảnh đầy đủ để YuNet tự tìm mặt, rồi SFace tự `alignCrop`.")
    add("")
    add("| | |")
    add("| --- | --- |")
    add("| Archive | `%s`, SHA-256 `%s` |" % (data["archive"], data["archive_sha256"]))
    add("| Protocol | `%s`, SHA-256 `%s` |" % (data["pairs"], data["pairs_sha256"]))
    add("| Nguồn | figshare (bản scikit-learn dùng), dự phòng `vis-www.cs.umass.edu` |")
    add("| Ảnh trong archive | %d |" % data["n_archive_images"])
    add("| Protocol | %d cặp, %d cùng người, %d khác người, %d fold × %d cặp |" % (
        data["n_pairs"], data["n_genuine"], data["n_impostor"], data["n_folds"], data["pairs_per_fold"]))
    add("| Ảnh khác nhau mà protocol đụng tới | %d |" % detection["unique_images"])
    add("")
    add("Số ảnh trong `pairs.txt` là số trên tên file (`Name/Name_0001.jpg`), không phải chỉ số 0.")
    add("")
    add("## Lỗi phát hiện")
    add("")
    add("Luật, đúng code cửa: không có đúng một mặt thì ảnh đó không có vector.")
    add("")
    add("Hai cách cộng vào chỉ số, cả hai đều tính từ cùng một lần chạy:")
    add("")
    add("1. **Tính là không khớp** (bảng protocol, đủ %d cặp). Cặp thiếu vector nhận điểm %.1f "
        "(ngoài đoạn cosine [-1, 1]). Mọi ngưỡng báo cáo đều lớn hơn điểm này nên cặp bị dự đoán là khác người. "
        "Cặp cùng người bị tính là từ chối nhầm. Cặp khác người bị tính là từ chối đúng, không làm tăng FAR." % (
            data["n_pairs"], FAIL_SCORE))
    add("2. **Bỏ khỏi mẫu** (bảng chỉ cặp có mặt). Đo chất lượng vector khi YuNet đã thấy đúng một mặt. "
        "Mẫu số không còn là 6000.")
    add("")
    add("| Trạng thái ảnh | Số ảnh trong protocol |")
    add("| --- | ---: |")
    labels_vi = {
        "ok": "Đúng một mặt",
        "no_face": "Không thấy mặt",
        "multi_face": "Từ hai mặt",
        "unreadable": "Không đọc được file",
        "missing": "Thiếu file",
        "aligned112": "Ảnh 112×112 (đi tắt)",
    }
    for key in ("ok", "no_face", "multi_face", "unreadable", "missing", "aligned112"):
        if detection["images"].get(key):
            add("| %s | %d |" % (labels_vi.get(key, key), detection["images"][key]))
    add("")
    add("| Cặp | Số |")
    add("| --- | ---: |")
    add("| Đủ mặt cả hai ảnh | %d |" % detection["pairs_detected"])
    add("| Lỗi phát hiện | %d |" % detection["pairs_failed"])
    add("| Trong đó cùng người | %d |" % detection["pairs_failed_genuine"])
    add("| Trong đó khác người | %d |" % detection["pairs_failed_impostor"])
    add("")
    if detection["pair_failure_combinations"]:
        add("Tổ hợp trạng thái hai ảnh trên các cặp lỗi:")
        add("")
        add("| Ảnh 1 + ảnh 2 | Số cặp |")
        add("| --- | ---: |")
        for name, count in sorted(detection["pair_failure_combinations"].items(), key=lambda item: -item[1]):
            add("| %s | %d |" % (_pair_status(name), count))
        add("")
        n_multi = detection["images"].get("multi_face", 0)
        n_none = detection["images"].get("no_face", 0)
        add("Phần lớn ảnh lỗi là từ hai mặt trở lên (%d ảnh). YuNet không thấy mặt chỉ %d ảnh. "
            "Cửa bỏ cả hai, nên cặp dính một ảnh như vậy không có điểm cosine." % (n_multi, n_none))
        add("")
    add("## Chỉ số")
    add("")
    add("Accuracy 10 fold: với mỗi fold, ngưỡng là ngưỡng **cao nhất** đạt accuracy tối đa trên 9 fold còn lại "
        "(dự đoán khớp khi cosine ≥ ngưỡng; hòa accuracy thì giữ ngưỡng cao hơn). Accuracy báo cáo là accuracy trên fold bị giấu. "
        "Trung bình ± độ lệch chuẩn **mẫu** (chia n−1) của 10 fold. Sai số chuẩn của trung bình = độ lệch chuẩn đó / √10.")
    add("")
    add("TAR tại FAR ≤ 1% và ≤ 0,1% là TAR lớn nhất của một ngưỡng thật trên chính tập đó sao cho FAR không vượt mức "
        "(không nội suy). EER là giao điểm nội suy FAR = FRR trên ROC. AUC là diện tích hình thang dưới ROC; "
        "đã đối chiếu thống kê Mann–Whitney, lệch dưới 1e-6.")
    add("")
    add("| Chỉ số | Đủ 6000 cặp, lỗi = không khớp | Chỉ cặp có đúng một mặt |")
    add("| --- | ---: | ---: |")
    add("| Số cặp (cùng / khác người) | %d (%d / %d) | %d (%d / %d) |" % (
        protocol["n"], protocol["n_genuine"], protocol["n_impostor"],
        detected["n"], detected["n_genuine"], detected["n_impostor"]))
    add("| Accuracy 10 fold | %s | %s |" % (
        _pm(protocol["kfold_accuracy"]), _pm(detected["kfold_accuracy"])))
    add("| Sai số chuẩn của trung bình | %s | %s |" % (
        pct(protocol["kfold_accuracy"]["se_mean"]), pct(detected["kfold_accuracy"]["se_mean"])))
    add("| ROC AUC | %s | %s |" % (comma(protocol["roc_auc"], 4), comma(detected["roc_auc"], 4)))
    add("| EER | %s | %s |" % (pct(protocol["eer"]["eer"], 3), pct(detected["eer"]["eer"], 3)))
    add("| TAR tại FAR ≤ 1%% | %s | %s |" % (_tar(protocol, "tar_at_far_0.01"), _tar(detected, "tar_at_far_0.01")))
    add("| TAR tại FAR ≤ 0,1%% | %s | %s |" % (_tar(protocol, "tar_at_far_0.001"), _tar(detected, "tar_at_far_0.001")))
    def _op_rows(label, threshold):
        add("| Accuracy tại %s | %s | %s |" % (
            label, _acc(_op(protocol, threshold)), _acc(_op(detected, threshold))))
        add("| FAR tại %s | %s | %s |" % (
            label, _far(_op(protocol, threshold)), _far(_op(detected, threshold))))
        add("| FRR tại %s | %s | %s |" % (
            label, _frr(_op(protocol, threshold)), _frr(_op(detected, threshold))))

    _op_rows("%s (sàn SFace)" % comma(t_sface, 3), t_sface)
    _op_rows("%s (mặc định cửa)" % comma(t_door, 3), t_door)
    if abs(float(t_door) - float(t_rule)) > 1e-6 and abs(float(t_sface) - float(t_rule)) > 1e-6:
        _op_rows("%s (LFW đề xuất, tham khảo)" % comma(t_rule, 3), t_rule)
    add("")
    add("FAR là tỉ lệ cặp khác người bị nhận (người lạ được chấp nhận). FRR là tỉ lệ cặp cùng người bị từ chối.")
    add("")
    add("### Từng fold, luật lỗi = không khớp")
    add("")
    add("| Fold | Ngưỡng chọn trên 9 fold kia | Accuracy fold kiểm | Đúng / tổng |")
    add("| ---: | ---: | ---: | ---: |")
    for row in protocol["kfold_accuracy"]["folds"]:
        add("| %d | %s | %s | %d/%d |" % (
            row["fold"], comma(row["threshold"], 4), pct(row["accuracy"]), row["tp"] + row["tn"], row["n"]))
    add("")
    add("### Từng fold, chỉ cặp có mặt")
    add("")
    add("| Fold | Ngưỡng | Accuracy | Đúng / tổng |")
    add("| ---: | ---: | ---: | ---: |")
    for row in detected["kfold_accuracy"]["folds"]:
        add("| %d | %s | %s | %d/%d |" % (
            row["fold"], comma(row["threshold"], 4), pct(row["accuracy"]), row["tp"] + row["tn"], row["n"]))
    add("")
    add("## Phân bố độ giống")
    add("")
    add("Chỉ cặp cả hai ảnh có đúng một mặt. Mỗi cặp một điểm cosine. Histogram là `similarity_hist.png`.")
    add("")
    add("| | Cùng người | Khác người |")
    add("| --- | ---: | ---: |")
    add("| n | %d | %d |" % (dist["genuine"]["n"], dist["impostor"]["n"]))
    add("| Trung bình | %s | %s |" % (comma(dist["genuine"]["mean"], 4), comma(dist["impostor"]["mean"], 4)))
    add("| Độ lệch chuẩn mẫu | %s | %s |" % (
        comma(dist["genuine"]["std_sample"], 4), comma(dist["impostor"]["std_sample"], 4)))
    for label, key in (("Min", "0"), ("Phân vị 1%", "1"), ("5%", "5"), ("25%", "25"),
                       ("Trung vị", "50"), ("75%", "75"), ("95%", "95"), ("99%", "99"),
                       ("99,9%", "99.9"), ("Max", "100")):
        add("| %s | %s | %s |" % (
            label, comma(dist["genuine"]["percentiles"][key], 4), comma(dist["impostor"]["percentiles"][key], 4)))
    add("")
    overlap = payload["metrics"]["overlap"]
    add("Cặp cùng người có điểm ≤ điểm người lạ cao nhất: %d. "
        "Cặp khác người có điểm ≥ điểm người quen thấp nhất: %d." % (
            overlap["genuine_below_max_impostor"], overlap["impostor_above_min_genuine"]))
    add("")
    add("## %s (mặc định cửa) và %s (SFace)" % (comma(t_door, 3), comma(t_sface, 3)))
    add("")
    for paragraph in _door_paragraphs(payload):
        add(paragraph)
        add("")
    add("## Luật 5/7 — ước lượng lý thuyết")
    add("")
    add("Cửa không mở vì một khung. Trong %d khung gần nhất phải có ít nhất %d khung khớp **cùng một** người, "
        "điểm ≥ ngưỡng (`Decider`, `FACE_VOTES` / `FACE_WINDOW`). Khung không có đúng một mặt không được bỏ phiếu." % (
            voting["window"], voting["votes"]))
    add("")
    add("Số dưới đây **không** đo trên video LFW. LFW không có chuỗi khung. Đây là mô hình nhị thức: mỗi khung độc lập, "
        "một danh tính đã đăng ký, xác suất một khung vượt ngưỡng bằng FAR (người lạ) hoặc TAR (người quen) của **cặp đã có mặt** "
        "ở bảng trên. Công thức:")
    add("")
    add("P(X ≥ %d) = Σ_{k=%d}^{%d} C(%d, k) p^k (1 − p)^{%d − k}, X ~ Binomial(%d, p)." % (
        voting["votes"], voting["votes"], voting["window"], voting["window"], voting["window"], voting["window"]))
    add("")
    add("Khung thật thường tương quan (cùng người, cùng ánh sáng), nên đuôi FAR thực có thể cao hơn ước lượng độc lập này. "
        "Không có hệ số tương quan đo được trong lần chạy này, nên không báo một số đã chỉnh tương quan.")
    add("")
    add("| Ngưỡng | p = FAR ảnh | FAR hiệu dụng 5/7 | p = TAR ảnh | FRR hiệu dụng 5/7 |")
    add("| --- | ---: | ---: | ---: | ---: |")
    vote_rows = [
        ("%s (sàn SFace)" % comma(t_sface, 3), voting["at"]["%.3f" % t_sface]),
    ]
    if abs(float(t_door) - float(t_rule)) > 1e-6:
        vote_rows.append(("%s (LFW đề xuất, tham khảo)" % comma(t_rule, 3), voting["at"]["rule"]))
    vote_rows.append(("%s (mặc định cửa)" % comma(t_door, 3), voting["at"]["%.3f" % t_door]))
    seen = set()
    for label, row in vote_rows:
        marker = (row["frame_far"], row["frame_tar"])
        add("| %s | %s | %s | %s | %s |" % (
            label, pct_flex(row["frame_far"], 3), pct_flex(row["effective_far"], 4),
            pct(row["frame_tar"], 2), pct_flex(row["effective_frr"], 3)))
        seen.add(marker)
    add("")
    if abs(float(t_door) - float(t_rule)) < 1e-6:
        add("## Ngưỡng cửa")
    else:
        add("## Ngưỡng LFW đề xuất (tham khảo)")
    add("")
    for paragraph in _recommendation_paragraphs(payload):
        add(paragraph)
        add("")
    add("### Kiểm chéo luật đó")
    add("")
    add("Mỗi fold chọn ngưỡng chỉ từ người lạ của 9 fold kia, rồi đo fold còn lại. "
        "FAR trên cả tập ở ngưỡng %s bằng 0 vì cách đặt ngưỡng, không dùng làm bằng chứng tổng quát. "
        "Bảng này mới là FAR/FRR khi ngưỡng không được nhìn fold kiểm." % comma(t_rule, 3))
    add("")
    add("Trung bình 10 fold: accuracy %s, FAR %s ± %s, FRR %s ± %s." % (
        _pm(rule["kfold"]),
        pct(rule["kfold"]["far_mean"], 3), pct(rule["kfold"]["far_std_sample"], 3),
        pct(rule["kfold"]["frr_mean"], 2), pct(rule["kfold"]["frr_std_sample"], 2)))
    add("")
    add("| Fold | Ngưỡng | Accuracy | FAR | FRR |")
    add("| ---: | ---: | ---: | ---: | ---: |")
    for row in rule["kfold"]["folds"]:
        add("| %d | %s | %s | %s | %s |" % (
            row["fold"], comma(row["threshold"], 3), pct(row["accuracy"]),
            rate_count(row["far"], row["fp"], row["fp"] + row["tn"], 2),
            rate_count(row["frr"], row["fn"], row["fn"] + row["tp"], 2)))
    add("")
    add("## Hạn chế")
    add("")
    add("- LFW là ảnh chân dung công khai, gần như một mặt lớn giữa khung, không phải webcam hành lang. "
        "Người lạ cùng camera, cùng ngày, có thể sát hơn phân bố ở đây.")
    add("- Cửa so khung với **mẫu trung bình** (và mẫu kính nếu có), không so ảnh với ảnh. Benchmark này cố ý là ảnh với ảnh, "
        "vì đó là giao thức LFW và là cách ngưỡng 0,363 được định nghĩa.")
    add("- Cặp LFW dùng lại ảnh, nên 10 fold không phải 10 mẫu độc lập hoàn toàn. Độ lệch chuẩn vẫn là độ lệch của 10 fold đúng giao thức, "
        "không phải sai số của một thí nghiệm ảnh mới hoàn toàn.")
    add("- Ước lượng 5/7 giả định khung độc lập và một danh tính. Nhiều người trong nhà làm FAR định danh cao hơn FAR xác minh một-một, "
        "vì kẻ lạ chỉ cần sát một mẫu. Lần chạy này không có gallery nhiều người.")
    add("- Benchmark không ghi `.env` và không ghi `threshold.json`. "
        "Hằng số cửa lúc chạy là `DEFAULT_THRESHOLD` = %s và sàn `SFACE_LFW_THRESHOLD` = %s. "
        "Nếu có biến môi trường hoặc file, cửa dùng số đó, không dùng hằng số. "
        "Luật mở cửa vẫn là 5 khung khớp trong 7 khung." % (
            comma(t_door, 3), comma(t_sface, 3)))
    add("")
    add("Biểu đồ: `roc.png` (ROC đủ cặp và chỉ cặp có mặt), `similarity_hist.png`. "
        "Số máy đọc được nằm ở `lfw_metrics.json`.")
    add("")
    return "\n".join(lines)


def _status_vi(code):
    return {
        "ok": "đủ mặt",
        "no_face": "không thấy mặt",
        "multi_face": "từ hai mặt",
        "unreadable": "không đọc được",
        "missing": "thiếu file",
        "aligned112": "ảnh 112×112",
    }.get(code, code)


def _pair_status(name):
    parts = [part.strip() for part in name.split("+")]
    return " + ".join(_status_vi(part) for part in parts)


def _match_diff_text(check):
    if not check or "abs_diff" not in check:
        return "không đo được"
    return comma(check["abs_diff"], 8)


def _pm(kfold):
    return "%s ± %s" % (pct(kfold["mean"]), pct(kfold["std_sample"]))


def _acc(row):
    return rate_count(row["accuracy"], row["tp"] + row["tn"], row["n"])


def _far(row):
    return rate_count(row["far"], row["fp"], row["n_impostor"], 3)


def _frr(row):
    return rate_count(row["frr"], row["fn"], row["n_genuine"], 2)


def _tar(block, key):
    row = block[key]
    if not row:
        return "n/a"
    return "%s (ngưỡng %s, FAR thực %s)" % (
        pct(row["tar"], 2), comma(row["threshold"], 4), pct(row["far"], 3))


def _gap_sentence(gap, rates):
    if gap >= 0:
        return "0,363 cũng nằm trên điểm người lạ cao nhất %s điểm." % comma(gap, 3)
    return ("0,363 nằm dưới điểm người lạ cao nhất %s điểm, nên vẫn có cặp khác người vượt ngưỡng này (%s)."
            % (comma(-gap, 3), _far(rates)))


def _door_paragraphs(payload):
    method = payload["method"]
    detected = payload["metrics"]["detected"]
    dist = payload["metrics"]["distributions"]
    t_sface = method["sface_threshold"]
    t_door = method["default_threshold"]
    low = _op(detected, t_sface)
    high = _op(detected, t_door)
    max_imp = dist["impostor"]["max"]
    t_rule = payload["metrics"]["rule"]["threshold"]
    if abs(float(t_door) - float(t_rule)) < 1e-6:
        reference = ("Số này trùng ngưỡng LFW đề xuất: người lạ cao nhất cộng biên 0,03, "
                     "làm tròn 3 chữ số, không thấp hơn sàn 0,363. ")
    else:
        reference = ("Ngưỡng LFW đề xuất là %s (người lạ cao nhất %s + biên 0,03), chỉ để tham khảo, "
                     "không phải mặc định cửa. " % (comma(t_rule, 3), comma(max_imp, 4)))
    if float(t_door) < 0.59:
        webcam = ("Ghi chú trong `engine.py`: một người lạ cùng webcam đạt 0,59, cao hơn %s. "
                  "Con số 0,59 đó **không** phải số đo của lần chạy LFW này." % comma(t_door, 3))
    else:
        webcam = ("Mặc định này được giữ có chủ đích để ưu tiên FAR thấp: một người lạ cùng webcam đạt 0,59, "
                  "thấp hơn ngưỡng cửa nên bị từ chối. Nhận nhầm người lạ nguy hiểm hơn từ chối chủ nhà "
                  "(chủ nhà vẫn mở được bằng nút trên web). Con số 0,59 **không** phải số đo của lần chạy LFW này.")
    paragraphs = []
    paragraphs.append(
        "0,363 là ngưỡng cosine OpenCV công bố cho SFace trên LFW ảnh–ảnh, và là sàn `pick_threshold`. "
        "%s là ngưỡng cửa khi chưa có `FACE_THRESHOLD` và chưa có `threshold.json`. "
        "%s%s" % (comma(t_door, 3), reference, webcam)
    )
    paragraphs.append(
        "Trên cặp LFW đã có đúng một mặt, ngưỡng %s có accuracy %s, FAR %s, FRR %s. "
        "Ngưỡng %s có accuracy %s, FAR %s, FRR %s. "
        "Điểm người lạ cao nhất đo được là %s; điểm người quen thấp nhất là %s." % (
            comma(t_sface, 3), _acc(low), _far(low), _frr(low),
            comma(t_door, 3), _acc(high), _far(high), _frr(high),
            comma(max_imp, 4), comma(dist["genuine"]["min"], 4))
    )
    gap_low = t_sface - max_imp
    gap_high = t_door - max_imp
    if gap_high > 0 and low["far"] > high["far"]:
        paragraphs.append(
            "Nâng từ %s lên %s làm FAR giảm từ %s xuống %s và làm FRR tăng từ %s lên %s. "
            "Phần giảm FAR là phần an ninh mua được trên LFW; phần tăng FRR là phần tiện bị mất "
            "(chủ nhà bị từ chối ở nhiều khung hơn, trước cả luật 5/7). "
            "%s nằm cao hơn điểm người lạ LFW cao nhất %s điểm. %s" % (
                comma(t_sface, 3), comma(t_door, 3), _far(low), _far(high), _frr(low), _frr(high),
                comma(t_door, 3), comma(gap_high, 3), _gap_sentence(gap_low, low))
        )
    elif high["far"] == 0 and low["far"] == 0:
        paragraphs.append(
            "Cả hai ngưỡng đều có FAR = 0 trên cặp LFW đã có mặt. %s không chặn thêm người lạ nào trong tập này "
            "so với 0,363, nhưng FRR tăng từ %s lên %s. Biên của %s trên điểm người lạ cao nhất là %s điểm "
            "(0,363 còn cách %s điểm)." % (
                comma(t_door, 3), _frr(low), _frr(high), comma(t_door, 3),
                comma(gap_high, 3), comma(gap_low, 3))
        )
    elif high["far"] == 0 and low["far"] > 0:
        paragraphs.append(
            "0,363 còn để lọt %s cặp khác người. %s có FAR = 0 trên cùng các cặp đã có mặt, "
            "đổi lại FRR từ %s lên %s. Khoảng từ điểm người lạ cao nhất (%s) lên %s là %s điểm cosine." % (
                _far(low), comma(t_door, 3), _frr(low), _frr(high),
                comma(max_imp, 4), comma(t_door, 3), comma(gap_high, 3))
        )
    else:
        paragraphs.append(
            "Tại %s, FAR trên cặp đã có mặt vẫn là %s (điểm người lạ cao nhất %s). "
            "FRR tương ứng là %s, so với %s tại 0,363." % (
                comma(t_door, 3), _far(high), comma(max_imp, 4), _frr(high), _frr(low))
        )
    voting = payload["metrics"]["voting"]
    at_low = voting["at"]["%.3f" % t_sface]
    at_door = voting["at"]["%.3f" % t_door]
    at_rule = voting["at"]["rule"]
    t_rule = payload["metrics"]["rule"]["threshold"]
    bits = [
        "Ước lượng 5/7 ở mục sau, với khung độc lập và chỉ những khung đã có mặt: "
        "tại %s, FAR hiệu dụng là %s và FRR hiệu dụng là %s" % (
            comma(t_sface, 3),
            pct_flex(at_low["effective_far"], 4), pct_flex(at_low["effective_frr"], 3)),
    ]
    if abs(float(t_rule) - float(t_door)) > 1e-6:
        bits.append(
            "; tại %s (LFW đề xuất, tham khảo), FAR hiệu dụng là %s và FRR hiệu dụng là %s" % (
                comma(t_rule, 3),
                pct_flex(at_rule["effective_far"], 4), pct_flex(at_rule["effective_frr"], 3))
        )
    bits.append(
        "; tại %s (mặc định cửa), FAR hiệu dụng là %s và FRR hiệu dụng là %s" % (
            comma(t_door, 3),
            pct_flex(at_door["effective_far"], 4), pct_flex(at_door["effective_frr"], 3))
    )
    paragraphs.append("".join(bits) + ".")
    return paragraphs


def _recommendation_paragraphs(payload):
    rule = payload["metrics"]["rule"]
    detected = payload["metrics"]["detected"]
    dist = payload["metrics"]["distributions"]
    method = payload["method"]
    t_rule = float(rule["threshold"])
    t_door = float(method["default_threshold"])
    t_sface = float(method["sface_threshold"])
    max_imp = float(dist["impostor"]["max"])
    in_sample = rule["in_sample_detected"]
    held = rule["kfold"]
    high = _op(detected, t_door)
    paragraphs = []
    if abs(t_rule - t_door) < 1e-9:
        paragraphs.append("Ngưỡng cửa đang dùng: **%s**." % comma(t_rule, 3))
    else:
        paragraphs.append(
            "Ngưỡng LFW đề xuất (tham khảo, không phải mặc định cửa): **%s** "
            "(người lạ cao nhất %s + biên %s)." % (
                comma(t_rule, 3), comma(max_imp, 4), comma(MARGIN, 2))
        )
    base = max_imp + 1e-6
    lifted = base + MARGIN
    paragraphs.append(
        "Luật lấy từ `yolohome.face.evaluate.pick_threshold`, không bịa thêm một tiêu chí mới: "
        "FAR mục tiêu 0 trên điểm người lạ, cộng biên %s, không thấp hơn sàn SFace %s, làm tròn 3 chữ số thập phân. "
        "Điểm người lạ dùng ở đây là cosine của cặp LFW đã có đúng một mặt (khung mà cửa thực sự chấm điểm). "
        "Người lạ cao nhất là %s. Cộng 0,000001 được %s, cộng biên %s được %s, "
        "rồi lấy max với sàn %s và làm tròn 3 chữ số ra **%s**. "
        "Trên đúng các cặp đã dùng để đặt ngưỡng, FAR = %s và FRR = %s. "
        "FAR bằng 0 ở dòng này là hệ quả của công thức, vì ngưỡng nằm trên mọi người lạ của tập đó." % (
            comma(MARGIN, 2), comma(t_sface, 3), comma(max_imp, 6),
            comma(base, 6), comma(MARGIN, 2), comma(lifted, 6),
            comma(t_sface, 3), comma(t_rule, 3),
            rate_count(in_sample["far"], in_sample["fp"], in_sample["n_impostor"], 3),
            rate_count(in_sample["frr"], in_sample["fn"], in_sample["n_genuine"], 2))
    )
    paragraphs.append(
        "Khi mỗi fold tự chọn ngưỡng trên 9 fold kia, FAR trung bình trên fold giấu là %s và FRR trung bình là %s. "
        "Đó là ước lượng trong LFW của chính luật này, không còn FAR = 0 theo cách xây." % (
            pct(held["far_mean"], 3), pct(held["frr_mean"], 2))
    )
    if abs(t_rule - t_door) < 1e-9:
        paragraphs.append(
            "Ngưỡng mặc định của cửa (`DEFAULT_THRESHOLD`) là **%s**. "
            "Đó là mức luật hiệu chỉnh ở trên chọn trên LFW: người lạ cao nhất %s cộng biên %s, "
            "làm tròn 3 chữ số, không thấp hơn sàn %s. "
            "`FACE_THRESHOLD` trong `.env` và `threshold.json` vẫn thắng số này. "
            "Luật 5/7 khung và sàn %s không đổi." % (
                comma(t_door, 3), comma(max_imp, 4), comma(MARGIN, 2),
                comma(t_sface, 3), comma(t_sface, 3))
        )
        legacy = detected["operating"].get("0.700")
        if legacy is not None and abs(t_door - 0.7) > 1e-6:
            frr_cost = float(legacy["frr"]) - float(in_sample["frr"])
            paragraphs.append(
                "So với ngưỡng cũ 0,700 trên cùng cặp đã có mặt, %s có FRR thấp hơn %s điểm phần trăm "
                "(0,700 từ chối %s, ngưỡng cửa từ chối %s). "
                "FAR của 0,700 trên tập đã có mặt là %s; FAR 10 fold của luật là %s. "
                "0,700 cách người lạ cao nhất %s điểm, trong khi %s chỉ giữ biên %s." % (
                    comma(t_rule, 3), comma(100.0 * frr_cost, 2),
                    _frr(legacy),
                    rate_count(in_sample["frr"], in_sample["fn"], in_sample["n_genuine"], 2),
                    _far(legacy), pct(held["far_mean"], 3),
                    comma(0.7 - max_imp, 3), comma(t_rule, 3), comma(MARGIN, 2))
            )
        paragraphs.append(
            "Cần đo lại người lạ cùng webcam trước khi coi %s là ngưỡng của phòng demo. "
            "Ghi chú cũ có một người lạ cùng webcam đạt 0,59, cao hơn %s; LFW không đo tập đó. "
            "Chạy `python -m yolohome.face.evaluate` sau khi chụp ảnh test. "
            "Nếu `.env` không ghi `FACE_THRESHOLD`, số trong `threshold.json` được dùng thay cho %s. "
            "Không lấy %s làm ngưỡng cửa: luật đã nâng lên %s." % (
                comma(t_rule, 3), comma(t_rule, 3), comma(t_rule, 3),
                comma(t_sface, 3), comma(t_rule, 3))
        )
    elif t_rule > t_door:
        paragraphs.append(
            "%s cao hơn mặc định %s vì sau khi cộng biên, người lạ LFW vẫn vượt %s "
            "(FAR tại %s trên cặp đã có mặt là %s). Với cửa, nên dùng %s chứ không giữ %s: "
            "FRR tại ngưỡng luật là %s. Đo lại người lạ cùng webcam trước khi khóa số này." % (
                comma(t_rule, 3), comma(t_door, 3), comma(t_door, 3), comma(t_door, 3),
                _far(high), comma(t_rule, 3), comma(t_door, 3),
                rate_count(in_sample["frr"], in_sample["fn"], in_sample["n_genuine"], 2))
        )
    else:
        frr_cost = float(high["frr"]) - float(in_sample["frr"])
        paragraphs.append(
            "Cửa giữ mặc định **%s**. %s chỉ là ngưỡng LFW đề xuất (người lạ cao nhất %s + biên %s), "
            "không thay `DEFAULT_THRESHOLD`. `FACE_THRESHOLD` và `threshold.json` từ "
            "`yolohome.face.evaluate` vẫn thắng mặc định. Luật 5/7 khung và sàn %s không đổi." % (
                comma(t_door, 3), comma(t_rule, 3), comma(max_imp, 4), comma(MARGIN, 2),
                comma(t_sface, 3))
        )
        if float(high["far"]) == 0.0 and float(in_sample["far"]) == 0.0:
            paragraphs.append(
                "Trên cặp LFW đã có mặt, %s không chặn thêm người lạ nào so với %s: FAR đều %s. "
                "Đổi lại FRR của mặc định cao hơn %s điểm phần trăm "
                "(mặc định từ chối %s, ngưỡng LFW từ chối %s). "
                "Nhóm chấp nhận FRR cao hơn vì nhận nhầm người lạ nguy hiểm hơn từ chối chủ nhà. "
                "Một người lạ cùng webcam đạt 0,59: %s sẽ nhận điểm đó, %s thì không. "
                "0,59 không phải số đo LFW. FAR 10 fold của luật LFW là %s." % (
                    comma(t_door, 3), comma(t_rule, 3), _far(high),
                    comma(100.0 * frr_cost, 2),
                    _frr(high),
                    rate_count(in_sample["frr"], in_sample["fn"], in_sample["n_genuine"], 2),
                    comma(t_rule, 3), comma(t_door, 3),
                    pct(held["far_mean"], 3))
            )
        else:
            paragraphs.append(
                "Trên cặp đã có mặt, FAR tại mặc định là %s và FAR tại ngưỡng LFW là %s. "
                "FRR tương ứng là %s và %s. FAR 10 fold của luật LFW là %s." % (
                    _far(high),
                    rate_count(in_sample["far"], in_sample["fp"], in_sample["n_impostor"], 3),
                    _frr(high),
                    rate_count(in_sample["frr"], in_sample["fn"], in_sample["n_genuine"], 2),
                    pct(held["far_mean"], 3))
            )
    return paragraphs


def plot_all(out_dir, scores, labels, detected, marks):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams["font.family"] = "DejaVu Sans"
    protocol_scores = np.array(scores, copy=True)
    protocol_scores[~detected] = FAIL_SCORE
    curves = (
        ("Đủ cặp, lỗi = không khớp", protocol_scores, labels, "#1f77b4"),
        ("Chỉ cặp có mặt", scores[detected], labels[detected], "#d62728"),
    )
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.5))
    drawn = []
    for name, curve_scores, curve_labels, color in curves:
        fpr, tpr, _ = lfw_metrics.roc_curve(curve_scores, curve_labels)
        axes[0].plot(fpr, tpr, color=color, linewidth=1.8, label=name)
        axes[1].plot(fpr, tpr, color=color, linewidth=1.8, label=name)
        drawn.append((fpr, tpr))
    axes[0].plot([0, 1], [0, 1], color="#bbbbbb", linewidth=1)
    axes[0].set_xlim(0, 1)
    axes[0].set_ylim(0, 1)
    axes[0].set_xlabel("FAR")
    axes[0].set_ylabel("TAR")
    axes[0].set_title("ROC toàn dải")
    axes[0].legend(loc="lower right", fontsize=8)
    axes[1].set_xlim(0, 0.05)
    zoom_vals = []
    for fpr, tpr in drawn:
        mask = fpr <= 0.05
        if np.any(mask):
            zoom_vals.append(float(np.min(tpr[mask])))
    ymin = 0.0 if not zoom_vals else max(0.0, min(zoom_vals) - 0.03)
    axes[1].set_ylim(ymin, 1.0)
    axes[1].set_xlabel("FAR")
    axes[1].set_ylabel("TAR")
    axes[1].set_title("Phóng to FAR ≤ 0,05")
    axes[1].legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "roc.png", dpi=150)
    plt.close(fig)

    genuine = scores[detected & (labels == 1)]
    impostor = scores[detected & (labels == 0)]
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    bins = np.linspace(-0.05, 1.0, 43)
    ax.hist(genuine, bins=bins, alpha=0.72, color="#1f77b4", label="Cùng người (n=%d)" % genuine.size)
    ax.hist(impostor, bins=bins, alpha=0.72, color="#d62728", label="Khác người (n=%d)" % impostor.size)
    for value, label, style in marks:
        ax.axvline(value, color="black", linestyle=style, linewidth=1.2, label=label)
    ax.set_xlim(-0.05, 1.0)
    ax.set_xlabel("Cosine")
    ax.set_ylabel("Số cặp")
    ax.set_title("Phân bố độ giống trên cặp đã phát hiện được mặt")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "similarity_hist.png", dpi=150)
    plt.close(fig)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Danh gia YuNet + SFace tren LFW")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--cache", type=Path, default=root / "data" / "lfw",
                        help="thu muc cache anh LFW (gitignore)")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "eval_lfw",
                        help="thu muc ghi bao cao, bieu do, json")
    parser.add_argument("--recompute", action="store_true", help="bo cache vector, trich lai")
    return parser.parse_args(argv)


def main(argv=None):
    _prepare_config_env()
    args = parse_args(argv)
    import cv2
    import numpy as np

    from yolohome.face import engine
    from yolohome.face.engine import unit

    if abs(engine.SFACE_LFW_THRESHOLD - 0.363) > 1e-9:
        raise SystemExit("San SFACE_LFW_THRESHOLD trong engine.py da doi, dung benchmark lai")

    cache = args.cache
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    image_root, pairs_path = ensure_dataset(cache)
    pairs = lfw_metrics.parse_pairs(pairs_path.read_text(encoding="utf-8"))
    n_genuine = sum(1 for pair in pairs if pair["label"] == 1)
    n_impostor = len(pairs) - n_genuine
    if len(pairs) != 6000 or n_genuine != 3000 or n_impostor != 3000:
        raise SystemExit("Protocol khong phai 6000 cap (3000/3000): %d" % len(pairs))
    folds = {pair["fold"] for pair in pairs}
    if folds != set(range(10)):
        raise SystemExit("Khong du 10 fold")

    detect_path, recog_path = engine.ensure_models()
    face_engine = engine.FaceEngine()
    manifest = {
        "pipeline": PIPELINE_ID,
        "opencv": cv2.__version__,
        "archive_sha256": ARCHIVE_SHA256,
        "pairs_sha256": PAIRS_SHA256,
        "detect_sha256": sha256_file(detect_path),
        "recog_sha256": sha256_file(recog_path),
        "score_threshold": float(face_engine.detector.getScoreThreshold()),
        "nms_threshold": float(face_engine.detector.getNMSThreshold()),
        "top_k": int(face_engine.detector.getTopK()),
    }
    rel_paths = sorted({pair["path1"] for pair in pairs} | {pair["path2"] for pair in pairs})
    rows, elapsed, embedded = embed_all(
        face_engine, image_root, rel_paths,
        cache / "embeddings.npz", cache / "embeddings_manifest.json",
        manifest, args.recompute)
    scores, labels, fold_ids, detected, score_meta = score_pairs(pairs, rows, unit)
    stats_path = cache / "embed_stats.json"
    if embedded:
        timing = {
            "embed_seconds": elapsed,
            "images_computed": embedded,
            "ms_per_computed_image": 1000.0 * elapsed / embedded,
            "from_cache": False,
        }
        stats_path.write_text(json.dumps(timing), encoding="utf-8")
    elif stats_path.is_file():
        timing = json.loads(stats_path.read_text(encoding="utf-8"))
        timing["from_cache"] = True
    else:
        timing = {
            "embed_seconds": elapsed,
            "images_computed": 0,
            "ms_per_computed_image": None,
            "from_cache": True,
        }
    match_check = cosine_match_check(face_engine, rows)
    if match_check and "abs_diff" in match_check:
        print("Lech cosine OpenCV match vs engine.unit: %.8f" % match_check["abs_diff"])
    n_archive = sum(1 for _ in image_root.rglob("*.jpg"))
    built = build_result(pairs, rows, scores, labels, fold_ids, detected, score_meta, elapsed, embedded, None)
    built["timing"] = timing
    curves = built.pop("curves")
    built.pop("timings_note", None)
    built["match_check"] = match_check

    import matplotlib
    payload = {
        "run": {
            "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "command": "python -m yolohome.face.benchmark_lfw",
        },
        "dataset": {
            "name": "LFW",
            "variant": "original-unaligned",
            "archive": ARCHIVE_NAME,
            "archive_sha256": ARCHIVE_SHA256,
            "pairs": PAIRS_NAME,
            "pairs_sha256": PAIRS_SHA256,
            "n_archive_images": n_archive,
            "n_pairs": len(pairs),
            "n_genuine": n_genuine,
            "n_impostor": n_impostor,
            "n_folds": 10,
            "pairs_per_fold": 600,
        },
        "environment": {
            "python": platform.python_version(),
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "matplotlib": matplotlib.__version__,
            "platform": platform.platform(),
            "cpu_count": os.cpu_count() or 0,
        },
        "method": {
            "detect_model": engine.DETECT_MODEL,
            "recog_model": engine.RECOG_MODEL,
            "detect_sha256": manifest["detect_sha256"],
            "recog_sha256": manifest["recog_sha256"],
            "score_threshold": manifest["score_threshold"],
            "nms_threshold": manifest["nms_threshold"],
            "top_k": manifest["top_k"],
            "sface_threshold": engine.SFACE_LFW_THRESHOLD,
            "default_threshold": engine.DEFAULT_THRESHOLD,
            "enroll_min_size": float(engine.config.FACE_MIN_SIZE) if hasattr(engine, "config") else None,
            "similarity": "engine.unit dot product",
            "detection_rule_primary": "fail score -2 counts as a mismatch",
            "fail_score": FAIL_SCORE,
        },
        "metrics": built,
    }
    from yolohome import config as yoloconfig

    payload["method"]["enroll_min_size"] = float(yoloconfig.FACE_MIN_SIZE)
    payload["method"]["enroll_min_sharp"] = float(yoloconfig.FACE_MIN_SHARP)

    marks = [
        (engine.SFACE_LFW_THRESHOLD, comma(engine.SFACE_LFW_THRESHOLD, 3), "--"),
        (engine.DEFAULT_THRESHOLD, "Mặc định %s" % comma(engine.DEFAULT_THRESHOLD, 3), "-"),
    ]
    rule_t = built["rule"]["threshold"]
    if abs(rule_t - engine.DEFAULT_THRESHOLD) > 1e-6 and abs(rule_t - engine.SFACE_LFW_THRESHOLD) > 1e-6:
        marks.append((rule_t, "LFW %s" % comma(rule_t, 3), ":"))
    plot_all(out_dir, curves["scores"], curves["labels"], curves["detected"], marks)

    report = render_report(payload)
    (out_dir / "lfw_report.md").write_text(report, encoding="utf-8")
    public = _jsonable(payload)
    (out_dir / "lfw_metrics.json").write_text(json.dumps(public, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Bao cao:", out_dir / "lfw_report.md")
    print("Accuracy 10 fold (loi = khong khop):", _pm(built["protocol"]["kfold_accuracy"]))
    print("Accuracy 10 fold (co mat):", _pm(built["detected"]["kfold_accuracy"]))
    print("AUC protocol / co mat:", "%.4f" % built["protocol"]["roc_auc"], "%.4f" % built["detected"]["roc_auc"])
    print("Nguong LFW de xuat (tham khao):", "%.3f" % built["rule"]["threshold"])
    print("Cap loi phat hien:", built["detection"]["pairs_failed"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
