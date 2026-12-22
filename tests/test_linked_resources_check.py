"""The check of every module's linked resources that a render runs before any module spends credits."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from plain_parser.loaders import MAX_IMAGE_BYTES

import plain2code
from plain2code_exceptions import (
    ImageResourcesNotSupported,
    LinkedImagesTooLarge,
    UnsupportedImage,
    UnsupportedResourceType,
)
from plain_modules import PlainModule

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF"

OLD_API_RESPONSE = {"api_key_valid": True, "client_version_valid": True, "user_email": "user@codeplain.ai"}
NEW_API_RESPONSE = {**OLD_API_RESPONSE, "linked_image_types": ["image/png", "image/jpeg"]}

MODULE = """{frontmatter}***definitions***

- :Screen: is the main screen. It looks like [the mockup](resources/{resource}).

***implementation reqs***

- Implementation should be in Python.

***functional specs***

# {frid}
The :Screen: is shown.
"""


class GotPastTheCheck(Exception):
    """Raised by the first step render() takes after the linked resources check."""


def write_module(folder, name, resource, resource_bytes, base=None, frid="show-screen"):
    resources = folder / "resources"
    resources.mkdir(exist_ok=True)
    (resources / resource).write_bytes(resource_bytes)
    frontmatter = f"---\nbase: {base}\n---\n\n" if base else ""
    (folder / f"{name}.plain").write_text(MODULE.format(frontmatter=frontmatter, resource=resource, frid=frid))


def load_module(folder, monkeypatch, name):
    # Link targets are resolved relative to the current working directory at parse time.
    monkeypatch.chdir(folder)
    return PlainModule(f"{name}.plain", str(folder / "build"), [str(folder)])


def render(plain_module, connection_response):
    api = MagicMock()
    api.connection_check.return_value = connection_response
    args = SimpleNamespace(render_range=None, render_from=None, regenerate=None)
    module_renderer = MagicMock()
    with (
        patch("plain2code.warn_if_scenarios_without_conformance_script", side_effect=GotPastTheCheck),
        patch("plain2code.ModuleRenderer", module_renderer),
    ):
        try:
            plain2code.render(plain_module, api, args, MagicMock(), MagicMock())
        finally:
            module_renderer.assert_not_called()


def test_an_api_without_the_field_stops_a_spec_with_an_image(tmp_path, monkeypatch):
    write_module(tmp_path, "app", "mockup.png", PNG_BYTES)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(ImageResourcesNotSupported) as raised:
        render(module, OLD_API_RESPONSE)

    message = plain2code.user_error_message(raised.value)
    assert "resources/mockup.png" in message
    assert "does not accept image resources" in message
    assert isinstance(raised.value, plain2code.EXPECTED_EXCEPTIONS)


def test_an_api_that_accepts_the_image_type_lets_the_render_go_on(tmp_path, monkeypatch):
    write_module(tmp_path, "app", "mockup.png", PNG_BYTES)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(GotPastTheCheck):
        render(module, NEW_API_RESPONSE)


def test_an_api_that_accepts_only_some_image_types_stops_the_others(tmp_path, monkeypatch):
    write_module(tmp_path, "app", "photo.jpg", JPEG_BYTES)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(ImageResourcesNotSupported) as raised:
        render(module, {**OLD_API_RESPONSE, "linked_image_types": ["image/png"]})

    assert "resources/photo.jpg" in str(raised.value)


@pytest.mark.parametrize("response", [OLD_API_RESPONSE, NEW_API_RESPONSE])
def test_a_spec_without_images_renders_with_either_api(tmp_path, monkeypatch, response):
    write_module(tmp_path, "app", "schema.json", b'{"type": "object"}')
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(GotPastTheCheck):
        render(module, response)


def test_an_image_in_the_second_module_is_found_before_the_first_module_renders(tmp_path, monkeypatch):
    write_module(tmp_path, "first", "schema.json", b'{"type": "object"}', frid="show-first")
    write_module(tmp_path, "second", "mockup.png", PNG_BYTES, base="first", frid="show-second")
    module = load_module(tmp_path, monkeypatch, "second")
    assert [base.module_name for base in module.all_required_modules] == ["first"]

    with pytest.raises(ImageResourcesNotSupported) as raised:
        render(module, OLD_API_RESPONSE)

    assert "resources/mockup.png" in str(raised.value)


def test_a_broken_image_stops_the_render_with_the_parser_message(tmp_path, monkeypatch):
    write_module(tmp_path, "app", "mockup.png", b"not a png at all")
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(UnsupportedImage) as raised:
        render(module, NEW_API_RESPONSE)

    assert plain2code.user_error_message(raised.value) == str(raised.value)
    assert "resources/mockup.png" in str(raised.value)
    assert isinstance(raised.value, plain2code.EXPECTED_EXCEPTIONS)


def test_a_binary_file_in_the_second_module_stops_the_render_before_the_first_module(tmp_path, monkeypatch):
    write_module(tmp_path, "first", "schema.json", b'{"type": "object"}', frid="show-first")
    write_module(tmp_path, "second", "blob.bin", b"\x00\xff\xfe\xfd", base="first", frid="show-second")
    module = load_module(tmp_path, monkeypatch, "second")

    with pytest.raises(UnsupportedResourceType):
        render(module, NEW_API_RESPONSE)


def test_an_image_in_a_base_module_is_found(tmp_path, monkeypatch):
    write_module(tmp_path, "first", "mockup.png", PNG_BYTES, frid="show-first")
    write_module(tmp_path, "second", "schema.json", b'{"type": "object"}', base="first", frid="show-second")
    module = load_module(tmp_path, monkeypatch, "second")

    with pytest.raises(ImageResourcesNotSupported) as raised:
        render(module, OLD_API_RESPONSE)

    assert "resources/mockup.png" in str(raised.value)


def test_a_binary_file_in_a_base_module_stops_the_render(tmp_path, monkeypatch):
    write_module(tmp_path, "first", "blob.bin", b"\x00\xff\xfe\xfd", frid="show-first")
    write_module(tmp_path, "second", "schema.json", b'{"type": "object"}', base="first", frid="show-second")
    module = load_module(tmp_path, monkeypatch, "second")

    with pytest.raises(UnsupportedResourceType):
        render(module, NEW_API_RESPONSE)


# Under the API's 3.5 MiB limit for one image, so four of them are over the 10 MiB a request may carry.
# The requests of a functionality carry the links of the functionalities before it too.
LARGE_PNG = PNG_BYTES + b"\x00" * (3 * 1024 * 1024)

TWO_FUNCTIONALITIES = """{frontmatter}***implementation reqs***

