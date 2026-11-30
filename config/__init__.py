"""项目配置 — 统一配置目录。

所有配置文件集中在此目录：
    .env / .env.example     — 环境变量（密钥/连接/日志级别）
    settings.py             — Pydantic Settings 类（字段定义 + 默认值）
    models.yaml             — LLM/Embedding/Vision 等模型注册表
    mcp_servers.json        — MCP 服务器列表（可选，不存在时跳过）
"""
