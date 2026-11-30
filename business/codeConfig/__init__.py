"""
编码生成服务
-----------
内部 Python 调用，不走 HTTP。
generateOne(code_config_id) → str
generateBatch(code_config_id, count) → list[str]
"""
from business.tool.dateUtils import DateUtils
from infrastructure.db.db_driver import get_driver


def _getConfig(codeConfigId: str) -> dict | None:
    """从 ontol_code_config 查编码规则。"""
    return get_driver().fetchone_sync(
        "SELECT * FROM ontol_code_config WHERE id=? AND delete_flag='0'",
        (codeConfigId,),
    )


def _getInitVal(cfg: dict) -> int:
    """首次生成时的初始值（seq_start）。未生成过则 current_value=0，返回 seq_start - seq_step。"""
    seq_start = int(cfg.get("seq_start") or 1)
    seq_step = int(cfg.get("seq_step") or 1)
    cv = int(cfg.get("current_value") or 0)
    if cv == 0:
        return seq_start - seq_step
    return cv


def _buildCode(prefix: str, core: str, suffix: str) -> str:
    """拼接 final code。三段都可为空。"""
    return (prefix or "") + core + (suffix or "")


def _formatNow(fmt: str) -> str:
    """把 Python strftime 格式符替换为当前时间。"""
    now = DateUtils.now()
    s = fmt.replace("%Y", now.strftime("%Y"))
    s = s.replace("%y", now.strftime("%y"))
    s = s.replace("%m", now.strftime("%m"))
    s = s.replace("%d", now.strftime("%d"))
    s = s.replace("%H", now.strftime("%H"))
    s = s.replace("%M", now.strftime("%M"))
    s = s.replace("%S", now.strftime("%S"))
    s = s.replace("%f", str(int(now.timestamp() * 1000) % 1000).zfill(3))
    return s


def generateOne(codeConfigId: str) -> str:
    """取一个编码。

    Args:
        codeConfigId: ontol_code_config.id

    Returns:
        生成的编码字符串。
    """
    cfg = _getConfig(codeConfigId)
    if not cfg:
        raise ValueError(f"编码规则不存在: {codeConfigId}")

    code_type = cfg.get("code_type") or "00"
    nd = int(cfg.get("num_digits") or 4)
    seq_step = int(cfg.get("seq_step") or 1)
    prefix = cfg.get("prefix") or ""
    suffix = cfg.get("suffix") or ""

    if code_type == "01":
        fmt = cfg.get("date_format") or "%Y%m%d"
        if fmt == "%Y%m%d":
            core = DateUtils.compact()
        else:
            core = _formatNow(fmt)
        return _buildCode(prefix, core, suffix)

    # 数字 / 序号
    cv = _getInitVal(cfg) + seq_step
    core = str(cv).zfill(nd)
    _updateCv(codeConfigId, 1, seq_step)
    return _buildCode(prefix, core, suffix)


def generateBatch(codeConfigId: str, count: int) -> list[str]:
    """批量取编码。

    Args:
        codeConfigId: ontol_code_config.id
        count: 数量 (>0)
    """
    if count <= 0:
        raise ValueError(f"count 必须 > 0，当前: {count}")

    cfg = _getConfig(codeConfigId)
    if not cfg:
        raise ValueError(f"编码规则不存在: {codeConfigId}")

    code_type = cfg.get("code_type") or "00"
    nd = int(cfg.get("num_digits") or 4)
    seq_step = int(cfg.get("seq_step") or 1)
    prefix = cfg.get("prefix") or ""
    suffix = cfg.get("suffix") or ""

    results = []
    if code_type == "01":
        fmt = cfg.get("date_format") or "%Y%m%d"
        for _ in range(count):
            if fmt == "%Y%m%d":
                core = DateUtils.compact()
            else:
                core = _formatNow(fmt)
            results.append(_buildCode(prefix, core, suffix))
        return results

    # 数字 / 序号 — 本地计数器递增
    cv = _getInitVal(cfg)
    for _ in range(count):
        cv += seq_step
        results.append(_buildCode(prefix, str(cv).zfill(nd), suffix))

    _updateCv(codeConfigId, count, seq_step)
    return results


def _updateCv(codeConfigId: str, count: int, seq_step: int) -> None:
    """递增 current_value。"""
    get_driver().execute_sync(
        "UPDATE ontol_code_config SET current_value = current_value + ?, update_time=? WHERE id=?",
        (count * seq_step, DateUtils.now(), codeConfigId),
    )
