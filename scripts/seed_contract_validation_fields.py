"""Add contract validation metadata fields to the two existing feature assets."""

import sqlite3
from pathlib import Path
from uuid import uuid4


DB_PATH = Path(__file__).resolve().parents[1] / "infrastructure/db/ontol.db"
DOMAIN_ID = "827741f100064f7a8719edccd1170097"
TARGETS = {
    "RISK_CONTRACT_COMPLIANCE": "21e96d7bb78641f786f08b00b9a3319d",
    "CONTRACT_COMPARISON": "8853a5d22ab147beacbffe575cdd5386",
}
CHECKS = (
    ("amount_case", "合同金额大小写"),
    ("payment_ratio", "付款比例合计"),
    ("tax_caliber", "价税口径"),
    ("date_chain", "日期链"),
    ("party_consistency", "当事人一致性"),
    ("penalty_cap", "违约金上限"),
    ("clause_presence", "必填条款存在性"),
)


def field_specs():
    for key, label in CHECKS:
        yield (f"check_{key}_status", f"{label}校验状态", "00", "16", "1", "PENDING", "0")
        yield (f"check_{key}_details", f"{label}校验说明", "00", "", "0", "", "0")
    yield ("validation_status", "综合校验状态", "00", "16", "1", "PENDING", "0")
    yield ("validation_time", "校验时间", "04", "", "0", "", "YYYY-MM-DD HH:mm:ss")
    yield ("validation_user", "校验人", "00", "64", "1", "", "0")


def main():
    specs = list(field_specs())
    assert len(specs) == 17
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        for code, feature_id in TARGETS.items():
            feature = conn.execute(
                "SELECT code, ontol_domain_model_id FROM ontol_feature_model "
                "WHERE id=? AND delete_flag='0'", (feature_id,),
            ).fetchone()
            if not feature or feature["code"] != code or feature["ontol_domain_model_id"] != DOMAIN_ID:
                raise RuntimeError(f"目标本体不匹配: {code}")

        added = 0
        for code, feature_id in TARGETS.items():
            existing = {
                row["code"]: row for row in conn.execute(
                    "SELECT code, attr_data_type, attr_length, attr_required, "
                    "attr_default_value, attr_format FROM ontol_feature_attr "
                    "WHERE feature_model_id=? AND delete_flag='0'", (feature_id,),
                )
            }
            for order, (field_code, name, data_type, length, required, default, fmt) in enumerate(specs, 100):
                current = existing.get(field_code)
                expected = (data_type, length, required, default, fmt)
                if current:
                    actual = tuple(current[key] for key in (
                        "attr_data_type", "attr_length", "attr_required", "attr_default_value", "attr_format"
                    ))
                    if actual != expected:
                        raise RuntimeError(f"已有字段定义冲突: {code}.{field_code}: {actual}")
                    continue
                description = "北京时间 Asia/Shanghai；格式 YYYY-MM-DD HH:mm:ss" if field_code == "validation_time" else ""
                conn.execute(
                    "INSERT INTO ontol_feature_attr "
                    "(id, feature_model_id, name, code, attr_data_type, attr_length, "
                    "attr_required, attr_default_value, attr_format, attr_desc, attr_order, create_user) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (uuid4().hex, feature_id, name, field_code, data_type, length,
                     required, default, fmt, description, order, "system"),
                )
                added += 1
            if any(field_code not in existing for field_code, *_ in specs):
                conn.execute(
                    "UPDATE ontol_feature_model SET version=COALESCE(version, 0)+1 "
                    "WHERE id=?", (feature_id,),
                )
        for code, feature_id in TARGETS.items():
            rows = {
                row["code"]: row for row in conn.execute(
                    "SELECT code, name, attr_data_type, attr_length, attr_required, "
                    "attr_default_value, attr_format FROM ontol_feature_attr "
                    "WHERE feature_model_id=? AND delete_flag='0'", (feature_id,),
                )
            }
            for field_code, name, data_type, length, required, default, fmt in specs:
                row = rows.get(field_code)
                expected = (name, data_type, length, required, default, fmt)
                actual = tuple(row[key] for key in (
                    "name", "attr_data_type", "attr_length", "attr_required",
                    "attr_default_value", "attr_format"
                )) if row else None
                if actual != expected:
                    raise RuntimeError(f"字段回读校验失败: {code}.{field_code}: {actual}")
        print(f"Added {added} fields; verified {len(specs)} per feature asset")


if __name__ == "__main__":
    main()
