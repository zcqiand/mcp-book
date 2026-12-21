# ---------------------------------------------------------------------------
# 异步压测核心
# ---------------------------------------------------------------------------

async def level_run(client: httpx.AsyncClient, url: str, headers: dict,
                    make_payload, conc: int, n_total: int) -> tuple[list[float], list[str], float]:
    """conc 个 worker 分摊 n_total 个请求；返回 (延迟ms列表, 错误列表, 墙钟秒)。"""
    lat: list[float] = []
    errs: list[str] = []
    base = n_total // conc
    rem = n_total % conc
    counts = [base + (1 if i < rem else 0) for i in range(conc)]

    async def worker(count: int) -> None:
        for _ in range(count):
            t0 = time.perf_counter()
            try:
                r = await client.post(url, json=make_payload(), headers=headers)
                dt = (time.perf_counter() - t0) * 1000
                if r.status_code != 200:
                    errs.append(f"http-{r.status_code}|{dt:.1f}ms")
                else:
                    body = r.json()
                    if "error" in body or body.get("result", {}).get("isError"):
                        errs.append(f"rpc-error|{dt:.1f}ms")
                    else:
                        lat.append(dt)
            except Exception as exc:  # 超时/连接类如实记录不禁报
                dt = (time.perf_counter() - t0) * 1000
                errs.append(f"{type(exc).__name__}|{dt:.1f}ms")

    t_start = time.perf_counter()
    await asyncio.gather(*(worker(c) for c in counts))
    wall = time.perf_counter() - t_start
    return lat, errs, wall