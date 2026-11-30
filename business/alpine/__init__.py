"""
Alpine 通用组件后端服务
====================
为前端 alpineGrid / alpineForm 提供通用 JSON API。

使用方式:
    from business.alpine import alpineService
    svc = alpineService()
    rows = svc.list_table("ontol_llm_config", page=0, page_size=20)
"""

from business.alpine.alpineService import AlpineService, create_service

__all__ = ["AlpineService", "create_service"]
