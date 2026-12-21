#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ch30 双仓对照走查（xr-know-027《MCP 书》开产前置实测臂）

用途:
    对 saas / lab 两座冻结案例仓做 tag 态只读静态走查, 按六维逐一取数并判定,
    汇总写入走查回执, 作为 ch30 收官对照章的独有素材证据件。

输入:
    saas 仓 = D:\\qiand-life\\1-projects\\xr-code-suite\\output\\saas-identity-platform-fastapi
              tag = v0.1.9-20261102
    lab 仓  = D:\\qiand-life\\1-projects\\xr-code-suite\\output\\lab-management-system-fastapi
              tag = v0.1.6-20261210
    全部取数面 = git tag 态 (git show / git grep / git ls-tree / git rev-parse),
    与任务卡一致; 预期只是假设, 读数与预期不符时如实申报。

Output:
    D:\\qiand-life\\1-projects\\xr-knowledge-suite\\output\\xr-know-027\\_work\\receipts\\ch30-dual-walkthrough.txt
    退出码: 0=全部维度取数成功且判定成立; 1=有维度判定不成立; 2=取数失败

实测日: 2026-12-21

只读声明:
    本脚本对两仓仅执行 git 只读子命令 (rev-parse / show / grep / ls-tree),
    不读写两仓工作树任何文件, 不 commit / checkout / stash / clean,
    两仓工作树零触碰。本章 exec code_requirements.type=none
    (零新代码清单 / 零服务 / 零端口), 无任何端口占用。
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date

SAAS_REPO = r"D:\qiand-life\1-projects\xr-code-suite\output\saas-identity-platform-fastapi"
LAB_REPO = r"D:\qiand-life\1-projects\xr-code-suite\output\lab-management-system-fastapi"
SAAS_TAG = "v0.1.9-20261102"
LAB_TAG = "v0.1.6-20261210"

RECEIPT_PATH = (
    r"D:\qiand-life\1-projects\xr-knowledge-suite\output"
    r"\xr-know-027\_work\receipts\ch30-dual-walkthrough.txt"
)

SAAS_PKG = "src/saas_identity_platform_fastapi"
LAB_PKG = "src/lab_management_system_fastapi"

# 回执转录上限: 只转录命中样例, 但总数如实申报 (非位置表述, 防下游按行号断言漂移)
MAX_SAMPLE_LINES = 12

_env = dict(os.environ, GIT_PAGER="cat", GIT_OPTIONAL_LOCKS="0")


def run_git(repo: str, args: list[str]) -> tuple[int, str]:
    """执行 git 只读命令, 返回 (returncode, utf-8 解码输出)。

    core.quotePath=false 防止非 ASCII 路径被转成八进制转义导致读数失真;
    grep 返回码 1 (无命中) 是合法读数而非取数失败, 由调用方区分。
    """
    cmd = ["git", "-C", repo, "-c", "core.quotePath=false"] + args
    proc = subprocess.run(
        cmd, capture_output=True, env=_env, encoding="utf-8", errors="replace"
    )
    if proc.stderr.strip():
        # stderr 仅在非 grep-无命中场景才有意义, 原样带回供判定
        return proc.returncode, proc.stdout + "\n[stderr] " + proc.stderr.strip()
    return proc.returncode, proc.stdout


def hit_files(out: str, tag: str) -> list[str]:
    """git grep <tag> 输出行形如 tag:路径:行号:内容, 剥掉 tag 前缀后取路径列。

    直接 split(":") 首列只会得到 tag 名 (首跑实锤), 必须先剥前缀再取路径。
    """
    prefix = tag + ":"
    return sorted({
        line[len(prefix):].split(":", 1)[0]
        for line in out.splitlines()
        if line.startswith(prefix)
    })


