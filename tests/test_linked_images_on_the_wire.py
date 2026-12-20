"""How linked resources go on the wire: text as a plain string, an image as base64 with its media type."""

import base64
from types import SimpleNamespace

import pytest
from plain_parser.loaders import LinkedImage

from codeplain_REST_api import CodeplainAPI, linked_resources_for_the_wire
from plain2code_state import RunState

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


class FakeResponse:
    status_code = 200
    text = "{}"

    def json(self):
        return {}

    def raise_for_status(self):
        pass


def make_api(response_class=None):
    api = CodeplainAPI("key", SimpleNamespace(debug=lambda *a, **k: None, error=lambda *a, **k: None))
    api.api_url = "http://api"
    payloads = []

    def post(url, headers=None, json=None, timeout=None):
        payloads.append(json)
        return (response_class or FakeResponse)()

    api.session = SimpleNamespace(post=post)
    return api, payloads


def test_an_image_is_sent_as_base64_with_its_media_type():
    wire = linked_resources_for_the_wire({"resources/mockup.png": LinkedImage("image/png", PNG_BYTES)})

    assert wire == {
        "resources/mockup.png": {"content": base64.b64encode(PNG_BYTES).decode("ascii"), "media_type": "image/png"}
    }


def test_text_is_sent_as_the_same_string_as_before():
    resources = {"resources/schema.json": '{"type": "object"}'}

    assert linked_resources_for_the_wire(resources) == resources


def test_resources_keep_their_order():
    resources = {"b.txt": "b", "a.png": LinkedImage("image/png", PNG_BYTES), "c.txt": "c"}

    assert list(linked_resources_for_the_wire(resources)) == ["b.txt", "a.png", "c.txt"]


RESOURCES = {"notes.md": "hello", "photo.jpg": LinkedImage("image/jpeg", b"\xff\xd8\xff\xe0")}
EXPECTED_ON_THE_WIRE = {
    "notes.md": "hello",
    "photo.jpg": {"content": base64.b64encode(b"\xff\xd8\xff\xe0").decode("ascii"), "media_type": "image/jpeg"},
}


class FullResponse(FakeResponse):
    def json(self):
        return {"patched_response_files": {}, "traceability": {}}


def call_render_functional_requirement(api, run_state):
    api.render_functional_requirement("1", {}, RESOURCES, {}, {}, "m", {}, False, run_state)


def call_distill_conformance_test_memory(api, run_state):
    api.distill_conformance_test_memory("1", {}, RESOURCES, {}, {}, "m", {}, [], run_state)


def call_render_conformance_tests(api, run_state):
    api.render_conformance_tests("1", "1", {}, RESOURCES, {}, {}, "m", {}, "tests", {}, run_state)


def call_render_acceptance_tests(api, run_state):
    api.render_acceptance_tests("1", {}, RESOURCES, {}, {}, {}, "m", {}, "scenario", run_state)


def call_analyze_rendering(api, run_state):
    api.analyze_rendering("1", {}, RESOURCES, {}, "m", {}, "", "", run_state)


def call_summarize_finished_conformance_tests(api, run_state):
    api.summarize_finished_conformance_tests("1", {}, RESOURCES, {}, "m", {}, run_state)


@pytest.mark.parametrize(
    "call",
    [
        call_render_functional_requirement,
        call_distill_conformance_test_memory,
        call_render_conformance_tests,
        call_render_acceptance_tests,
        call_analyze_rendering,
        call_summarize_finished_conformance_tests,
    ],
)
def test_every_request_with_linked_resources_carries_the_image_and_the_text(call):
    api, payloads = make_api(FullResponse)

    call(api, RunState(spec_filename="m.plain"))

    assert payloads[0]["linked_resources"] == EXPECTED_ON_THE_WIRE


def test_an_agent_session_carries_the_image_inside_its_task_params():
    api, payloads = make_api()
    task_params = {"linked_resources": {"mockup.png": LinkedImage("image/png", PNG_BYTES)}, "module_name": "m"}

    api.agent_start("fix_unit_tests", task_params, "1", "m", RunState(spec_filename="m.plain"))

    sent = payloads[0]["task_params"]
    assert sent["linked_resources"]["mockup.png"]["media_type"] == "image/png"
    assert sent["module_name"] == "m"
    # The caller's own params are left as they were.
    assert isinstance(task_params["linked_resources"]["mockup.png"], LinkedImage)


def test_an_agent_session_without_linked_resources_is_sent_unchanged():
    api, payloads = make_api()

    api.agent_start("other_task", {"module_name": "m"}, "1", "m", RunState(spec_filename="m.plain"))

    assert payloads[0]["task_params"] == {"module_name": "m"}
