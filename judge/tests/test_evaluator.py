from evaluator import compare_output, normalize_output


def test_normalize_output_trims_trailing_blank_lines_and_spaces():
    assert normalize_output("hello   \n\n") == "hello"


def test_compare_output_keeps_meaningful_lines():
    assert compare_output("1\n2\n", "1\n2")
    assert not compare_output("1 2\n", "1\n2\n")
