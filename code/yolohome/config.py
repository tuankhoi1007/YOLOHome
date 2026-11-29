# -*- coding: utf-8 -*-
"""Doc file .env va goi Adafruit IO."""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

# Thu muc code/: .env nam o day, khong nam canh file nay.
ROOT = Path(__file__).resolve().parents[1]


def load_env(path):
    if not path.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(path)
        return
    except ImportError:
        pass
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env(ROOT / ".env")


def env(name, default=None):
    value = os.getenv(name, "")
    if value is None:
        value = ""
    value = value.strip()
    if value:
        return value
    if default is not None:
        return default
    print("Thieu", name, "trong file .env")
    sys.exit(1)


def env_float(name, default):
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        print(name, "khong phai so, dung", default)
        return default


def fmt_num(value):
    value = round(float(value), 1)
    if value == int(value):
        return str(int(value))
    return str(value)


AIO_USERNAME = env("AIO_USERNAME")
AIO_KEY = env("AIO_KEY")
AIO_BROKER = env("AIO_BROKER", "io.adafruit.com")
AIO_PORT = int(env("AIO_PORT", "1883"))

COM_PORT = env("COM_PORT", "COM11")
BAUD = int(env("BAUD", "115200"))
READ_INTERVAL = env_float("READ_INTERVAL", 3)

FEED_TEMP = env("FEED_TEMP", "nhiet-do")
FEED_HUMID = env("FEED_HUMID", "do-am")
FEED_LIGHT = env("FEED_LIGHT", "anh-sang")
FEED_ALERT = env("FEED_ALERT", "canh-bao")
FEED_TEMP_MAX = env("FEED_TEMP_MAX", "nguong-nhiet")
FEED_HUMID_MAX = env("FEED_HUMID_MAX", "nguong-am")
FEED_LIGHT_MIN = env("FEED_LIGHT_MIN", "nguong-sang")
# Module 3: feed dieu khien, gia tri la trang thai thiet bi da duoc board xac nhan (docs/PROTOCOL.md v0.2.0)
FEED_DEN = env("FEED_DEN", "den")
FEED_QUAT = env("FEED_QUAT", "quat")
FEED_CUA = env("FEED_CUA", "cua")

TEMP_MAX = env_float("TEMP_MAX", 32)
HUMID_MAX = env_float("HUMID_MAX", 80)
LIGHT_MIN = env_float("LIGHT_MIN", 20)

# Web (Module 5). Mat khau rong thi web_server.py tu choi chay, gateway van chay binh thuong.
WEB_PORT = int(env("WEB_PORT", "8000"))
WEB_PASSWORD = env("WEB_PASSWORD", "")
WEB_DATA = env("WEB_DATA", "mock")
# Do tre gia lap tu luc gui lenh den luc thiet bi xac nhan. Lon hon 3000 thi web bao qua thoi gian cho.
MOCK_ACK_MS = env_float("MOCK_ACK_MS", 900)

# Nhan dien khuon mat (Phase 6, yolohome/face). Chay tren laptop, khong ton feed nao.
# FACE_ENABLE=0 thi gateway khong mo phan nay; nut cua tren web van dung duoc.
FACE_ENABLE = env("FACE_ENABLE", "1") == "1"
FACE_CAMERA = int(env_float("FACE_CAMERA", 0))
# Bo trong: dung data/faces/threshold.json do yolohome.face.evaluate chon; chua co thi 0.70.
# 0.70 uu tien FAR thap vi nguoi la cung webcam dat 0.59.
# 0.434 la nguong LFW de xuat (nguoi la cao nhat 0.4035 + bien 0.03), chi de tham khao.
FACE_THRESHOLD = env("FACE_THRESHOLD", "")
# Moi lan quet toi da bao nhieu giay. Het gio ma chua du phieu thi cua van dong.
FACE_SCAN_SECONDS = env_float("FACE_SCAN_SECONDS", 6)
# Mo cua khi trong FACE_WINDOW khung gan nhat co FACE_VOTES khung khop cung mot nguoi:
# mot khung le khop nham khong du de mo cua.
FACE_WINDOW = int(env_float("FACE_WINDOW", 7))
FACE_VOTES = int(env_float("FACE_VOTES", 5))
# 1 = them thu thach quay dau (chong anh in). FACE_LIVE_SPREAD la do quay toi thieu.
FACE_LIVENESS = env("FACE_LIVENESS", "0") == "1"
FACE_LIVE_SPREAD = env_float("FACE_LIVE_SPREAD", 0.30)
FACE_PREVIEW = env("FACE_PREVIEW", "1") == "1"
# Mat nho hon so pixel nay hoac anh mo hon muc nay thi khong dung (SFace kem chinh xac).
FACE_MIN_SIZE = env_float("FACE_MIN_SIZE", 80)
FACE_MIN_SHARP = env_float("FACE_MIN_SHARP", 40)
# Dang ky: moi buoc tu the toi da bao nhieu giay.
FACE_STEP_TIMEOUT = env_float("FACE_STEP_TIMEOUT", 30)
# Giong noi (Phase 7, yolohome/voice). Mic laptop + Faster Whisper, chay offline sau khi tai mo hinh mot lan.
# VOICE_ENABLE=0 thi web khong mo mic; nut den/quat van dung duoc.
VOICE_ENABLE = env("VOICE_ENABLE", "1") == "1"
# Ten mo hinh Whisper (small) hoac duong dan thu muc CTranslate2.
# Bo trong: dung PhoWhisper-small (VinAI, nghe tieng Viet tot hon) neu da chuyen doi vao PHOWHISPER_DIR
# (docs/plans/phase-7-giong-noi.md, buoc 2), chua co thi dung Whisper small.
PHOWHISPER_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "YOLOHome" / "models" / "phowhisper-small-ct2"
VOICE_MODEL = env("VOICE_MODEL", str(PHOWHISPER_DIR) if (PHOWHISPER_DIR / "model.bin").is_file() else "small")
# Bo trong = mic mac dinh. So = thu tu trong python -m sounddevice, chu = mot phan ten mic.
VOICE_MIC = env("VOICE_MIC", "")
VOICE_SECONDS = max(1, int(env_float("VOICE_SECONDS", 3)))
# 0 = tat bo loc tieng noi (chi de chan doan). 1 = goi y hai tu "den", "quat" cho Whisper.
VOICE_VAD = env("VOICE_VAD", "1") == "1"
VOICE_HINTS = env("VOICE_HINTS", "0") == "1"

