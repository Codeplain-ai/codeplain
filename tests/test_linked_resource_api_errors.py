"""The API's answers to linked resources it refuses: shown to the user as they are, as user errors."""

from types import SimpleNamespace

import pytest

import plain2code
from codeplain_REST_api import CodeplainAPI
from plain2code_exceptions import InvalidLinkedResources


class FakeResponse:
    status_code = 400
    text = ""

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body

    def raise_for_status(self):
        raise AssertionError("an answer with a known error code is raised before this")


def test_a_refused_linked_resource_reaches_the_user_with_the_api_message():
    message = "The linked image a.png is over 3.5 MiB."
    api = CodeplainAPI("key", SimpleNamespace(debug=lambda *a, **k: None, error=lambda *a, **k: None))

    def post(url, headers=None, json=None, timeout=None):
        return FakeResponse({"message": message, "error_code": "InvalidLinkedResources"})

    api.session = SimpleNamespace(post=post)

    with pytest.raises(InvalidLinkedResources) as raised:
        api.post_request("http://api/render_functional_requirement", {}, {}, None, num_retries=4)

    assert plain2code.user_error_message(raised.value) == message
    assert isinstance(raised.value, plain2code.EXPECTED_EXCEPTIONS)
