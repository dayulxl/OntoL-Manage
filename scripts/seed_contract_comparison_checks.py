"""Seed the seven quality checks beneath the contract comparison feature."""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from business.domain_model.feature_model import (  # noqa: E402
    create_feature_with_fields,
    get_feature,
    list_all_features,
)


PARENT_ID = "8853a5d22ab147beacbffe575cdd5386"
DOMAIN_ID = "827741f100064f7a8719edccd1170097"
CHECKS = (
    ("合同金额（大写 ↔ 小写）", "check_amount_case", "核对合同金额大写与小写是否一致。"),
    ("付款比例合计", "check_payment_ratio", "核对各期付款比例合计。"),
    ("价税口径", "check_tax_caliber", "核对合同及附件中的含税、不含税金额与税额口径。"),
    ("日期链", "check_date_chain", "核对合同及附件中关键日期的先后关系。"),
    ("当事人一致性", "check_party_consistency", "核对合同及附件中的当事人信息是否一致。"),
    ("违约金上限", "check_penalty_cap", "核对违约金约定是否符合合同约定的上限。"),
    ("必填条款存在性", "check_clause_presence", "核对合同及附件中要求的必填条款是否存在。"),
)


def main() -> None:
    parent = get_feature(PARENT_ID)
    if not parent or parent["code"] != "CONTRACT_COMPARISON":
        raise RuntimeError("合同附件对比父节点不存在或编码不符")
    if parent["ontol_domain_model_id"] != DOMAIN_ID or parent["ontol_model_id"] != "M_BEHAVIOR":
        raise RuntimeError("合同附件对比父节点的实体归属或本体类型不符")

    existing = {feature["code"]: feature for feature in list_all_features()}
    for name, code, _ in CHECKS:
        feature = existing.get(code)
        if feature and (
            feature["name"] != name
            or feature["feature_parent_id"] != PARENT_ID
            or feature["ontol_domain_model_id"] != DOMAIN_ID
            or feature["ontol_model_id"] != "M_QUALITY"
            or feature["relation_type"] != "R_CONTAINS"
        ):
            raise RuntimeError(f"已有编码 {code} 的特征本体与目标定义冲突")

    for name, code, description in CHECKS:
        if code in existing:
            print(f"skip {code}")
            continue
        feature_id = create_feature_with_fields(
            {
                "name": name,
                "code": code,
                "feature_parent_id": PARENT_ID,
                "ontol_domain_model_id": DOMAIN_ID,
                "ontol_model_id": "M_QUALITY",
                "relation_type": "R_CONTAINS",
                "domain_description": description,
            },
            [],
        )
        print(f"created {code}: {feature_id}")


if __name__ == "__main__":
    main()
