import pytest
from fastapi import HTTPException

from api import dashboard


def test_valid_token_is_accepted():
    assert dashboard.current_user(dashboard.make_token("tester")) == "tester"


@pytest.mark.parametrize("token", ["", "abc.def", "tampered"])
def test_bad_token_is_refused(token):
    if token == "tampered":
        token = "x" + dashboard.make_token("tester")
    with pytest.raises(HTTPException):
        dashboard.current_user(token)


def test_unknown_user_is_refused():
    with pytest.raises(HTTPException):
        dashboard.current_user(dashboard.make_token("stranger"))
