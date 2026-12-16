"""沙箱服务单元测试（subprocess 模式）"""
import os

from app.services.sandbox_service import execute_python, run_test_cases


def test_hello_world():
    r = execute_python("print('hello sandbox')", timeout=5)
    assert r.success is True
    assert "hello sandbox" in r.output


def test_runtime_error_captured():
    r = execute_python("1 / 0", timeout=5)
    assert r.success is False
    assert "ZeroDivisionError" in r.error


def test_timeout_dead_loop():
    r = execute_python("while True:\n    pass", timeout=1)
    assert r.timed_out is True


def test_dangerous_import_blocked():
    r = execute_python("import os", timeout=5)
    assert r.success is False
    assert "禁止导入" in r.error


def test_dangerous_import_after_semicolon_blocked():
    """同一行用分号接 import，旧的正则只看行首会漏掉"""
    r = execute_python("x = 1; import os", timeout=5)
    assert r.success is False
    assert "禁止导入" in r.error


def test_dunder_import_blocked():
    r = execute_python("__import__('os').system('echo hi')", timeout=5)
    assert r.success is False
    assert "禁止" in r.error


def test_importlib_blocked():
    r = execute_python("import importlib\nimportlib.import_module('os')", timeout=5)
    assert r.success is False
    assert "禁止导入" in r.error


def test_subclass_escape_blocked():
    r = execute_python("print(().__class__.__bases__)", timeout=5)
    assert r.success is False
    assert "禁止" in r.error


def test_exec_string_bypass_blocked():
    """exec 里的字符串不会被二次 AST 解析，必须直接拒绝动态执行"""
    r = execute_python("exec(\"import os; os.system('echo hi')\")", timeout=5)
    assert r.success is False
    assert "禁止" in r.error


def test_file_write_blocked():
    """服务端 subprocess 模式不能让用户代码改写仓库数据文件"""
    r = execute_python("open('data/users.json', 'w').write('{}')", timeout=5)
    assert r.success is False
    assert "open" in r.error


def test_syntax_error_still_reports_runtime():
    """语法错误不应被安全校验误判为危险代码"""
    r = execute_python("def broken(:\n    pass", timeout=5)
    assert r.success is False
    assert "SyntaxError" in r.error or "Error" in r.error


def test_test_cases_limited_in_number():
    """用例数量超限时截断，避免判题接口被当成压测入口"""
    code = "print(input())\n"
    cases = [{"input": str(i), "expected": str(i)} for i in range(30)]
    res = run_test_cases(code, cases)
    assert res["total"] == 20
    assert res["passed"] == 20


def test_test_cases_pass():
    code = "n = int(input())\nprint(n * 2)\n"
    res = run_test_cases(code, [
        {"input": "3", "expected": "6"},
        {"input": "10", "expected": "20"},
    ])
    assert res["passed"] == 2 and res["total"] == 2


def test_test_cases_fail_wrong_answer():
    code = "n = int(input())\nprint(n + 1)\n"
    res = run_test_cases(code, [{"input": "3", "expected": "6"}])
    assert res["passed"] == 0
    assert res["details"][0]["actual"] == "4"


def test_relative_path_write_stays_out_of_repo(monkeypatch):
    """子进程 cwd 已指向临时目录：相对路径写入不会落到仓库"""
    import app.services.sandbox_service as sb

    monkeypatch.setattr(sb, "_check_dangerous_imports", lambda source: None)
    probe = "sandbox_probe_relative.txt"
    repo_probe = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", probe))
    if os.path.exists(repo_probe):
        os.remove(repo_probe)

    r = execute_python(f"open({probe!r}, 'w').write('x')", timeout=5)

    assert r.success is True, r.error
    assert not os.path.exists(repo_probe)
