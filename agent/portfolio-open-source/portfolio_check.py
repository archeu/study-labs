"""开源前体检：用陌生人的眼光看一个目录，能不能 30 分钟跑起来、20 分钟看懂取舍、有没有不该公开的东西。

    python3 portfolio-open-source/portfolio_check.py <目录>

只用标准库。密钥扫描只打印“哪次提交、哪个文件、哪一类”，不打印密钥本身。
"""

import re
import subprocess
import sys
from pathlib import Path

SECRET = {
    "Anthropic key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "OpenAI 风格 key": re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "私钥": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}
BIG = 5 * 2**20


def first_shell_block(readme: str, within_lines: int = 80) -> list[str] | None:
    """前 80 行里第一个 bash / sh / console 代码块里的命令（去掉空行和注释）。示例输出块不算。"""
    inside, keep, block = False, False, []
    for ln in readme.splitlines()[:within_lines]:
        fence = ln.strip()
        if fence.startswith("```"):
            if inside:
                if keep:
                    return [b for b in block if b.strip() and not b.strip().startswith("#")]
                inside, block = False, []
                continue
            inside, keep = True, fence[3:].strip().lower() in ("bash", "sh", "shell", "console")
            continue
        if inside:
            block.append(ln)
    return None


def git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else ""


def check(root: Path) -> list[tuple[bool, str, str]]:
    res = []
    readme = next((p for p in (root / "README.md", root / "README") if p.is_file()), None)
    text = readme.read_text(encoding="utf-8", errors="replace") if readme else ""
    block = first_shell_block(text) if text else None
    res.append((bool(block) and len(block) <= 5, "README 前 80 行有快速开始，命令不超过 5 条",
                "没有 README" if not text else ("前 80 行没有 bash 代码块" if block is None else f"第一个 bash 块 {len(block)} 条命令")))
    lic = [p.name for p in root.glob("LICENSE*")]
    res.append((bool(lic), "有许可证", ", ".join(lic) or "没有 LICENSE：别人法律上只能看，不能用"))
    locks = [n for n in ("uv.lock", "poetry.lock", "package-lock.json", "pnpm-lock.yaml") if (root / n).is_file()]
    res.append((bool(locks), "依赖锁定", ", ".join(locks) or "没有锁文件：半年后别人装到的依赖版本和你不一样"))
    one = [n for n in ("Makefile", "compose.yaml", "docker-compose.yml", "justfile") if (root / n).is_file()]
    if not one and block is not None and len(block) == 1:
        one = ["README 里一行命令"]
    res.append((bool(one), "一条命令拉起演示", ", ".join(one) or "没有 Makefile / compose：要读完 README 自己拼命令"))
    env = (root / ".env.example").is_file() or re.search(r"(不需要|无需|不用).{0,10}(key|密钥)|no api key|--replay", text, re.I)
    res.append((bool(env), "陌生人不用你的 key 也能跑演示", (".env.example" if (root / ".env.example").is_file() else "README 写明了") if env else "没写清要不要 key、要哪些"))
    arch = list(root.glob("ARCHITECTURE.md")) + list(root.glob("docs/architecture*"))
    res.append((bool(arch), "架构文档", ", ".join(str(p.relative_to(root)) for p in arch) or "没有"))
    adrs = list(root.glob("docs/adr/*.md")) + list(root.glob("docs/decisions/*.md"))
    res.append((len(adrs) >= 3, "至少 3 篇设计取舍（ADR）", f"{len(adrs)} 篇"))
    ev = list(root.glob("EVAL_REPORT.md")) + list(root.glob("docs/eval*"))
    res.append((bool(ev), "评测报告", ", ".join(str(p.relative_to(root)) for p in ev) or "没有：说“效果很好”没人信"))
    ci = list(root.glob(".github/workflows/*.y*ml"))
    res.append((bool(ci), "CI", f"{len(ci)} 个 workflow" if ci else "没有：别人不知道 main 分支现在能不能过测试"))

    tracked = git(root, "ls-files", "-z", ".").split("\0")
    big = [f for f in tracked if f and (root / f).is_file() and (root / f).stat().st_size > BIG]
    res.append((not big, "没有超过 5 MB 的文件进仓库", ", ".join(big[:3]) or "无"))
    hits = {}
    commit = current = None
    for ln in git(root, "log", "-p", "--all", "--no-color", "--format=@@commit %h", "--", ".").splitlines():
        if ln.startswith("@@commit "):
            commit = ln.split()[1]
        elif ln.startswith("+++ b/"):
            current = ln[6:]
        elif ln.startswith("+") and not ln.startswith("+++"):
            for kind, pat in SECRET.items():
                if pat.search(ln):
                    hits.setdefault((kind, current), commit)
    res.append((not hits, "git 历史里没有密钥（含已删除的）",
                "；".join(f"{k} 在 {f}（提交 {c}）" for (k, f), c in list(hits.items())[:5]) or f"扫了 {len(SECRET)} 类模式，0 处"))
    return res


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    res = check(root)
    print(f"体检：{root.name}")
    for ok, what, detail in res:
        print(f"  {'✓' if ok else '✗'} {what:<22} {detail}")
    print(f"  合计 {sum(ok for ok, _, _ in res)}/{len(res)}")


if __name__ == "__main__":
    main()
