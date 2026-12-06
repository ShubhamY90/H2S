import enum

import pytest

import click


def test_prefix_converts_to_full_choice():
    from click import Choice

    t = Choice(["production", "staging"], prefix_match=True)
    assert t.convert("prod", None, None) == "production"
    assert t.convert("s", None, None) == "staging"


def test_exact_match_wins_over_longer_choice():
    from click import Choice

    t = Choice(["test", "testing"], prefix_match=True)
    assert t.convert("test", None, None) == "test"
    assert t.convert("testi", None, None) == "testing"


def test_ambiguous_prefix_fails_listing_candidates():
    from click import Choice

    t = Choice(["alpha", "alpine", "beta"], prefix_match=True)
    with pytest.raises(click.BadParameter) as e:
        t.convert("al", None, None)
    msg = e.value.message
    assert "'al' is ambiguous" in msg
    assert "'alpha'" in msg and "'alpine'" in msg
    assert "beta" not in msg


def test_no_match_gives_invalid_choice_error():
    from click import Choice

    t = Choice(["production", "staging"], prefix_match=True)
    with pytest.raises(click.BadParameter) as e:
        t.convert("xyz", None, None)
    assert e.value.message == "'xyz' is not one of 'production', 'staging'."


def test_case_insensitive_prefix_returns_original_case():
    from click import Choice

    t = Choice(["Production", "Staging"], case_sensitive=False, prefix_match=True)
    assert t.convert("PROD", None, None) == "Production"
    assert t.convert("st", None, None) == "Staging"


def test_case_sensitive_prefix_does_not_ignore_case():
    from click import Choice

    t = Choice(["production"], prefix_match=True)
    with pytest.raises(click.BadParameter):
        t.convert("PROD", None, None)


def test_default_disabled_keeps_old_behaviour():
    from click import Choice

    t = Choice(["production", "staging"])
    assert t.prefix_match is False
    with pytest.raises(click.BadParameter) as e:
        t.convert("prod", None, None)
    assert e.value.message == "'prod' is not one of 'production', 'staging'."


def test_info_dict_includes_flag():
    from click import Choice

    assert "prefix_match" not in Choice(["a"]).to_info_dict()
    assert Choice(["a"], prefix_match=True).to_info_dict()["prefix_match"] is True


def test_option_integration(runner):
    from click import Choice

    @click.command()
    @click.option("--env", type=Choice(["production", "staging"], prefix_match=True))
    def cli(env):
        click.echo(env)

    r = runner.invoke(cli, ["--env", "prod"])
    assert r.exit_code == 0
    assert r.output == "production\n"

    r = runner.invoke(cli, ["--env", "x"])
    assert r.exit_code == 2
    assert "is not one of" in r.output


def test_enum_prefix():
    from click import Choice

    class Color(enum.Enum):
        RED = 1
        REDDISH = 2
        BLUE = 3

    t = Choice(Color, prefix_match=True)
    assert t.convert("BL", None, None) is Color.BLUE
    assert t.convert("RED", None, None) is Color.RED
    with pytest.raises(click.BadParameter):
        t.convert("RE", None, None)
