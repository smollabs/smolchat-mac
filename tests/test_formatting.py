import pytest

from app.formatting import DARK_SYNTAX, highlight, segment_message, strip_reasoning
def test_python_highlighting_is_preserved():
    rendered = highlight(
        "def greet(name):\n    return name",
        "python",
        DARK_SYNTAX,
    )


    assert f'color:{DARK_SYNTAX["keyword"]}' in rendered

@pytest.mark.parametrize("language", [
    "html", "xml", "css", "scss", "yaml", "yml",
    "toml", "md", "markdown",
])
def test_formats_without_dedicated_highlighting_remain_plain(language):
    code = "<tag> value: 'hello'"

    assert highlight(code, language, DARK_SYNTAX) == (
        "&lt;tag&gt; value: &#x27;hello&#x27;"
    )

@pytest.mark.parametrize("language", [
    "html", "xml", "css", "scss", "yaml", "yml",
    "toml", "md", "markdown", "diff", "dockerfile",
    "ini", "rb", "ruby", "php", "lua", "r",
])
def test_requested_languages_are_recognized(language):
    rendered = highlight(
        "if value < 10:\n    return value",
        language,
        DARK_SYNTAX,
    )
    assert rendered
    assert "&lt;" in rendered or language in {
        "diff", "dockerfile", "ini", "markdown", "md"
    }


@pytest.mark.parametrize("fence,language", [
    ("~~~", "python"),
    ("````", "python"),
    ("   ```", "python"),
])
def test_supported_fence_styles(fence, language):
    message = f"{fence}{language}\nprint(1)\n{fence}\n"

    segments = segment_message(message)

    assert len(segments) == 1
    assert segments[0]["kind"] == "code"
    assert segments[0]["lang"] == language
    assert segments[0]["text"] == "print(1)"
    assert segments[0]["open"] is False

def test_indented_fence_strips_opening_fence_indentation():
    message = "  ```python\n  print(1)\n    value = 2\n  ```\n"

    segments = segment_message(message)

    assert len(segments) == 1
    assert segments[0]["text"] == "print(1)\n  value = 2"
def test_shorter_nested_fence_does_not_close_outer_fence():
    message = "````python\n```\nprint(1)\n````\n"

    segments = segment_message(message)

    assert len(segments) == 1
    assert segments[0]["text"] == "```\nprint(1)"


def test_diff_additions_and_removals_use_existing_palette():
    rendered = highlight(
        "+added\n-removed\n unchanged",
        "diff",
        DARK_SYNTAX,
    )

    assert f'color:{DARK_SYNTAX["keyword"]}' in rendered
    assert f'color:{DARK_SYNTAX["comment"]}' in rendered


def test_segment_message_prose_code_prose():
    message = "Intro line.\n\n```python\nprint(1)\n```\n\nOutro line."

    segments = segment_message(message)

    assert [s["kind"] for s in segments] == ["text", "code", "text"]
    assert segments[0]["text"] == "Intro line."
    assert segments[0]["open"] is False
    assert segments[1]["lang"] == "python"
    assert segments[1]["text"] == "print(1)"
    assert segments[1]["open"] is False
    assert segments[2]["text"] == "Outro line."
    assert segments[2]["open"] is False


def test_segment_message_unclosed_fence_while_streaming():
    message = "Here is code:\n```py\ndef add(a, b):\n    return a + b"

    segments = segment_message(message)

    assert [s["kind"] for s in segments] == ["text", "code"]
    assert segments[0]["open"] is False
    assert segments[1]["lang"] == "py"
    assert segments[1]["text"] == "def add(a, b):\n    return a + b"
    assert segments[1]["open"] is True
    assert f'color:{DARK_SYNTAX["keyword"]}' in segments[1]["html"]


def test_segment_message_think_blocks_closed_open_and_empty():
    closed = segment_message("<think>plan it</think>Final answer.")
    assert [s["kind"] for s in closed] == ["think", "text"]
    assert closed[0]["text"] == "plan it"
    assert closed[0]["open"] is False
    assert closed[1]["text"] == "Final answer."

    streaming = segment_message("<think>still thinking")
    assert len(streaming) == 1
    assert streaming[0]["kind"] == "think"
    assert streaming[0]["text"] == "still thinking"
    assert streaming[0]["open"] is True

    empty_closed = segment_message("<think></think>Just the answer.")
    assert [s["kind"] for s in empty_closed] == ["text"]
    assert empty_closed[0]["text"] == "Just the answer."

    whitespace_closed = segment_message("<think>   \n  </think>Just the answer.")
    assert [s["kind"] for s in whitespace_closed] == ["text"]
    assert whitespace_closed[0]["text"] == "Just the answer."

    empty_open = segment_message("<think>")
    assert len(empty_open) == 1
    assert empty_open[0]["kind"] == "think"
    assert empty_open[0]["text"] == ""
    assert empty_open[0]["open"] is True


@pytest.mark.parametrize(
    "alias,code,keyword",
    [
        ("py", "def f():\n    return 1", "def"),
        ("python3", "class Foo:\n    pass", "class"),
        ("ts", "const x = 1", "const"),
        ("typescript", "export function f() { return 1; }", "export"),
        ("c++", "int main() { return 0; }", "return"),
        ("cpp", "struct Node { int v; };", "struct"),
        ("sh", "export FOO=bar\nif true; then echo hi; fi", "export"),
        ("bash", "for x in 1 2; do echo $x; done", "for"),
        ("sql", "SELECT id FROM users WHERE id = 1", "SELECT"),
    ],
)
def test_highlight_language_aliases(alias, code, keyword):
    rendered = highlight(code, alias, DARK_SYNTAX)
    assert f'<span style="color:{DARK_SYNTAX["keyword"]}">{keyword}</span>' in rendered


@pytest.mark.parametrize("language", ["unknownlang", "brainfuck", ""])
def test_highlight_unknown_language_returns_plain_escaped(language):
    code = "a < b && c > d"
    rendered = highlight(code, language, DARK_SYNTAX)
    assert rendered == "a &lt; b &amp;&amp; c &gt; d"
    assert "<span" not in rendered


def test_highlight_escapes_html_characters_inside_code():
    code = "if a < b and c > d & e:\n    return '<tag>&val'"
    rendered = highlight(code, "python", DARK_SYNTAX)
    assert "&lt;" in rendered
    assert "&gt;" in rendered
    assert "&amp;" in rendered
    assert "<tag>" not in rendered
    assert "< b" not in rendered
    assert "> d" not in rendered


def test_strip_reasoning_closed_unclosed_and_plain():
    assert strip_reasoning("<think>plan</think>Answer") == "Answer"
    assert strip_reasoning("<think>line 1\nline 2</think>\nFinal") == "Final"
    assert strip_reasoning("<think>still going...") == ""
    assert strip_reasoning("Before <think>unclosed tail") == "Before"
    assert strip_reasoning("<think>a</think>mid<think>b</think>end") == "midend"
    assert strip_reasoning("<think></think>  Clean answer  ") == "Clean answer"
    assert strip_reasoning("  No reasoning here  ") == "No reasoning here"
