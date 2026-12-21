"""好/烂 schema 对照实验包（第 12 章示例）。

同一「按样品查检测记录」工具的两版注册面：
- server_pair.query_test_record：好 schema——类型钉死、枚举写进
  Literal、编号格式写进 pattern、必填交 required；
- server_pair.query_record：烂 schema——三个参数全退化成无约束
  形态，字段名还在、语义全靠猜。

run_exp.py 是编排入口（在 mcp-book 仓根运行）：
    .venv/Scripts/python.exe -X utf8 lab/ch12/schema_ab_exp/run_exp.py

实验口径与降级申报：见 run_exp.py 文件头 docstring。
"""
