"""
sleep_ocr.py：從「ASUS 手錶 App 睡眠頁」的截圖，自動讀出睡眠數字。

怎麼做到的？用 OCR（光學文字辨識）：程式先在圖上找出「哪裡有字」，再辨認那些字是什麼，
得到很多「(位置, 文字)」。接著用「同一列」的概念配對：
    左邊的標籤「深眠」和同一個高度、右邊的「1h33m」→ 深眠 = 93 分鐘

用的套件是 RapidOCR（免費、在你自己的電腦上跑、不會把截圖傳到網路上）。
第一次要先安裝：pip install rapidocr_onnxruntime

⚠️ OCR 偶爾會讀錯或漏字，所以讀完只是「先幫你填好表單」，一定要自己對一下再儲存。
"""
import re

import numpy as np
from PIL import Image

_OCR = None   # 辨識模型載入一次就好（第一次比較慢），之後重複使用


def _engine():
    global _OCR
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR   # 放在這裡：沒裝這個套件時，平台其他功能照樣能用
        _OCR = RapidOCR()
    return _OCR


def _fix(text: str) -> str:
    """OCR 有時會把繁體字認成簡體字，換回來，後面比對標籤才找得到。"""
    for a, b in {"参": "參", "数": "數", "时": "時", "间": "間", "浅": "淺", "醒": "醒", "氧": "氧"}.items():
        text = text.replace(a, b)
    return text.strip()


def ocr_items(image) -> list:
    """回傳 [(y 中心, x 左邊, 文字), ...]，座標換算回「寬度 1000」的比例，不同手機解析度都能用。"""
    img = Image.open(image).convert("RGB") if not isinstance(image, Image.Image) else image.convert("RGB")
    # 縮小到寬 590 左右再辨識：實測 App 上很大的粗體數字（例如翻身次數「6」），原尺寸反而會漏掉
    scale = 590 / img.width
    small = img.resize((int(img.width * scale), int(img.height * scale)))
    result, _ = _engine()(np.array(small), text_score=0.3, unclip_ratio=2.0, box_thresh=0.3)
    unit = 1000 / small.width
    items = []
    for box, text, _score in result or []:
        ys = [p[1] for p in box]
        items.append(((min(ys) + max(ys)) / 2 * unit, box[0][0] * unit, _fix(text)))
    return items


# 標籤：中文版、英文版 App 都認得（比對時一律轉小寫）
LABELS = [   # (欄位, 判斷這個文字是不是這個標籤, 值的種類)
    ("score", lambda t: "睡眠分數" in t or "sleep score" in t, "num"),
    ("asleep_min", lambda t: "睡眠時間" in t or "sleep total time" in t, "dur"),
    ("in_bed_min", lambda t: t.startswith("總時") or t.startswith("total time"), "dur"),
    ("awake_min", lambda t: t in ("清醒", "awake"), "dur"),
    ("rem_min", lambda t: t == "rem", "dur"),
    ("light_min", lambda t: "淺" in t or t in ("眠", "light"), "dur"),       # 「淺眠」常被讀成只剩「眠」
    ("deep_min", lambda t: t in ("深眠", "deep"), "dur"),
    ("spo2", lambda t: "血氧" in t or "spo2" in t or "sp02" in t, "num"),
    ("hr", lambda t: "平均心率" in t or "average heart rate" in t, "num"),
    ("turns", lambda t: "翻身" in t or "flips" in t, "num"),
]


def parse_duration(text: str):
    """
    把「1h33m」「5 h 27」「4 n57 m」「45 m」變成分鐘數。
    OCR 常把 h 讀成 n，所以「數字後面的 n」也當成 h。只有分鐘（例如 45 m）時，就是 45 分鐘。
    """
    t = re.sub(r"(?<=\d)\s*[hn]\s*", "h", text.lower())
    m = re.search(r"(\d+)h\s*(\d+)", t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(\d+)h", t)               # 剛好整點，例如「2h」
    if m:
        return int(m.group(1)) * 60
    m = re.search(r"\d+", t)
    return int(m.group()) if m else None


def parse_items(items: list) -> dict:
    """把 OCR 結果配對成睡眠欄位。找不到的欄位就不放進結果。"""
    out = {}
    for _y, _x, t in items:
        m = re.search(r"(20\d\d)/(\d{1,2})/(\d{1,2})", t)
        if m and "date" not in out:
            out["date"] = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    for field, is_label, kind in LABELS:
        for ly, lx, lt in items:
            if lx > 300 or not is_label(lt.lower()):     # 標籤都在畫面左邊
                continue
            # 同一列 = 高度差不多（差 25 以內），而且在標籤右邊
            row = sorted([(x, t) for y, x, t in items if abs(y - ly) < 25 and x > lx + 50], key=lambda a: a[0])
            if kind == "dur":
                # 右半邊（x > 600）才是時間；左邊那個是百分比（例如 15 %），不要
                right = " ".join(t for x, t in row if x > 600)
                v = parse_duration(right) if right else None
            else:
                nums = [t for x, t in row if re.fullmatch(r"\d{1,3}", t)]
                v = int(nums[-1]) if nums else None
            if v is not None:          # 這個位置沒有值（例如圖表旁邊的圖例「REM」），就找下一個同名標籤
                out[field] = v
                break
    return out


def read_screenshots(files) -> dict:
    """讀一張或多張截圖（例如睡眠頁上半、下半各一張），合併結果。前面的截圖讀到的優先。"""
    merged = {}
    for f in files:
        for k, v in parse_items(ocr_items(f)).items():
            merged.setdefault(k, v)
    return merged


def read_by_night(files) -> tuple:
    """
    一次上傳好幾晚的截圖也可以：每張截圖上方都有日期，用日期把截圖分組，同一晚的結果合併。
    回傳 ({日期: 讀到的欄位}, [讀不到日期的檔名])。
    """
    nights, no_date = {}, []
    for f in files:
        found = parse_items(ocr_items(f))
        day = found.pop("date", None)
        if day is None:
            no_date.append(getattr(f, "name", str(f)))
            continue
        for k, v in found.items():
            nights.setdefault(day, {}).setdefault(k, v)
    return nights, no_date
