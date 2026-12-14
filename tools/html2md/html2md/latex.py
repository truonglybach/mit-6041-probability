"""Cheap structural checks on a LaTeX expression. No TeX engine needed."""

from __future__ import annotations

import re

_LEFT = re.compile(r"\\left(?![a-zA-Z])")
_RIGHT = re.compile(r"\\right(?![a-zA-Z])")
_ENV = re.compile(r"\\(begin|end)\s*\{([^}]*)\}")


def latex_issues(tex: str) -> list[str]:
    """Return a list of problems; an empty list means the expression looks sound."""
    s = tex.strip()
    if not s:
        return ["empty expression"]
    # Drop escaped characters so \{ \} \$ don't count as structure.
    t = re.sub(r"\\\\", " ", s)
    t = re.sub(r"\\[{}$%&#_]", " ", t)

    issues: list[str] = []
    depth = 0
    for ch in t:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                issues.append("unbalanced braces: extra '}'")
                break
    if depth > 0:
        issues.append("unbalanced braces: missing '}'")

    lefts, rights = len(_LEFT.findall(t)), len(_RIGHT.findall(t))
    if lefts != rights:
        issues.append(f"\\left/\\right mismatch ({lefts} vs {rights})")

    stack: list[str] = []
    for kind, name in _ENV.findall(t):
        if kind == "begin":
            stack.append(name)
        elif not stack or stack.pop() != name:
            issues.append(f"\\end{{{name}}} without matching \\begin")
            break
    if stack:
        issues.append(f"\\begin{{{stack[-1]}}} never closed")

    if "$" in t:
        issues.append("contains an unescaped $")
    return issues
