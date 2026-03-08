from __future__ import annotations

import re

TEMPLATE_VAR_RE = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_]*)\s*\}\}")


def render_prompt(template: str, values: dict[str, str]) -> str:
    def _replace(match: re.Match[str]) -> str:
        var = match.group(1)
        if var not in values:
            raise KeyError(f"Missing required template variable: {var}")
        return values[var]

    return TEMPLATE_VAR_RE.sub(_replace, template)
