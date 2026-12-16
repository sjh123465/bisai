"""代码沙箱执行服务 — 双模式：Docker 强隔离 / subprocess 兜底

模式由 .env 的 SANDBOX_MODE 控制：
  - docker:     强制 Docker（不可用则报错）
  - subprocess: 直接本机执行（Windows Demo 默认）
  - auto:       检测到 Docker 可用就用 Docker，否则降级 subprocess
Docker 隔离参数：无网络、128MB 内存、0.5 CPU、64 进程数上限、只读挂载。
"""
import subprocess
import sys
import os
import shutil
import tempfile
import hashlib
from typing import Optional
from dataclasses import dataclass
from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("sandbox")

# 单次提交与单路输出的硬上限，避免大代码/死循环打印拖垮进程
MAX_SOURCE_CHARS = 20_000
MAX_OUTPUT_CHARS = 20_000
# 判题用例上限：判分接口对未登录用户开放，防止被当作压测/爆破入口
MAX_TEST_CASES = 20
MAX_CASE_CHARS = 4_000
# 子进程隔离参数（3.11+）：
#   -s 不加载用户 site-packages（不继承本机 pip 包）
#   -P 不把脚本所在目录加入 sys.path（无法 import 仓库里的模块）
#   -B 不写 .pyc
# 注意不要用 -I：它会连 PYTHONIOENCODING 一起忽略，中文输出在 Windows 上会变成 GBK 而解码失败
PYTHON_FLAGS = ("-s", "-P", "-B")
# 降权目标：nobody / nogroup（大多数 Linux 镜像都有）
UNPRIVILEGED_UID = 65534


def _audit(source: str, mode: str, timeout: int, result: "ExecuteResult") -> None:
    """审计日志只记录摘要，不落原文，避免把学生代码写进日志。"""
    digest = hashlib.sha256(source.encode("utf-8", "ignore")).hexdigest()[:12]
    logger.info(
        f"🧪 sandbox mode={mode} sha256={digest} chars={len(source)} "
        f"timeout={timeout}s ok={result.success} timed_out={result.timed_out} "
        f"elapsed={result.execution_time:.2f}s"
    )


# 危险模块黑名单（subprocess 模式的软防线；Docker 模式另有强隔离）
DANGEROUS_MODULES = {
    "os", "subprocess", "socket", "http", "https",
    "ftplib", "smtplib", "telnetlib", "webbrowser",
    "ctypes", "cffi", "dl",
    "pickle", "marshal", "dill",
    "shutil", "pathlib", "tempfile",
    "multiprocessing", "threading",
    "signal", "resource",
    "pynput", "psutil",
}


@dataclass
class ExecuteResult:
    success: bool
    output: str = ""
    error: str = ""
    timed_out: bool = False
    execution_time: float = 0.0


# ---------------- Docker 可用性检测（带缓存） ----------------
_docker_ok: Optional[bool] = None


def _docker_available() -> bool:
    global _docker_ok
    if _docker_ok is None:
        try:
            r = subprocess.run(
                ["docker", "info"], capture_output=True, text=True, timeout=10
            )
            _docker_ok = (r.returncode == 0)
        except Exception:
            _docker_ok = False
        if _docker_ok:
            logger.info("🐳 检测到 Docker，沙箱启用容器强隔离")
        else:
            logger.warning("⚠️ Docker 不可用，沙箱降级为 subprocess 模式")
    return _docker_ok


def _pick_mode() -> str:
    mode = get_settings().sandbox_mode.lower()
    if mode == "docker":
        return "docker"
    if mode == "subprocess":
        return "subprocess"
    return "docker" if _docker_available() else "subprocess"


def _docker_cmd(tmp_file: str, image: str) -> list[str]:
    """构造 docker run 命令：无网络 + 资源限制 + 只读挂载"""
    host_path = os.path.abspath(tmp_file).replace("\\", "/")
    return [
        "docker", "run", "--rm", "-i",
        "--network", "none",
        "--memory", "128m",
        "--cpus", "0.5",
        "--pids-limit", "64",
        "--security-opt", "no-new-privileges",
        "-v", f"{host_path}:/code/user_code.py:ro",
        "-w", "/code",
        image,
        "python", "/code/user_code.py",
    ]


