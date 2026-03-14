from __future__ import annotations

import ast
import importlib
import json
import multiprocessing
import re
from queue import Empty
from typing import Any, cast

_jmespath = cast(Any, importlib.import_module("jmespath"))

FENCED_BLOCK_RE = re.compile(r"```([A-Za-z0-9_-]+)\n([\s\S]*?)\n```")
TOKEN_RE = re.compile(r"\{\{(.*?)\}\}")
MAX_EXPR_CHARS = 512
MAX_EXPR_AST_NODES = 128
MAX_EXPR_RESPONSE_CHARS = 200_000
MAX_EXPR_WALL_TIME_SECONDS = 1.0
MAX_EXPR_CPU_SECONDS = 1
MAX_EXPR_MEMORY_BYTES = 64 * 1024 * 1024
MAX_EXPR_RESULT_CHARS = 200_000


class ExtractionError(RuntimeError):
    pass


def extract_layer1_fenced_blocks(response: str) -> dict[str, str]:
    extracted: dict[str, str] = {}
    for block_name, body in FENCED_BLOCK_RE.findall(response):
        extracted[block_name.strip()] = body.strip()
    return extracted


def extract_with_template(
    response: str,
    extract_template: str,
    *,
    allow_expr: bool = False,
) -> dict[str, str]:
    tokens = TOKEN_RE.findall(extract_template)
    if not tokens:
        return {}

    parsed = [_parse_token(token) for token in tokens]
    if all(strategy is None for _, strategy, _ in parsed):
        return _extract_anchor_pattern(response, extract_template, [name for name, _, _ in parsed])

    output: dict[str, str] = {}
    for var_name, strategy, config in parsed:
        if strategy == "regex":
            output[var_name] = _extract_regex(response, config or "")
        elif strategy == "jsonpath":
            output[var_name] = _extract_jsonpath(response, config or "")
        elif strategy == "expr":
            if not allow_expr:
                raise ExtractionError("expr strategy is disabled by policy")
            output[var_name] = _extract_expr(response, config or "")
        elif strategy is None:
            # If mixed strategy/plain template is used, plain placeholders are ignored here.
            continue
        else:
            raise ExtractionError(f"Unsupported extraction strategy: {strategy}")
    return output


def _parse_token(token: str) -> tuple[str, str | None, str | None]:
    # Syntax:
    # {{Var}}
    # {{Var|regex:<pattern>}}
    # {{Var|jsonpath:<path>}}
    # {{Var|expr:<safe_expr>}}
    parts = token.split("|", 1)
    variable = parts[0].strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", variable):
        raise ExtractionError(f"Invalid extract variable token: {token}")
    if len(parts) == 1:
        return (variable, None, None)
    strategy_payload = parts[1]
    strategy_parts = strategy_payload.split(":", 1)
    if len(strategy_parts) != 2:
        raise ExtractionError(f"Invalid extraction strategy token: {token}")
    return (variable, strategy_parts[0].strip(), strategy_parts[1].strip())


def _extract_anchor_pattern(
    response: str,
    template: str,
    vars_in_order: list[str],
) -> dict[str, str]:
    split_parts = TOKEN_RE.split(template)
    literals = [split_parts[idx] for idx in range(0, len(split_parts), 2)]
    pattern_parts: list[str] = ["(?s)"]
    for idx, var_name in enumerate(vars_in_order):
        pattern_parts.append(re.escape(literals[idx]))
        next_literal = literals[idx + 1]
        quantifier = "[\\s\\S]*?" if next_literal else "[\\s\\S]*"
        pattern_parts.append(f"(?P<{var_name}>{quantifier})")
    pattern_parts.append(re.escape(literals[-1]))
    pattern_parts.append("\\Z")
    pattern = "".join(pattern_parts)
    match = re.search(pattern, response)
    if not match:
        return {}
    return {name: (match.group(name) or "").strip() for name in vars_in_order}


def _extract_regex(response: str, pattern: str) -> str:
    match = re.search(pattern, response, re.MULTILINE | re.DOTALL)
    if not match:
        raise ExtractionError(f"Regex extraction did not match pattern: {pattern}")
    if match.groups():
        return (match.group(1) or "").strip()
    return (match.group(0) or "").strip()