class Walk:
    """收集逐维结果, 结束时统一渲染回执。status: ok / mismatch / fail"""

    def __init__(self) -> None:
        self.dims: list[dict] = []

    def add(self, dim_no: str, cmd_desc: str, reading: list[str], verdict: str) -> None:
        self.dims.append(
            {"no": dim_no, "cmd": cmd_desc, "reading": reading, "verdict": verdict}
        )

    def render(self) -> str:
        lines: list[str] = []
        lines.append("=== ch30 双仓对照走查回执 ===")
        lines.append(f"走查日期: {date.today().isoformat()}")
        lines.append(f"saas 仓: {SAAS_REPO} @ {SAAS_TAG}")
        lines.append(f"lab 仓:  {LAB_REPO} @ {LAB_TAG}")
        lines.append(
            "方法声明: 全部证据取 git tag 态 (git show / git grep / git ls-tree),"
            " 两仓工作树零触碰 (ch29 判例: worktree 有 tag 后实差, 禁读现态)。"
        )
        lines.append(
            "零端口占用申报: 本章 exec code_requirements.type=none,"
            " 零服务零端口, 本次走查未启动任何进程服务。"
        )
        lines.append("")
        for d in self.dims:
            lines.append(
                f"[{d['no']}] 判定: {d['verdict']} | 命令: {d['cmd']}"
            )
            for r in d["reading"]:
                lines.append(f"  {r}")
            lines.append("")
        return "\n".join(lines)


def fmt_hits(out: str, what: str) -> tuple[list[str], int]:
    """把 grep 输出整理为申报行: 总命中数 + 受限转录。"""
    raw = [l for l in out.splitlines() if l.strip()]
    total = len(raw)
    lines = [f"{what}: 共 {total} 行命中"]
    if total == 0:
        lines.append(f"{what}: (零命中)")
    else:
        shown = raw[:MAX_SAMPLE_LINES]
        lines.append(
            f"{what}: 其中 {len(shown)} 行转录如下 (非位置截取, 仅样例):"
        )
        lines.extend(f"    {l}" for l in shown)
    return lines, total


