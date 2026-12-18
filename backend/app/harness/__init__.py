"""MerchFlow V3.0 Agent Harness 运行、质检与评测基座包

包含三大核心子系统：
- verifier / repairLoop : 模块 A — 6 维确定性工程质检器与 Generate → Verify → Repair 自愈闭环
- mcpServer / cli       : 模块 B — 标准 JSON-RPC 2.0 MCP Server（stdio & HTTP）与 merchflow CLI
- evalHarness           : 模块 C — 多模型端到端自动化评测对比与 Markdown 报告生成器
"""
