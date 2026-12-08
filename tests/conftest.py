"""
conftest.py：pytest 會自動先讀這個檔案，做「所有測試共用的準備」。

1. 讓測試找得到上一層資料夾的 loaders.py、database.py（加進 sys.path）。
2. 讓資料庫改用一個暫時的檔案，測試怎麼亂寫都不會弄亂你真正的 scentiq_demo.db。
"""
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SCENTIQ_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

SAMPLE_CSV = ROOT / "sample_data" / "watch_blood_pressure.csv"
SAMPLE_EEG = ROOT / "sample_data" / "eeg_summary.xlsx"


def as_upload(data: bytes, name: str):
    """把一段資料包成「像使用者從網頁上傳的檔案」：可以讀、而且有檔名。"""
    f = io.BytesIO(data)
    f.name = name
    return f


def apple_xml(with_bp=True) -> bytes:
    """做一個很小的假 Apple 健康 export.xml。"""
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', '<HealthData locale="zh_TW">']
    for h in range(8, 12):
        rows.append(f'<Record type="HKQuantityTypeIdentifierHeartRate" sourceName="藍牙裝置" '
                    f'device="&lt;&lt;HKDevice&gt;, name:ASUS VivoWatch 6, manufacturer:ASUS&gt;" unit="count/min" '
                    f'startDate="2026-11-20 {h:02d}:05:00 +0800" endDate="x" value="{60 + h}"/>')
    if with_bp:
        rows.append('<Correlation type="HKCorrelationTypeIdentifierBloodPressure" sourceName="Omron" '
                    'startDate="2026-11-20 09:00:00 +0800" endDate="x">')
        rows.append('<Record type="HKQuantityTypeIdentifierBloodPressureSystolic" sourceName="Omron" '
                    'startDate="2026-11-20 09:00:00 +0800" endDate="x" value="121"/>')
        rows.append('<Record type="HKQuantityTypeIdentifierBloodPressureDiastolic" sourceName="Omron" '
                    'startDate="2026-11-20 09:00:00 +0800" endDate="x" value="79"/>')
        rows.append('</Correlation>')
    rows.append('<Record type="HKQuantityTypeIdentifierStepCount" sourceName="iPhone" '
                'startDate="2026-11-20 09:00:00 +0800" endDate="x" value="100"/>')
    rows.append('</HealthData>')
    return "\n".join(rows).encode("utf-8")


def apple_zip(inner_name="apple_health_export/輸出.xml", with_bp=True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(inner_name, apple_xml(with_bp))
        z.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
    return buf.getvalue()


@pytest.fixture
def sample_csv_bytes():
    return SAMPLE_CSV.read_bytes()
