import re

import pytest


def test_default_returns_string():
    import click

    t = click.Regex(r"\d+-\d+")
    assert t.convert("12-34", None, None) == "12-34"


def test_fullmatch_not_search():
    import click

    t = click.Regex(r"\d+")
    for bad in ("12a", "a12", ""):
        with pytest.raises(click.BadParameter):
            t.convert(bad, None, None)


def test_match_result():
    import click

    t = click.Regex(r"(\w+)@(\w+)", result="match")
    m = t.convert("bob@home", None, None)
    assert isinstance(m, re.Match)
    assert m.group(1) == "bob"
    assert m.group(0) == "bob@home"


def test_groups_result():
    import click

    t = click.Regex(r"(\w+)@(\w+?)(x)?", result="groups")
    assert t.convert("bob@home", None, None) == ("bob", "home", None)


def test_failure_message_mentions_pattern():
    import click

    t = click.Regex(r"\d+")
    with pytest.raises(click.BadParameter) as ei:
        t.convert("abc", None, None)
    assert ei.value.message == "'abc' does not match the pattern '\\\\d+'."


def test_flags_honoured():
    import click

    assert click.Regex("abc", flags=re.I).convert("AbC", None, None) == "AbC"
    with pytest.raises(click.BadParameter):
        click.Regex("abc").convert("AbC", None, None)


def test_invalid_result_raises():
    import click
    from click.types import RegexParamType

    with pytest.raises(ValueError):
        click.Regex("a", result="bogus")
    with pytest.raises(ValueError):
        RegexParamType("a", result="")


def test_class_alias():
    import click
    from click.types import RegexParamType

    assert click.Regex is RegexParamType
    assert isinstance(click.Regex("a"), click.ParamType)


def test_option_integration_and_metavar():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--code", type=click.Regex(r"([A-Z]+)-(\d+)", result="groups"))
    def cli(code):
        click.echo(repr(code))

    runner = CliRunner()
    r = runner.invoke(cli, ["--code", "AB-12"])
    assert r.exit_code == 0
    assert r.output.strip() == "('AB', '12')"

    r = runner.invoke(cli, ["--code", "ab-12"])
    assert r.exit_code == 2
    assert "does not match the pattern" in r.output

    r = runner.invoke(cli, ["--help"])
    assert "--code REGEX" in r.output


def test_convert_type_untouched():
    import click
    from click.types import convert_type

    t = click.Regex("a")
    assert convert_type(t) is t
    assert convert_type(str) is click.STRING
