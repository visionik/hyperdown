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


def append_layer1_contract(prompt: str, output_variables: list[str]) -> str:
    if not output_variables:
        return prompt
    unique_outputs = list(dict.fromkeys(output_variables))
    contract_lines = [
        "Return the response using exactly these fenced blocks:",
    ]
    for variable in unique_outputs:
        contract_lines.extend(
            [
                f"```{variable}",
                f"<value for {variable}>",
                "```",
            ]
        )
    return f"{prompt}\n\n" + "\n".join(contract_lines)
