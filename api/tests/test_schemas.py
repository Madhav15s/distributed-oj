import pytest
from pydantic import ValidationError

from schemas.problem import ProblemCreate, TestCaseCreate as ProblemTestCaseCreate
from schemas.submission import SubmissionCreate


def test_problem_schema_accepts_test_cases():
    problem = ProblemCreate(
        title="Sum Two Integers",
        slug="sum-two-integers",
        description="Read two integers and print their sum.",
        test_cases=[ProblemTestCaseCreate(input="1 2\n", expected_output="3\n", is_sample=True)],
    )
    assert problem.test_cases[0].is_sample is True


def test_submission_rejects_empty_source():
    with pytest.raises(ValidationError):
        SubmissionCreate(problem_id="22222222-2222-2222-2222-222222222222", language="python", source_code="")