# Anh, vector khuon mat va mo hinh nam trong code/data va code/models (da co trong .gitignore).
FACE_DIR = ROOT / "data" / "faces"
MODELS_DIR = ROOT / "models"

SENSOR_FEEDS = (FEED_TEMP, FEED_HUMID, FEED_LIGHT)
THRESHOLD_FEEDS = (FEED_TEMP_MAX, FEED_HUMID_MAX, FEED_LIGHT_MIN)
CONTROL_FEEDS = (FEED_DEN, FEED_QUAT, FEED_CUA)
ALL_FEEDS = SENSOR_FEEDS + (FEED_ALERT,) + THRESHOLD_FEEDS + CONTROL_FEEDS


def topic(feed):
    return AIO_USERNAME + "/feeds/" + feed


def _api(method, url, body=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"X-AIO-Key": AIO_KEY, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:180]
        raise RuntimeError("HTTP " + str(exc.code) + " " + detail) from exc
    if not raw:
        return None
    return json.loads(raw)


def _base():
    return "https://io.adafruit.com/api/v2/" + quote(AIO_USERNAME)


def list_feeds():
    """Tap feed key dang co tren tai khoan (khong tao gi), hoac None neu khong hoi duoc."""
    try:
        found = _api("GET", _base() + "/feeds?limit=100")
    except Exception as exc:
        print("Khong kiem tra duoc danh sach feed:", exc)
        return None
    if isinstance(found, dict):
        found = found.get("feeds", [])
    keys = set()
    for item in found or []:
        if isinstance(item, dict) and item.get("key"):
            keys.add(item["key"])
    return keys


def ensure_feeds(names):
    """Tao feed con thieu. Tra ve tap feed key dang co, hoac None neu khong hoi duoc."""
    keys = list_feeds()
    if keys is None:
        return None
    limited = False
    for name in names:
        if name in keys or limited:
            continue
        try:
            _api("POST", _base() + "/feeds", {"name": name})
            keys.add(name)
            print("Da tao feed", name)
        except Exception as exc:
            if "Feed limit reached" in str(exc):
                limited = True
                print("Tai khoan da du 10 feed. Nguong lay tu file .env.")
            else:
                print("Khong tao duoc feed", name, "-", exc)
    return keys


def fetch_last(feed):
    url = _base() + "/feeds/" + quote(feed) + "/data/last"
    try:
        data = _api("GET", url)
    except RuntimeError as exc:
        text = str(exc)
        if "HTTP 404" in text or "HTTP 400" in text:
            return None
        print("Khong doc duoc", feed, exc)
        return None
    except Exception as exc:
        print("Khong doc duoc", feed, exc)
        return None
    if not isinstance(data, dict):
        return None
    try:
        return float(str(data.get("value")).strip())
    except (TypeError, ValueError):
        return None


def _epoch(item):
    """Thoi diem cua mot diem du lieu Adafruit, giay tinh tu 1970."""
    if item.get("created_epoch") is not None:
        try:
            return float(item["created_epoch"])
        except (TypeError, ValueError):
            pass
    text = str(item.get("created_at") or "")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def fetch_history(feed, limit=50):
    """Lich su feed (moi nhat truoc): list (epoch, so). Chi doc, khong ton diem du lieu."""
    url = _base() + "/feeds/" + quote(feed) + "/data?limit=" + str(int(limit))
    try:
        data = _api("GET", url)
    except Exception as exc:
        print("Khong doc duoc lich su", feed, exc)
        return []
    points = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        at = _epoch(item)
        try:
            value = float(str(item.get("value")).strip())
        except (TypeError, ValueError):
            continue
        if at is not None:
            points.append((at, value))
    return points


def connect_mqtt(on_connect, on_message=None):
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        print("Thieu thu vien paho-mqtt.")
        print("Cai bang lenh: python -m pip install paho-mqtt pyserial")
        sys.exit(1)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(AIO_USERNAME, AIO_KEY)
    client.on_connect = on_connect
    if on_message is not None:
        client.on_message = on_message

    def on_disconnect(client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            print("Mat ket noi Adafruit, ma", reason_code, "- dang thu lai")

    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    try:
        client.connect(AIO_BROKER, AIO_PORT, 60)
    except Exception as exc:
        print("Khong ket noi duoc Adafruit:", exc)
        sys.exit(1)
    return client