def _limit_resources() -> None:
    """POSIX 下限制地址空间、CPU 与文件描述符，并降权到 nobody；Windows 由超时与输出上限兜底。"""
    if os.name == "nt":
        return
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception:
        pass
    # 容器/服务器常以 root 运行：降权后即便逃出 AST 检查，也改不动仓库与服务端文件
    try:
        if os.geteuid() == 0:
            os.setgroups([])
            os.setgid(UNPRIVILEGED_UID)
            os.setuid(UNPRIVILEGED_UID)
    except Exception:
        pass


def _allow_unprivileged_child(path: str, mode: int) -> None:
    """以 root 运行时子进程会降权到 nobody，需要放开临时目录/脚本的读权限。"""
    if os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    try:
        os.chmod(path, mode)
    except Exception:
        pass


def _workdir() -> str:
    """独立临时工作目录：子进程 cwd 指到这里，相对路径写入不会落到仓库。"""
    path = tempfile.mkdtemp(prefix="cm_sandbox_")
    # 1777：降权后的 nobody 也能写，但删不掉别人的文件
    _allow_unprivileged_child(path, 0o1777)
    return path


def _run(cmd: list[str], input_data: str, timeout: int, cwd: Optional[str] = None) -> ExecuteResult:
    """统一执行入口，返回 ExecuteResult"""
    import time as _time
    start = _time.time()
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["preexec_fn"] = _limit_resources
    try:
        proc = subprocess.run(
            cmd,
            input=input_data,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
            **kwargs,
        )
        elapsed = _time.time() - start
        stdout = (proc.stdout or "")[:MAX_OUTPUT_CHARS]
        stderr = (proc.stderr or "")[:MAX_OUTPUT_CHARS]
        if proc.returncode == 0:
            return ExecuteResult(success=True, output=stdout, execution_time=elapsed)
        return ExecuteResult(
            success=False, output=stdout, error=stderr, execution_time=elapsed
        )
    except subprocess.TimeoutExpired:
        return ExecuteResult(
            success=False,
            error=f"⚠️ 代码执行超时（{timeout}秒），可能存在死循环",
            timed_out=True,
        )
    except Exception as e:
        return ExecuteResult(success=False, error=str(e))


# 反射逃逸常用入口：即使不写 import，也能拿到 os / 文件 / 子进程
ESCAPE_NAMES = {
    "__import__", "__builtins__", "__globals__", "__subclasses__",
    "__bases__", "__mro__", "__getattribute__", "__dict__",
}
ESCAPE_ATTRS = {"import_module", "run_path", "system", "popen", "spawn", "fork"}
MODULE_ROOTS = DANGEROUS_MODULES | {"importlib", "builtins", "runpy", "pty", "platform"}
# 动态执行与文件读写：subprocess 模式下直接在服务端跑，能绕过 AST 检查（exec 里的字符串
# 不会被再次解析），也可能改写仓库里的 JSON 数据，因此一并拒绝。
BLOCKED_BUILTINS = {"exec", "eval", "compile", "open"}


def _check_dangerous_imports(source: str) -> Optional[str]:
    """危险模块 / 反射逃逸检测。

    只用文本匹配会漏掉 `x = 1; import os`、`__import__('os')`、
    `importlib.import_module('os')` 这类写法，因此优先走 AST；
    语法错误（用户代码本来就不合法）时退回逐行文本匹配。
    """
    import ast
    import re

    try:
        tree = ast.parse(source)
    except SyntaxError:
        for mod in MODULE_ROOTS:
            # 同行多个语句用 ; 分隔，边界要覆盖行首、换行与分号
            if re.search(rf"(?:^|[;\n])\s*(?:import|from)\s+{re.escape(mod)}\b", source):
                return f"禁止导入模块: {mod}"
        for name in ESCAPE_NAMES:
            if name in source:
                return f"禁止使用反射入口: {name}"
        for name in BLOCKED_BUILTINS:
            if re.search(rf"\b{name}\s*\(", source):
                return f"禁止调用 {name}（动态执行 / 文件操作）"
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in MODULE_ROOTS:
                    return f"禁止导入模块: {root}"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in MODULE_ROOTS:
                return f"禁止导入模块: {root}"
        elif isinstance(node, ast.Name):
            if node.id in ESCAPE_NAMES:
                return f"禁止使用反射入口: {node.id}"
            if node.id in BLOCKED_BUILTINS:
                return f"禁止调用 {node.id}（动态执行 / 文件操作）"
        elif isinstance(node, ast.Attribute):
            if node.attr in {"__globals__", "__subclasses__", "__bases__", "__mro__", "__builtins__"}:
                return f"禁止使用反射入口: {node.attr}"
            if node.attr in ESCAPE_ATTRS:
                return f"禁止调用高风险方法: {node.attr}"
    return None


