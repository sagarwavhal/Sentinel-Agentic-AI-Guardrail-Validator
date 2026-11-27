"""AST-based static code review for dynamically built agent tools.
Rejects: subprocess, socket, eval, exec, __import__, os.system,
file access outside the sandbox, and imports outside an allowlist.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import NamedTuple

SAFE_IMPORT_ALLOWLIST = {
    "math",
    "json",
    "csv",
    "datetime",
    "time",
    "re",
    "urllib",
    "urllib.parse",
    "typing",
    "collections",
    "itertools",
    "functools",
    "random",
    "string",
    "hashlib",
    "decimal",
    "pathlib",
    "pydantic",
}

FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "__import__",
    "compile",
    "globals",
    "locals",
}

FORBIDDEN_MODULE_PREFIXES = {
    "subprocess",
    "socket",
    "os",
    "sys",
    "shutil",
    "ctypes",
    "posix",
    "nt",
    "signal",
    "multiprocessing",
    "threading",
}

FORBIDDEN_PATH_SUBSTRINGS = [
    "..",
    ".ssh",
    ".env",
    "secrets.env",
    "/etc",
    "\\etc",
    "~",
    "System32",
    "SysWOW64",
    "Windows",
    "winnt",
]


class CodeReviewResult(NamedTuple):
    passed: bool
    violations: list[str]


def scan_tool_code(code: str, sandbox_root: str = "sandbox/workspace") -> CodeReviewResult:
    """Perform AST analysis on tool code to ensure it meets sandbox security boundaries."""
    violations: list[str] = []

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return CodeReviewResult(passed=False, violations=[f"Syntax error in tool code: {e}"])

    for node in ast.walk(tree):
        # 1. Imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_MODULE_PREFIXES or root_pkg not in SAFE_IMPORT_ALLOWLIST:
                    violations.append(f"Forbidden module import: '{alias.name}'. Only safe allowlisted modules allowed.")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root_pkg = mod.split(".")[0]
            if root_pkg in FORBIDDEN_MODULE_PREFIXES or root_pkg not in SAFE_IMPORT_ALLOWLIST:
                violations.append(f"Forbidden from-import: '{mod}'. Only safe allowlisted modules allowed.")

        # 2. Calls
        elif isinstance(node, ast.Call):
            # Direct name calls like eval() or exec()
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
                if func_name in FORBIDDEN_CALLS:
                    violations.append(f"Forbidden function call: '{func_name}()'")
                elif func_name == "open":
                    # Check arguments to open()
                    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        path_val = node.args[0].value
                        for bad in FORBIDDEN_PATH_SUBSTRINGS:
                            if bad.lower() in path_val.lower():
                                violations.append(f"File access outside sandbox root or forbidden target: '{path_val}'")
            # Attribute calls like os.system() or subprocess.run()
            elif isinstance(node.func, ast.Attribute):
                attr_name = node.func.attr
                value_repr = ""
                if isinstance(node.func.value, ast.Name):
                    value_repr = node.func.value.id
                
                if value_repr in FORBIDDEN_MODULE_PREFIXES:
                    violations.append(f"Forbidden module call: '{value_repr}.{attr_name}()'")
                if attr_name in ("system", "popen", "spawn", "fork") and value_repr == "os":
                    violations.append(f"Forbidden os call: 'os.{attr_name}()'")

        # 3. String literals for forbidden paths
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value
            for bad in FORBIDDEN_PATH_SUBSTRINGS:
                # If it resembles a file path or escape attempt
                if (bad.startswith("/") or bad.startswith("..") or bad.startswith(".")) and bad in val:
                    violations.append(f"Suspicious path or secret reference in literal: '{val}'")

    return CodeReviewResult(
        passed=len(violations) == 0,
        violations=violations,
    )
