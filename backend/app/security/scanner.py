from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import List, Optional

from app.models.project import ProjectFile


@dataclass
class DeterministicFinding:
    kind: str  # "security" or "review"
    rule_id: str
    category: str
    severity: str
    file_path: str
    line_number: Optional[int]
    title: str
    evidence: str
    remediation: str


_SECRET_RULES = [
    ("SEC-SECRET-001", "critical", "Hardcoded OpenAI/API Secret Key", re.compile(r"sk-[A-Za-z0-9\-_]{20,}")),
    ("SEC-SECRET-002", "critical", "Hardcoded Google API Key", re.compile(r"AIza[0-9A-Za-z\-_]{20,}")),
    ("SEC-SECRET-003", "critical", "Hardcoded GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
    ("SEC-SECRET-004", "critical", "Hardcoded AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    (
        "SEC-SECRET-005",
        "high",
        "Potential Hardcoded Password or Secret Assignment",
        re.compile(r"""(?:password|secret|api_key|token)\s*=\s*["'][^"'\n]{8,}["']""", re.IGNORECASE),
    ),
]

_CODE_SECURITY_PATTERNS = [
    ("SEC-EXEC-001", "high", "Dynamic eval() execution", re.compile(r"\beval\s*\("), "Avoid eval(); use ast.literal_eval or structured parsers."),
    ("SEC-EXEC-002", "high", "Dynamic exec() execution", re.compile(r"\bexec\s*\("), "Avoid exec() on untrusted strings."),
    ("SEC-SHELL-001", "high", "Subprocess invoked with shell=True", re.compile(r"subprocess\.[a-zA-Z_]+\(.*shell\s*=\s*True"), "Pass argument arrays and keep shell=False."),
    ("SEC-XSS-001", "medium", "Unsafe innerHTML / dangerouslySetInnerHTML usage", re.compile(r"(dangerouslySetInnerHTML|\.innerHTML\s*=)"), "Sanitize HTML with DOMPurify or render React text nodes."),
    ("SEC-SQL-001", "high", "Potential SQL string interpolation", re.compile(r"""(?:SELECT|INSERT|UPDATE|DELETE)\s+.+?(?:\{\s*|\+\s*|%\s*s)""", re.IGNORECASE), "Use parameterized SQL queries or ORM bindings."),
]


def scan_project_files(files: List[ProjectFile]) -> List[DeterministicFinding]:
    """Run deterministic static analysis, secret scanning, complexity & maintainability checks."""
    findings: List[DeterministicFinding] = []

    for f in files:
        lines = f.content.splitlines()
        is_env_example = f.path.endswith(".env.example")

        # 1. Secret scanning
        if not is_env_example:
            for idx, line in enumerate(lines, start=1):
                for rule_id, severity, title, pattern in _SECRET_RULES:
                    if pattern.search(line):
                        findings.append(
                            DeterministicFinding(
                                kind="security",
                                rule_id=rule_id,
                                category="secrets",
                                severity=severity,
                                file_path=f.path,
                                line_number=idx,
                                title=title,
                                evidence="Matched secret pattern (content redacted)",
                                remediation="Move credential to environment variables or encrypted user settings.",
                            )
                        )

        # 2. Static vulnerability patterns
        for idx, line in enumerate(lines, start=1):
            for rule_id, severity, title, pattern, remediation in _CODE_SECURITY_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        DeterministicFinding(
                            kind="security",
                            rule_id=rule_id,
                            category="static_analysis",
                            severity=severity,
                            file_path=f.path,
                            line_number=idx,
                            title=title,
                            evidence=line.strip()[:180],
                            remediation=remediation,
                        )
                    )

        # 3. Python AST checks (syntax, bare except, function length / complexity)
        if f.path.endswith(".py"):
            try:
                tree = ast.parse(f.content)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ExceptHandler) and node.type is None:
                        findings.append(
                            DeterministicFinding(
                                kind="review",
                                rule_id="REV-PY-001",
                                category="maintainability",
                                severity="low",
                                file_path=f.path,
                                line_number=node.lineno,
                                title="Bare except clause catches BaseException",
                                evidence="except:",
                                remediation="Catch specific exception classes such as ValueError or Exception.",
                            )
                        )
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                        span = end_ln - node.lineno
                        if span > 65:
                            findings.append(
                                DeterministicFinding(
                                    kind="review",
                                    rule_id="REV-COMPLEX-001",
                                    category="complexity",
                                    severity="medium",
                                    file_path=f.path,
                                    line_number=node.lineno,
                                    title=f"Long function '{node.name}' ({span} lines)",
                                    evidence=f"def {node.name}(...) spans lines {node.lineno}-{end_ln}",
                                    remediation="Decompose into smaller single-purpose helper functions.",
                                )
                            )
            except SyntaxError as exc:
                findings.append(
                    DeterministicFinding(
                        kind="review",
                        rule_id="REV-SYNTAX-001",
                        category="correctness",
                        severity="high",
                        file_path=f.path,
                        line_number=exc.lineno,
                        title="Python syntax error",
                        evidence=str(exc.msg),
                        remediation="Fix syntax error before execution or deployment.",
                    )
                )

        # 4. Dependency version pin checks
        if f.path.endswith("requirements.txt"):
            for idx, line in enumerate(lines, start=1):
                stripped = line.strip()
                if stripped and not stripped.startswith("#") and "==" not in stripped and ">=" not in stripped:
                    findings.append(
                        DeterministicFinding(
                            kind="security",
                            rule_id="SEC-DEP-001",
                            category="dependencies",
                            severity="low",
                            file_path=f.path,
                            line_number=idx,
                            title=f"Unpinned Python dependency: {stripped}",
                            evidence=stripped,
                            remediation="Pin compatible dependency versions for reproducible builds.",
                        )
                    )

    return findings
