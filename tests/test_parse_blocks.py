"""Reading FILE and EDIT blocks out of a model reply."""

import ast

from tfactory.stages.synthesize import parse_blocks


def test_file_block_with_terminator():
    _, files = parse_blocks("=== FILE: tests/test_x.py ===\nimport x\n\ndef test_a():\n    assert x.a == 1\n=== END ===\n")
    assert files == {"tests/test_x.py": "import x\n\ndef test_a():\n    assert x.a == 1\n"}


def test_stray_separator_before_the_terminator_is_dropped():
    # The final run's first attempt lost a candidate this way: the reply ended with "===" and then "=== END ===".
    reply = "=== FILE: tests/test_x.py ===\ndef test_a():\n    assert 1 + 1 == 2\n===\n=== END ===\n"
    _, files = parse_blocks(reply)
    ast.parse(files["tests/test_x.py"])
    assert files["tests/test_x.py"].endswith("== 2\n")


def test_edit_hunks():
    reply = "=== EDIT: src/a.py ===\n<<<<<<< OLD\nx = 1\n=======\nx = 2\n>>>>>>> NEW\n=== END ===\n"
    edits, _ = parse_blocks(reply)
    assert edits == {"src/a.py": [("x = 1", "x = 2")]}
