"""The linked resources list a render prints for each functionality."""

from plain_parser.loaders import LinkedImage

from plain2code_console import Plain2CodeConsole


def printed_lines(monkeypatch, resources_list, linked_resources):
    console = Plain2CodeConsole()
    lines = []
    monkeypatch.setattr(console, "debug", lambda message, **kwargs: lines.append(message))
    monkeypatch.setattr(console, "input", lambda *args, **kwargs: None)
    console.print_resources(resources_list, linked_resources)
    return lines


def test_an_image_shows_its_type_and_size_instead_of_tokens(monkeypatch):
    image = LinkedImage("image/png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 3064)

    lines = printed_lines(
        monkeypatch, [{"text": "the mockup", "target": "resources/mockup.png"}], {"resources/mockup.png": image}
    )

    assert lines == ["Linked resources:", "- the mockup (resources/mockup.png, image/png, 3.0 KiB)"]


def test_a_text_resource_still_shows_its_token_count(monkeypatch):
    lines = printed_lines(monkeypatch, [{"text": "the schema", "target": "schema.json"}], {"schema.json": "abcd" * 10})

    assert lines[1].startswith("- the schema (schema.json, ") and lines[1].endswith(" tokens)")


def test_sizes_are_shown_in_bytes_kib_or_mib(monkeypatch):
    sizes = {"a.png": 512, "b.png": 1536, "c.jpg": 3 * 1024 * 1024}
    resources = {name: LinkedImage("image/png", b"x" * size) for name, size in sizes.items()}

    lines = printed_lines(monkeypatch, [{"text": name, "target": name} for name in sizes], resources)

    assert [line.rsplit(", ", 1)[1] for line in lines[1:]] == ["512 bytes)", "1.5 KiB)", "3.0 MiB)"]
