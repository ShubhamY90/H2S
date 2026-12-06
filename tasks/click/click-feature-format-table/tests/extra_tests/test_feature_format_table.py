import pytest


def test_basic_widths():
    import click

    out = click.format_table([["a", "bbb"], ["cccc", "d"]])
    assert out == "a     bbb\ncccc  d"


def test_headers_and_separator():
    import click

    out = click.format_table([["x", "1"], ["yyy", "22"]], headers=["name", "n"])
    assert out == "name  n\n----  --\nx     1\nyyy   22"


def test_align_right_center_left():
    import click

    out = click.format_table(
        [["a", "b", "c"], ["aaaa", "bbbb", "cccc"]], align=["r", "c", "l"]
    )
    assert out.split("\n") == ["   a   b    c", "aaaa  bbbb  cccc"]


def test_center_odd_padding_extra_on_right():
    import click

    out = click.format_table([["ab"], ["abcde"]], align=["c"])
    assert out.split("\n") == [" ab", "abcde"]


def test_invalid_align():
    import click

    with pytest.raises(ValueError):
        click.format_table([["a"]], align=["x"])
    with pytest.raises(ValueError):
        click.format_table([["a"]], align=["L"])


def test_ansi_ignored_in_width():
    import click

    styled = click.style("hi", fg="red")
    out = click.format_table([[styled, "1"], ["hello", "2"]])
    lines = out.split("\n")
    assert lines[0] == f"{styled}     1"
    assert lines[1] == "hello  2"


def test_wide_text():
    import click

    out = click.format_table([["日本", "x"], ["ab", "y"]])
    assert out.split("\n") == ["日本  x", "ab    y"]


def test_mismatched_rows_raise():
    import click

    with pytest.raises(ValueError):
        click.format_table([["a", "b"], ["c"]])
    with pytest.raises(ValueError):
        click.format_table([["a", "b"]], headers=["h"])


def test_empty_and_trailing_whitespace():
    import click

    assert click.format_table([]) == ""
    assert click.format_table([], headers=["a", "b"]) == "a  b\n-  -"
    out = click.format_table([["a", ""], ["bb", "c"]])
    assert out.split("\n") == ["a", "bb  c"]


def test_echo_table(capsys):
    import click

    click.echo_table([["a", "b"]], headers=["h1", "h2"])
    assert capsys.readouterr().out == "h1  h2\n--  --\na   b\n"
    click.echo_table([])
    assert capsys.readouterr().out == ""
