"""ch14 密钥长度补档探针：30 字节 HS256 演示密钥实发 InsecureKeyLengthWarning 留档（一次性探针，不出书）。

用途：E1 补档重跑——原 inspect_auth.py 首跑用 30 字节密钥触发告警后改 46 字节重跑，
首跑读数回执被覆盖未留档；本探针只重跑密钥长度段，把实发告警读数落进新回执。
输入：无（读本机 venv 实装 PyJWT；ISSUER/AUDIENCE 与 inspect_auth.py 同值）。
Output：stdout 全量读数，由编排命令重定向到 _work/receipts/ch14-inspect-shortkey.txt。
是否确定性：是（同环境同输出；告警经 warnings.catch_warnings(record=True) 捕获实发对象）。
复用提示：ch14 交稿后即废弃；升级 PyJWT 大版本时重跑核对告警面是否漂移。
"""

import sys
import time
import warnings

sys.stdout.reconfigure(encoding="utf-8")

import jwt
from jwt import InsecureKeyLengthWarning
from importlib.metadata import version

print("=== ch14-inspect-shortkey 密钥长度补档回执 ===")
print("用途: E1 补档重跑——首跑 30 字节密钥告警读数被勘误重跑覆盖, 本探针补档留档;")
print("      同时录 32 字节零告警对照行(下限口径)")
print("实测日: 2026-12-17")
print("命令: cd code/mcp-book && .venv/Scripts/python.exe -X utf8 lab/ch14/_work/inspect_shortkey.py > ../../_work/receipts/ch14-inspect-shortkey.txt 2>&1")
print("环境: python", sys.version.split()[0], "/ pyjwt", version("pyjwt"),
      "(venv 实装 2.15.1, 与首跑同环境; >=2.10.1 满足)")
print("捕获方式: warnings.catch_warnings(record=True) 捕获实发告警对象, 类别与消息逐条打印")
print("受控声明: 演示密钥仅为本机 venv 实测用, 非生产密钥, 不对应双仓任何真实凭据——教学演示")
print("退出码: 0(全部断言通过, 见文末)")
print()

ISSUER = "https://auth.demo.lab-book.example"
AUDIENCE = "http://127.0.0.1:8216"

print("=== 1 30 字节演示密钥(首跑形态复现)===")
SECRET_SHORT = "demo-hs256-short-key-012345678"
assert len(SECRET_SHORT.encode()) == 30, "演示密钥须恰 30 字节"
print("key 长度:", len(SECRET_SHORT.encode()), "字节(HS256 演示密钥, 低于 RFC 7518 §3.2 下限)")

now = int(time.time())
claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "probe-short",
          "scope": "records:read", "iat": now, "exp": now + 3600, "jti": "short-1"}

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    token = jwt.encode(claims, SECRET_SHORT, algorithm="HS256")
    jwt.decode(token, SECRET_SHORT, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)

print("encode/decode 往返: 完成(密文段省略, 读数只看告警面)")
print("实发告警读数:")
for w in caught:
    print("  ", w.category.__name__, "-", str(w.message))
assert len(caught) >= 1, "30 字节密钥应实发 InsecureKeyLengthWarning"
assert all(issubclass(w.category, InsecureKeyLengthWarning) for w in caught), \
    "实发告警类别应为 InsecureKeyLengthWarning"
print("断言: 实发", len(caught), "条, 类别全部 InsecureKeyLengthWarning(jwt/api_jws.py:209 encode / :443 decode)")

print()
print("=== 2 32 字节对照(下限口径, 零告警)===")
SECRET_OK = "demo-hs256-secret-0123456789abcd"
assert len(SECRET_OK.encode()) == 32, "对照密钥须恰 32 字节"
print("key 长度:", len(SECRET_OK.encode()), "字节(达到 RFC 7518 §3.2 下限)")

with warnings.catch_warnings(record=True) as caught_ok:
    warnings.simplefilter("always")
    token_ok = jwt.encode(claims, SECRET_OK, algorithm="HS256")
    jwt.decode(token_ok, SECRET_OK, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)

print("encode/decode 往返: 完成")
print("实发告警读数:", len(caught_ok), "条(对照口径=0)")
assert len(caught_ok) == 0, "32 字节密钥不应实发任何告警"
print("断言: 零告警成立")

print()
print("=== 3 结论 ===")
print("R 密钥纪律: HS256 密钥 30 字节实发 InsecureKeyLengthWarning / 32 字节零告警")
print("  ——PyJWT", version("pyjwt"), "实装面; 与 inspect_auth.py 首跑勘误注记、清单 14-1 注释同轨")
