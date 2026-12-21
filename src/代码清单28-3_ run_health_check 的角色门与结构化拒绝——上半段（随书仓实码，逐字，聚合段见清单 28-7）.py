    @server.tool()
    def run_health_check() -> dict[str, Any]:
        """一句话巡检：五项自检项逐项执行，按 ok/warn/fail 分级汇总（受控演示数据）。

        Returns:
            overall: ok / warn / fail（fail > warn > ok 就低不就高）
            items: 逐项 {item, status, detail, anchor}
        """
        ctx = get_context()
        member = _ops_member(ctx)
        if member is None or "ops" not in member["roles"]:
            # 运维面角色判定：最小权限（ch14 定义位）——巡检面只授 ops 角色，
            # 拒绝读数结构化返回（SDK 异常不透传，沿 ch27 口径）
            return {"denied": True, "reason": "role-not-authorized",
                    "detail": f"{ctx.client_id} 无 ops 角色，巡检面拒绝"}
        # 【省略 28-A】分级聚合与读数组装四行（items/graded/overall/return），见清单 28-7