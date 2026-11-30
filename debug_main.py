"""VSCode 调试入口 — 直接在 debugger 主进程启动 uvicorn，避免子进程断点丢失。"""
import uvicorn
uvicorn.run("gateway.app:app", host="0.0.0.0", port=8000)
