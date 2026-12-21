    @server.tool()
    def get_check_catalog() -> list[dict[str, Any]]:
        """自检项清单与分级口径申报：七项（工具面 5 + 编排面 2）逐项对冻结锚。"""
        catalog = [
            {"item": "protocol_gate", "face": "编排面", "check": "MCP 端点自举 tools/list 可达",
             "grading": "fail：端点不可达", "anchor": "saas app.py create_app 装配面"},
            {"item": "health_probe", "face": "编排面", "check": "/health 匿名 200 纯探针、无 body",
             "grading": "fail：探针非 200 或带 body", "anchor": "saas app.py /health L137-141"},
        ]
        for fn in IN_TOOL_ITEMS:
            catalog.append({"item": fn.__name__.replace("_run_item_", ""), "face": "工具面",
                            "check": (fn.__doc__ or "").split("：", 1)[-1].split("（")[0],
                            "grading": "fail：核心断言破" if fn not in (_run_item_audit,) else "warn：非核心异常",
                            "anchor": "见 run_health_check 读数"})
        return catalog