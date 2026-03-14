from __future__ import annotations

import random
import string

from hyperdown.extractors import (
    ExtractionError,
    extract_layer1_fenced_blocks,
    extract_with_template,
)
from hyperdown.parser import parse_cards


def _rand_text(rng: random.Random, length: int) -> str:
    alphabet = string.ascii_letters + string.digits + string.punctuation + " \n\t"
    return "".join(rng.choice(alphabet) for _ in range(length))


def test_fuzz_parser_input_points_minimum_50_cases() -> None:
    rng = random.Random(1337)
    for _ in range(60):
        markdown = (
            f"# Card: {_rand_text(rng, 8).replace(chr(10), ' ').strip() or 'Main'}\n"
            f"{_rand_text(rng, 150)}\n"
            f"```{_rand_text(rng, 6)}\n{_rand_text(rng, 120)}\n```\n"
            f"{_rand_text(rng, 80)}\n"
        )
        try:
            parse_cards(markdown, source_uri="file://fuzz.hd.md")
        except ValueError:
            # Invalid lua/event descriptors and malformed typed cells may raise ValueError.
            pass


def test_fuzz_extractor_input_points_minimum_50_cases() -> None:
    rng = random.Random(7331)
    for case in range(60):
        response = _rand_text(rng, 300)
        template = _rand_text(rng, 120)
        extract_layer1_fenced_blocks(response)
        try:
            extract_with_template(
                response,
                template,
                allow_expr=(case % 2 == 0),
            )
        except (ExtractionError, SyntaxError, ValueError):
            pass
