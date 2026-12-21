# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[3]          # mcp-book 仓根
BENCH_DIR = Path(__file__).resolve().parent
CH28_DIR = BENCH_DIR.parents[1] / "ch28"
PROJECT_DIR = REPO_ROOT.parents[1]                        # xr-know-027 项目根
RECEIPT_PATH = PROJECT_DIR / "_work" / "receipts" / "ch31-bench-receipt.txt"
RESULTS_DIR = BENCH_DIR / "_work"

sys.path.insert(0, str(CH28_DIR))
import tools_ops_health as ops  # noqa: E402  压测对象模块（只读，供直测工具子函数）

HOST = ops.HOST  # 127.0.0.1
PORT_PRIMARY = 8310   # 避开在册段 8250-8291 与 ch09 8210
PORT_FALLBACK = 8311
PROTOCOL_VERSION = ops.PROTOCOL_VERSION
META_PROTOCOL_VERSION = ops.META_PROTOCOL_VERSION
META_CLIENT_INFO = ops.META_CLIENT_INFO
META_CLIENT_CAPABILITIES = ops.META_CLIENT_CAPABILITIES

N_MAIN = 200        # L2 主档每档请求总数
N_LIST = 100        # L1 对照档每档请求总数
N_HEALTH = 200      # L0 对照档每档请求总数
CONC_MAIN = [1, 4, 8, 16]
CONC_CTRL = [1, 8]
REQ_TIMEOUT = 10.0

def envelope() -> dict:
    """modern 请求 params._meta 信封（键名字面与 ch28 raw_post 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "ch31-bench", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }

def base_headers(token: str, method: str, name: str | None = None) -> dict:
    """MCP-Method 头为 ch28 raw_post 体例（缺它本 SDK 实测 400，首跑实锤）；
    tools/call 须另带 mcp-name 头与 body 的 name 一致（缺它 -32020，二跑实锤）。"""
    return {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        **({"mcp-name": name} if name is not None else {}),
        "Authorization": f"Bearer {token}",
    }