- Implementation should be in Python.

***functional specs***

# {name}-first
The first screen looks like [one](resources/{name}-1.png) and [two](resources/{name}-2.png).

# {name}-second
The second screen looks like [three](resources/{name}-3.png){more}.
"""


def write_large_images_module(folder, name, base=None, fourth_image=False):
    resources = folder / "resources"
    resources.mkdir(exist_ok=True)
    for number in range(1, 5):
        (resources / f"{name}-{number}.png").write_bytes(LARGE_PNG)
    frontmatter = f"---\nbase: {base}\n---\n\n" if base else ""
    more = f" and [four](resources/{name}-4.png)" if fourth_image else ""
    (folder / f"{name}.plain").write_text(TWO_FUNCTIONALITIES.format(frontmatter=frontmatter, name=name, more=more))


def test_functionalities_whose_images_are_within_the_request_limit_pass(tmp_path, monkeypatch):
    write_large_images_module(tmp_path, "app")
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(GotPastTheCheck):
        render(module, NEW_API_RESPONSE)


def test_a_functionality_whose_images_are_over_the_request_limit_stops_the_render(tmp_path, monkeypatch):
    write_large_images_module(tmp_path, "app", fourth_image=True)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(LinkedImagesTooLarge) as raised:
        render(module, NEW_API_RESPONSE)

    message = plain2code.user_error_message(raised.value)
    assert "app:app-second" in message
    assert "12.0 MiB" in message
    assert "10 MiB" in message
    assert "app-first" not in message
    assert isinstance(raised.value, plain2code.EXPECTED_EXCEPTIONS)


def test_a_functionality_over_the_request_limit_in_a_base_module_stops_the_render(tmp_path, monkeypatch):
    write_large_images_module(tmp_path, "first", fourth_image=True)
    write_module(tmp_path, "second", "schema.json", b'{"type": "object"}', base="first", frid="show-second")
    module = load_module(tmp_path, monkeypatch, "second")

    with pytest.raises(LinkedImagesTooLarge) as raised:
        render(module, NEW_API_RESPONSE)

    assert "first:first-second" in str(raised.value)


def write_many_images_module(folder, count):
    resources = folder / "resources"
    resources.mkdir(exist_ok=True)
    links = []
    for number in range(1, count + 1):
        (resources / f"screen-{number}.png").write_bytes(PNG_BYTES)
        links.append(f"[screen {number}](resources/screen-{number}.png)")
    (folder / "app.plain").write_text(
        "***implementation reqs***\n\n- Implementation should be in Python.\n\n***functional specs***\n\n"
        f"# show-screens\nThe screens look like {', '.join(links)}.\n"
    )


def test_a_functionality_with_the_most_images_a_request_takes_passes(tmp_path, monkeypatch):
    write_many_images_module(tmp_path, plain2code.MAX_REQUEST_IMAGES)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(GotPastTheCheck):
        render(module, NEW_API_RESPONSE)


def test_a_functionality_with_one_image_more_stops_the_render(tmp_path, monkeypatch):
    write_many_images_module(tmp_path, plain2code.MAX_REQUEST_IMAGES + 1)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(LinkedImagesTooLarge) as raised:
        render(module, NEW_API_RESPONSE)

    message = str(raised.value)
    assert "The requests of functionality app:show-screens carry every image the module links up to and" in message
    assert "21 images, and one request takes at most 20" in message


def test_dry_run_stops_a_functionality_over_the_request_limits(tmp_path, monkeypatch):
    write_many_images_module(tmp_path, plain2code.MAX_REQUEST_IMAGES + 1)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(LinkedImagesTooLarge, match="21 images"):
        plain2code.validate_linked_resources(module)


def write_image_of_size_module(folder, size):
    write_module(folder, "app", "mockup.png", PNG_BYTES + b"\x00" * (size - len(PNG_BYTES)))


def test_an_image_of_the_most_the_api_takes_passes(tmp_path, monkeypatch):
    write_image_of_size_module(tmp_path, MAX_IMAGE_BYTES)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(GotPastTheCheck):
        render(module, NEW_API_RESPONSE)


def test_an_image_larger_than_the_api_takes_stops_the_render_and_dry_run(tmp_path, monkeypatch):
    write_image_of_size_module(tmp_path, MAX_IMAGE_BYTES + 1)
    module = load_module(tmp_path, monkeypatch, "app")

    with pytest.raises(UnsupportedImage) as raised:
        render(module, NEW_API_RESPONSE)
    with pytest.raises(UnsupportedImage):
        plain2code.validate_linked_resources(module)

    message = plain2code.user_error_message(raised.value)
    assert "'resources/mockup.png' in module 'app' is 3.5 MiB (3670017 bytes)" in message
    assert "at most 3.5 MiB (3670016 bytes)" in message
    assert isinstance(raised.value, plain2code.EXPECTED_EXCEPTIONS)