def _extract_jsonpath(response: str, path: str) -> str:
    try:
        parsed = json.loads(response)
    except json.JSONDecodeError as exc:
        raise ExtractionError("JSONPath extraction requires JSON response") from exc
    value = _jmespath.search(path, parsed)
    if value is None:
        raise ExtractionError(f"JSONPath did not resolve value for path: {path}")
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _extract_expr(response: str, expression: str) -> str:
    if len(expression) > MAX_EXPR_CHARS:
        raise ExtractionError("expr exceeds max allowed length")
    if len(response) > MAX_EXPR_RESPONSE_CHARS:
        raise ExtractionError("response exceeds max allowed size for expr evaluation")
    tree = ast.parse(expression, mode="eval")
    _validate_safe_expr_ast(tree)
    return _evaluate_expr_in_sandbox(response=response, expression=expression)


def _evaluate_expr_in_sandbox(*, response: str, expression: str) -> str:
    ctx = multiprocessing.get_context("spawn")
    result_queue: Any = ctx.Queue()
    process = ctx.Process(
        target=_expr_worker,
        args=(
            result_queue,
            response,
            expression,
            MAX_EXPR_MEMORY_BYTES,
            MAX_EXPR_CPU_SECONDS,
            MAX_EXPR_RESULT_CHARS,
        ),
    )
    process.start()
    process.join(MAX_EXPR_WALL_TIME_SECONDS)
    if process.is_alive():
        process.terminate()
        process.join()
        raise ExtractionError("expr evaluation exceeded wall time limit")

    try:
        status, payload = cast(tuple[str, str], result_queue.get_nowait())
    except Empty as exc:
        if process.exitcode is not None and process.exitcode != 0:
            raise ExtractionError("expr sandbox process exited without result") from exc
        raise ExtractionError("expr sandbox produced no result") from exc

    if status == "ok":
        return payload
    raise ExtractionError(payload)


def _expr_worker(
    result_queue: Any,
    response: str,
    expression: str,
    memory_limit_bytes: int,
    cpu_limit_seconds: int,
    max_result_chars: int,
) -> None:
    try:
        import resource
    except ImportError as exc:
        result_queue.put(("err", f"expr sandbox unsupported on this platform: {exc}"))
        return

    try:
        _set_soft_limit(resource, resource.RLIMIT_CPU, cpu_limit_seconds)
    except (ValueError, OSError) as exc:
        result_queue.put(("err", f"failed to apply expr sandbox limits: {exc}"))
        return
    _try_set_memory_limit(resource, memory_limit_bytes)

    try:
        compiled = compile(expression, "<hyperdown-expr>", "eval")
        value = eval(compiled, {"__builtins__": {}}, {"response": response})  # noqa: S307
        rendered = str(value)
        if len(rendered) > max_result_chars:
            result_queue.put(("err", "expr result exceeds max allowed size"))
            return
        result_queue.put(("ok", rendered))
    except BaseException as exc:  # noqa: BLE001
        result_queue.put(("err", f"expr sandbox error: {type(exc).__name__}: {exc}"))


def _set_soft_limit(resource_module: Any, limit_name: int, requested_value: int) -> None:
    _current_soft, current_hard = resource_module.getrlimit(limit_name)
    effective_hard = current_hard
    if current_hard == resource_module.RLIM_INFINITY:
        next_soft = requested_value
    else:
        next_soft = min(requested_value, current_hard)
    resource_module.setrlimit(limit_name, (next_soft, effective_hard))


def _try_set_memory_limit(resource_module: Any, requested_value: int) -> None:
    for limit_name in ("RLIMIT_AS", "RLIMIT_DATA", "RLIMIT_RSS"):
        if not hasattr(resource_module, limit_name):
            continue
        try:
            _set_soft_limit(resource_module, getattr(resource_module, limit_name), requested_value)
            return
        except (ValueError, OSError):
            continue


def _validate_safe_expr_ast(tree: ast.AST) -> None:
    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_EXPR_AST_NODES:
        raise ExtractionError("expr AST exceeds max allowed node count")
    allowed_nodes = (
        ast.Expression,
        ast.Name,
        ast.Load,
        ast.Constant,
        ast.Subscript,
        ast.Slice,
        ast.Index,
        ast.BinOp,
        ast.Add,
        ast.Mult,
        ast.Mod,
        ast.UnaryOp,
        ast.USub,
        ast.Compare,
        ast.Eq,
        ast.NotEq,
        ast.In,
        ast.NotIn,
        ast.BoolOp,
        ast.And,
        ast.Or,
        ast.IfExp,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_nodes):
            raise ExtractionError(f"Unsafe expr node detected: {type(node).__name__}")
