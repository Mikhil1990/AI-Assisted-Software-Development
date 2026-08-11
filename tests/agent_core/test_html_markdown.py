from agent_core.integrations.html_markdown import html_to_markdown


def test_headings_and_paragraphs():
    html = "<h1>Title</h1><p>Some text.</p>"
    md = html_to_markdown(html)
    assert "# Title" in md
    assert "Some text." in md


def test_bold_italic_code():
    html = "<p>This is <strong>bold</strong>, <em>italic</em>, and <code>code</code>.</p>"
    md = html_to_markdown(html)
    assert "**bold**" in md
    assert "*italic*" in md
    assert "`code`" in md


def test_link():
    html = '<p>See <a href="https://example.com">the docs</a>.</p>'
    md = html_to_markdown(html)
    assert "[the docs](https://example.com)" in md


def test_bulleted_list():
    html = "<ul><li>one</li><li>two</li></ul>"
    md = html_to_markdown(html)
    assert "- one" in md
    assert "- two" in md


def test_script_and_style_are_stripped():
    html = "<style>.x{color:red}</style><p>Visible</p><script>alert(1)</script>"
    md = html_to_markdown(html)
    assert "Visible" in md
    assert "alert" not in md
    assert "color:red" not in md


def test_code_block_pre():
    html = "<pre>def f():\n    pass</pre>"
    md = html_to_markdown(html)
    assert "```" in md
    assert "def f():" in md