def main() -> int:
    w = Walk()
    had_fail = False  # 任一维取数失败 → exit 2
    had_mismatch = False  # 取数成功但判定不成立 → exit 1

    # ---- tag 存在性前置验证 (取数失败即整体走查不可信) ----
    tags = {"saas": (SAAS_REPO, SAAS_TAG), "lab": (LAB_REPO, LAB_TAG)}
    tag_ok = True
    for name, (repo, tag) in tags.items():
        rc, out = run_git(repo, ["rev-parse", "--verify", f"{tag}^{{commit}}"])
        if rc != 0:
            w.add(
                "DIM-0",
                f"git -C {name} rev-parse --verify {tag}^{{commit}}",
                [f"tag 解析失败: rc={rc} {out.strip()[:200]}"],
                "取数失败",
            )
            tag_ok = False
    if not tag_ok:
        receipt = w.render() + f"\nEXIT: 2 (tag 取数失败)\n"
        os.makedirs(os.path.dirname(RECEIPT_PATH), exist_ok=True)
        with open(RECEIPT_PATH, "w", encoding="utf-8", newline="\n") as f:
            f.write(receipt)
        print(receipt)
        return 2

    def grep_tag(repo: str, tag: str, pathspec: str, pats: list[str], desc: str):
        """tag 态 grep, 返回 (成功?, 输出文本)。rc=1 且空输出 = 无命中, 属成功。"""
        args = ["grep", "-n", "-i", "-I"]
        for p in pats:
            args += ["-e", p]
        args += [tag, "--", pathspec]
        rc, out = run_git(repo, args)
        ok = rc == 0 or (rc == 1 and out.strip() == "")
        if not ok:
            return False, f"git grep rc={rc}: {out.strip()[:300]}"
        return True, out

    # ---- DIM-1 bcrypt 仓间差异 ----
    pyproject = {}
    for name, repo, tag in (("saas", SAAS_REPO, SAAS_TAG), ("lab", LAB_REPO, LAB_TAG)):
        rc, out = run_git(repo, ["show", f"{tag}:pyproject.toml"])
        if rc != 0:
            w.add("DIM-1", f"git -C {name} show {tag}:pyproject.toml",
                  [f"取数失败: rc={rc} {out.strip()[:200]}"], "取数失败")
            had_fail = True
        else:
            pyproject[name] = out
    if len(pyproject) == 2:
        reading: list[str] = []
        verdict = "成立"
        saas_bcrypt = [l.strip() for l in pyproject["saas"].splitlines() if "bcrypt" in l]
        lab_bcrypt = [l.strip() for l in pyproject["lab"].splitlines() if "bcrypt" in l]
        reading.append(f"saas pyproject bcrypt 声明行: 共 {len(saas_bcrypt)} 行")
        reading.extend(f"    {l}" for l in saas_bcrypt)
        reading.append(f"lab pyproject bcrypt 声明行: 共 {len(lab_bcrypt)} 行"
                       + (" (零命中)" if not lab_bcrypt else ""))
        reading.extend(f"    {l}" for l in lab_bcrypt)
        # 预期: saas 有 bcrypt==4.3.0 级声明, lab 无
        ok_saas = any("bcrypt" in l and "==" in l for l in saas_bcrypt)
        ok_lab = len(lab_bcrypt) == 0
        if not (ok_saas and ok_lab):
            verdict = "不成立"
            had_mismatch = True
            if not ok_saas:
                reading.append("与预期不符: saas pyproject 未检出 bcrypt== 级声明 (如实申报)")
            if not ok_lab:
                reading.append("与预期不符: lab pyproject 检出 bcrypt 声明 (如实申报)")
        # src 面 grep 交叉验证
        for name, repo, tag, expect_hits in (
            ("saas", SAAS_REPO, SAAS_TAG, True),
            ("lab", LAB_REPO, LAB_TAG, False),
        ):
            ok, out = grep_tag(repo, tag, "src/", ["bcrypt"], f"git grep bcrypt ({name} src)")
            if not ok:
                reading.append(f"src grep 取数失败 ({name}): {out[:200]}")
                had_fail = True
                verdict = "取数失败"
                continue
            lines, total = fmt_hits(out, f"{name} src grep bcrypt")
            reading.extend(lines)
            if expect_hits and total == 0:
                verdict = "不成立"
                had_mismatch = True
                reading.append("与预期不符: saas src 零 bcrypt 命中 (如实申报)")
            if (not expect_hits) and total > 0:
                verdict = "不成立"
                had_mismatch = True
                reading.append("与预期不符: lab src 有 bcrypt 命中 (如实申报)")
        w.add("DIM-1", "git show <tag>:pyproject.toml + git grep -n -i -e bcrypt <tag> -- src/", reading, verdict)

    # ---- DIM-2 IdP/身份出站差异 ----
    reading = []
    verdict = "成立"
    ok, out = grep_tag(LAB_REPO, LAB_TAG, "src/", ["oauth", "sso"], "lab grep oauth/sso")
    if not ok:
        reading.append(f"lab oauth/sso grep 取数失败: {out[:200]}")
        had_fail = True
        verdict = "取数失败"
    else:
        files = hit_files(out, LAB_TAG)
        lines, total = fmt_hits(out, "lab src grep -i oauth|sso")
        reading.extend(lines)
        reading.append(f"lab 命中文件 ({len(files)} 个): {', '.join(files) or '(无)'}")
        if total == 0:
            verdict = "不成立"
            had_mismatch = True
            reading.append("与预期不符: lab 零 oauth/sso 命中 (如实申报)")
    ok, out = grep_tag(SAAS_REPO, SAAS_TAG, "src/", ["JwtIssuer"], "saas grep JwtIssuer")
    if not ok:
        reading.append(f"saas JwtIssuer grep 取数失败: {out[:200]}")
        had_fail = True
        verdict = "取数失败"
    else:
        files = hit_files(out, SAAS_TAG)
        lines, total = fmt_hits(out, "saas src grep JwtIssuer")
        reading.extend(lines)
        reading.append(f"saas 命中文件 ({len(files)} 个): {', '.join(files) or '(无)'}")
        if total == 0:
            verdict = "不成立"
            had_mismatch = True
            reading.append("与预期不符: saas 零 JwtIssuer 命中 (如实申报)")
    # lab 本地无密码校验复核: 预期零命中; 命中也不改判定只如实申报
    ok, out = grep_tag(LAB_REPO, LAB_TAG, "src/",
                       ["hashpw", "checkpw", "verify_password", "password_hash"],
                       "lab grep 密码校验词面")
    if not ok:
        reading.append(f"lab 密码校验词面 grep 取数失败: {out[:200]}")
        had_fail = True
        verdict = "取数失败"
    else:
        lines, total = fmt_hits(out, "lab src grep hashpw|checkpw|verify_password|password_hash")
        reading.extend(lines)
        reading.append(
            "预期=零命中(本地无密码校验); 本读数仅如实申报, 不因命中翻转本维判定"
        )
    w.add("DIM-2", "git grep -n -i -e oauth -e sso (lab) / -e JwtIssuer (saas) / 密码校验词面 (lab) @tag -- src/", reading, verdict)

    # ---- DIM-3 审计面: saas 预期零命中 ----
    ok, out = grep_tag(SAAS_REPO, SAAS_TAG, "src/", ["audit", "审计"], "saas grep audit/审计")
    if not ok:
        w.add("DIM-3", "git grep -n -i -e audit -e 审计 v0.1.9-20261102 -- src/",
              [f"取数失败: {out[:200]}"], "取数失败")
        had_fail = True
    else:
        lines, total = fmt_hits(out, "saas src grep -i audit|审计")
        verdict = "成立" if total == 0 else "不成立"
        if total > 0:
            had_mismatch = True
            lines.append("与预期不符: saas src 检出审计词面, R27-01「saas 仓无审计模块」申报需复核 (如实申报)")
        else:
            lines.append("复核通过: 支撑 R27-01 申报「saas 仓无审计模块」(tag 态零命中)")
        w.add("DIM-3", "git grep -n -i -e audit -e 审计 v0.1.9-20261102 -- src/", lines, verdict)

    # ---- DIM-4 租户面 ----
    reading = []
    verdict = "成立"
    ok, out = grep_tag(SAAS_REPO, SAAS_TAG, "src/", ["tenant"], "saas grep tenant")
    if not ok:
        reading.append(f"saas tenant grep 取数失败: {out[:200]}")
        had_fail = True
        verdict = "取数失败"
    else:
        files = hit_files(out, SAAS_TAG)
        reading.append(f"saas src grep -i tenant: 共 {len(out.splitlines())} 行命中, "
                       f"{len(files)} 个文件")
        rep = [f for f in files if f.endswith(("entities.py", "security.py"))]
        reading.append(f"代表文件 (entities/security): {', '.join(rep) or '(未检出)'}")
        reading.append(f"全部命中文件: {', '.join(files) or '(无)'}")
    ok, out = grep_tag(LAB_REPO, LAB_TAG, "src/", ["tenant"], "lab grep tenant")
    if not ok:
        reading.append(f"lab tenant grep 取数失败: {out[:200]}")
        had_fail = True
        verdict = "取数失败"
    else:
        lines, total = fmt_hits(out, "lab src grep -i tenant")
        reading.extend(lines)
        lab_files = hit_files(out, LAB_TAG)
        reading.append(f"lab 命中文件 ({len(lab_files)} 个): {', '.join(lab_files) or '(无)'}")
        reading.append("lab 预期=零命中; 读数与预期相符" if total == 0
                       else "lab 与预期不符: 有 tenant 命中 (如实申报)")
        if total > 0:
            verdict = "不成立"
            had_mismatch = True
    w.add("DIM-4", "git grep -n -i -e tenant <tag> -- src/ (两仓)", reading, verdict)

    # ---- DIM-5 写面闸与事务面 ----
    reading = []
    verdict = "成立"
    # saas: 先 ls-tree 定位 security.py 确切路径, 再 show 核词面
    rc, out = run_git(SAAS_REPO, ["ls-tree", "-r", "--name-only", SAAS_TAG, "src/"])
    sec_paths = [l for l in out.splitlines() if l.endswith("security.py")] if rc == 0 else []
    if rc != 0:
        reading.append(f"saas ls-tree 取数失败: rc={rc}")
        had_fail = True
        verdict = "取数失败"
    elif not sec_paths:
        reading.append("与预期不符: saas tag 树 src/ 下未定位到 security.py (如实申报)")
        verdict = "不成立"
        had_mismatch = True
    else:
        for sp in sec_paths:
            rc2, content = run_git(SAAS_REPO, ["show", f"{SAAS_TAG}:{sp}"])
            if rc2 != 0:
                reading.append(f"git show {sp} 取数失败: rc={rc2}")
                had_fail = True
                verdict = "取数失败"
                continue
            has_gate = "verify_path_tenant" in content
            has_403 = ("403" in content) or ("Forbidden" in content)
            reading.append(
                f"{sp}: verify_path_tenant={'在位' if has_gate else '缺席'}, "
                f"403/Forbidden 词面={'在位' if has_403 else '缺席'}"
            )
            if not (has_gate and has_403):
                verdict = "不成立"
                had_mismatch = True
    # lab: impl 层 samples_impl.py 在位确认
    rc, out = run_git(LAB_REPO, ["ls-tree", "-r", "--name-only", LAB_TAG, "src/"])
    if rc != 0:
        reading.append(f"lab ls-tree 取数失败: rc={rc}")
        had_fail = True
        verdict = "取数失败"
    else:
        si = [l for l in out.splitlines() if l.endswith("samples_impl.py")]
        reading.append(f"lab samples_impl.py: {', '.join(si) or '(未检出)'}")
        if not si:
            verdict = "不成立"
            had_mismatch = True
            reading.append("与预期不符: lab tag 树未检出 samples_impl.py (如实申报)")
        else:
            reading.append("确认: lab 写面事务承载文件在位 (impl 层)")
    w.add("DIM-5", "git ls-tree -r <tag> -- src/ + git show <tag>:<security.py>", reading, verdict)

    # ---- DIM-6 部署面 ----
    reading = []
    verdict = "成立"
    for name, repo, tag, port in (("saas", SAAS_REPO, SAAS_TAG, "5107"),
                                  ("lab", LAB_REPO, LAB_TAG, "5207")):
        rc, out = run_git(repo, ["show", f"{tag}:Dockerfile"])
        if rc != 0:
            reading.append(f"{name} Dockerfile 取数失败: rc={rc} {out.strip()[:200]}")
            had_fail = True
            verdict = "取数失败"
            continue
        expose_lines = [l.strip() for l in out.splitlines()
                        if l.strip().upper().startswith("EXPOSE")]
        hit = any(port in l for l in expose_lines)
        reading.append(f"{name} Dockerfile EXPOSE 行: {expose_lines or '(无 EXPOSE 行)'}; "
                       f"{port} {'在位' if hit else '缺席'}")
        if not hit:
            verdict = "不成立"
            had_mismatch = True
            reading.append(f"与预期不符: {name} Dockerfile 未检出 EXPOSE {port} (如实申报)")
    w.add("DIM-6", "git show <tag>:Dockerfile", reading, verdict)

    # ---- 回执渲染与落盘 ----
    if had_fail:
        exit_code = 2
    elif had_mismatch:
        exit_code = 1
    else:
        exit_code = 0
    receipt = w.render()
    receipt += f"\nEXIT: {exit_code}\n"
    os.makedirs(os.path.dirname(RECEIPT_PATH), exist_ok=True)
    with open(RECEIPT_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(receipt)
    print(receipt)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
