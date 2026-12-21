# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------

CH32_DIR = Path(__file__).resolve().parent              # lab/ch32
LAB_DIR = CH32_DIR.parent                               # lab
REPO_ROOT = LAB_DIR.parent                              # mcp-book 仓根
PROJECT_DIR = REPO_ROOT.parents[1]                      # xr-know-027 项目根
RECEIPT_PATH = PROJECT_DIR / "_work" / "receipts" / "ch32-combo-receipt.txt"
CH26_SERVER = LAB_DIR / "ch26" / "identity_query_server.py"
CH28_SERVER = LAB_DIR / "ch28" / "tools_ops_health.py"

HOST = "127.0.0.1"
PORT_IDENTITY_PRIMARY = 8320      # 避开在册段 8250-8291 与 ch31 8310/8311
PORT_OPS_PRIMARY = 8321
PORT_IDENTITY_FALLBACK = 8322
PORT_OPS_FALLBACK = 8323

sys.path.insert(0, str(LAB_DIR / "ch26"))
sys.path.insert(0, str(LAB_DIR / "ch28"))
import identity_query_server as idq  # noqa: E402  只读复用其 issue_token/常量
import tools_ops_health as ops       # noqa: E402  只读复用其 issue_token/常量

PROTOCOL_VERSION = idq.PROTOCOL_VERSION       # 2026-07-28，与冻结口径一致
META_PROTOCOL_VERSION = idq.META_PROTOCOL_VERSION
META_CLIENT_INFO = idq.META_CLIENT_INFO
META_CLIENT_CAPABILITIES = idq.META_CLIENT_CAPABILITIES

REQ_TIMEOUT = 15.0