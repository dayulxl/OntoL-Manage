"""场景推演运行时配置查询。"""

from infrastructure.db.db_driver import get_driver


def get_scene_runtime_config(scene_id: str) -> dict:
    """返回场景状态、允许参与推理的图节点和该场景的规则。"""
    driver = get_driver()
    scenes = driver.fetchall_sync(
        "SELECT id, name, enabled FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
        (scene_id,),
    )
    if not scenes:
        raise ValueError("场景不存在或已删除")
    scene = scenes[0]
    node_rows = driver.fetchall_sync(
        "SELECT node_id FROM ontol_scene_node WHERE scene_id=? AND delete_flag='0'",
        (scene_id,),
    )
    rule_rows = driver.fetchall_sync(
        "SELECT rule_name FROM ontol_scene_reasoning_rule WHERE scene_id=? AND delete_flag='0'",
        (scene_id,),
    )
    return {
        "scene": scene,
        "enabled": scene.get("enabled", "1") == "1",
        "node_ids": {str(row["node_id"]) for row in node_rows},
        "rules": [row["rule_name"] for row in rule_rows],
    }
