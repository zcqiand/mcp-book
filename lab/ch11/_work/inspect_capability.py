"""临时探针（_work_ 纪律，非书稿交付件）：SDK 2.3.0 capability 声明面盘点。

输入：无（只读 inspect 本仓 venv 安装的 mcp / mcp_types 包源码与模型）
Output：stdout 读数——构造面 / 注册面 / 信封键名 / 错误码 / 客户端声明开关
是否确定性：是（无网络）
复用提示：一次性盘点，读数入回执 ch11-capability-inspect.txt 后即可删
"""

import inspect
import sys

sys.stdout.reconfigure(encoding="utf-8")

import importlib.metadata as im
from mcp.server import MCPServer
from mcp.server.lowlevel import server as lowlevel_server
from mcp_types import (
    CLIENT_CAPABILITIES_META_KEY,
    CLIENT_INFO_META_KEY,
    PROTOCOL_VERSION_META_KEY,
    MISSING_REQUIRED_CLIENT_CAPABILITY,
    DiscoverResult,
)
import mcp.client.session as client_session

print("mcp dist version:", im.version("mcp"))
print("mcp_types dist version:", im.version("mcp_types"))

print("\n[1] MCPServer.__init__ 参数面（有无 capability 显式声明位）:")
sig = inspect.signature(MCPServer.__init__)
print("  ", [name for name in sig.parameters if name != "self"])

print("\n[2] 默认注册的请求 handler（能力清单的推导来源）:")
probe = MCPServer(name="probe")
print("  ", sorted(probe._lowlevel_server._request_handlers.keys()))

print("\n[3] get_capabilities 推导逻辑（era-honest 分流）:")
src = inspect.getsource(lowlevel_server.Server.get_capabilities)
for line in src.splitlines():
    if "MODERN_PROTOCOL_VERSIONS" in line or "listChanged" in line or "listen_served" in line:
        print("  ", line.strip())

print("\n[4] MODERN_PROTOCOL_VERSIONS 值:")
from mcp.server.lowlevel.server import MODERN_PROTOCOL_VERSIONS
print("  ", MODERN_PROTOCOL_VERSIONS)

print("\n[5] 信封键名常量（每条请求携带的能力协商字段）:")
print("   PROTOCOL_VERSION_META_KEY =", PROTOCOL_VERSION_META_KEY)
print("   CLIENT_INFO_META_KEY =", CLIENT_INFO_META_KEY)
print("   CLIENT_CAPABILITIES_META_KEY =", CLIENT_CAPABILITIES_META_KEY)

print("\n[6] 缺失客户端能力的错误码:")
print("   MISSING_REQUIRED_CLIENT_CAPABILITY =", MISSING_REQUIRED_CLIENT_CAPABILITY)

print("\n[7] Client 构造参数（客户端能力声明的开关位）:")
csig = inspect.signature(client_session.ClientSession.__init__)
print("  ", [name for name in csig.parameters if name != "self"])

print("\n[8] _build_capabilities 的声明条件（逐行）:")
bsrc = inspect.getsource(client_session.ClientSession._build_capabilities)
for line in bsrc.splitlines():
    if "sampling_callback" in line or "elicitation_callback" in line or "list_roots_callback" in line:
        print("  ", line.strip())

print("\n[9] DiscoverResult wire 字段别名（结构性字段 camelCase 双轨口径）:")
for name, field in DiscoverResult.model_fields.items():
    print(f"    {name} -> wire {field.serialization_alias}")
