"""
更新记录业务域 — 模型修改 / 副本调整 / 管道修改 / 管道画布变更
------------------------------------------------------------
供其他模块内部调用，不走 HTTP。

    from business.updateLog import (
        insert_model_change, insert_cope_change,
        insert_pipeline_change, insert_pipeline_canvas_change,
    )
"""

from business.updateLog.modelChangeService import insert_model_change
from business.updateLog.copeChangeService import insert_cope_change
from business.updateLog.pipelineChangeService import insert_pipeline_change
from business.updateLog.pipelineCanvasChangeService import insert_pipeline_canvas_change