def execute_python(source: str, timeout: Optional[int] = None) -> ExecuteResult:
    """
    执行 Python 代码，捕获 stdout/stderr 和异常。
    Docker 模式下黑名单检查跳过（容器内无网络无文件系统可破坏），
    subprocess 模式下保留黑名单作为软防线。
    """
    cfg = get_settings()
    timeout = timeout or cfg.sandbox_timeout
    if len(source) > MAX_SOURCE_CHARS:
        return ExecuteResult(success=False, error=f"代码过长（上限 {MAX_SOURCE_CHARS} 字符）")

    mode = _pick_mode()
    if mode == "subprocess":
        danger = _check_dangerous_imports(source)
        if danger:
            return ExecuteResult(success=False, error=danger)

    workdir = _workdir()
    tmp_file = os.path.join(workdir, "user_code.py")
    try:
        with open(tmp_file, "w", encoding="utf-8") as f:
            f.write(source)
        _allow_unprivileged_child(tmp_file, 0o644)
        if mode == "docker":
            cmd = _docker_cmd(tmp_file, cfg.sandbox_docker_image)
            result = _run(cmd, "", timeout, cwd=workdir)
            # Docker 镜像缺失等场景：自动降级 subprocess
            err_l = (result.error or "").lower()
            if not result.timed_out and ("unable to find image" in err_l or "no such image" in err_l):
                logger.warning("Docker 镜像不可用，降级 subprocess 模式")
                global _docker_ok
                _docker_ok = False
                result = _fallback_exec(source, timeout, workdir)
            _audit(source, mode, timeout, result)
            return result
        result = _fallback_exec(source, timeout, workdir)
        _audit(source, mode, timeout, result)
        return result
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _fallback_exec(source: str, timeout: int, workdir: str) -> ExecuteResult:
    """subprocess 直接执行（Windows Demo 模式）"""
    tmp_file = os.path.join(workdir, "user_code.py")
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(source)
    _allow_unprivileged_child(tmp_file, 0o644)
    return _run([sys.executable, *PYTHON_FLAGS, tmp_file], "", timeout, cwd=workdir)


def run_test_cases(source: str, test_cases: list[dict]) -> dict:
    """
    运行带测试用例的代码
    test_cases: [{"input": "...", "expected": "..."}]
    返回: {"passed": int, "total": int, "details": [...]}
    """
    mode = _pick_mode()
    if len(source) > MAX_SOURCE_CHARS:
        return {"passed": 0, "total": 0, "error": f"代码过长（上限 {MAX_SOURCE_CHARS} 字符）", "details": []}
    # 用例数量与单条数据都限流：判题接口对未登录用户开放，避免被当成压测入口
    if len(test_cases) > MAX_TEST_CASES:
        test_cases = test_cases[:MAX_TEST_CASES]
    if mode == "subprocess":
        danger = _check_dangerous_imports(source)
        if danger:
            return {"passed": 0, "total": 0, "error": danger, "details": []}

    cfg = get_settings()
    results = []
    passed = 0
    workdir = _workdir()
    tmp_file = os.path.join(workdir, "user_code.py")
    try:
        with open(tmp_file, "w", encoding="utf-8") as f:
            f.write(source)
        _allow_unprivileged_child(tmp_file, 0o644)

        for i, tc in enumerate(test_cases):
            input_data = str(tc.get("input", ""))[:MAX_CASE_CHARS]
            expected = str(tc.get("expected", ""))[:MAX_CASE_CHARS]
            if mode == "docker":
                cmd = _docker_cmd(tmp_file, cfg.sandbox_docker_image)
            else:
                cmd = [sys.executable, *PYTHON_FLAGS, tmp_file]
            # 统一走 _run：POSIX 下带资源限制，输出统一截断
            res = _run(cmd, input_data, min(5, cfg.sandbox_timeout), cwd=workdir)
            stdout, stderr = res.output, res.error
            code = 0 if res.success else 1
            timed_out = res.timed_out
            if timed_out:
                stderr = stderr or "执行超时"

            actual = (stdout or "").strip()
            is_pass = code == 0 and actual == expected.strip() and not timed_out
            if is_pass:
                passed += 1
            results.append({
                "case": i + 1,
                "input": input_data,
                "expected": expected,
                "actual": actual,
                "passed": is_pass,
                "error": (stderr or "")[:200] if code != 0 or timed_out else None,
            })
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return {"passed": passed, "total": len(test_cases), "details": results}
