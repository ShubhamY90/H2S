import pytest

import click
from click.testing import CliRunner


def _cli(**kwargs):
    @click.command()
    @click.option("-v", "verbose", count=True, **kwargs)
    def cli(verbose):
        click.echo(f"v={verbose}")

    return cli


@pytest.mark.parametrize(("args", "expected"), [([], 0), (["-v"], 1), (["-vvv"], 3)])
def test_within_limit(args, expected):
    result = CliRunner().invoke(_cli(max_count=3), args)
    assert result.exit_code == 0
    assert result.output == f"v={expected}\n"


@pytest.mark.parametrize("args", [["-vvvv"], ["-v", "-v", "-v", "-v"]])
def test_exceeding_limit_fails(args):
    result = CliRunner().invoke(_cli(max_count=3), args)
    assert result.exit_code == 2
    assert "maximum: 3" in result.output
    assert "at most 3 times" in result.output


def test_clamp():
    result = CliRunner().invoke(_cli(max_count=3, clamp_count=True), ["-vvvvvv"])
    assert result.exit_code == 0
    assert result.output == "v=3\n"


def test_clamp_not_applied_below_limit():
    result = CliRunner().invoke(_cli(max_count=3, clamp_count=True), ["-vv"])
    assert result.output == "v=2\n"


def test_default_unchanged():
    result = CliRunner().invoke(_cli(), ["-vvvvvvvvvv"])
    assert result.exit_code == 0
    assert result.output == "v=10\n"
    opt = _cli().params[0]
    assert opt.max_count is None
    assert opt.clamp_count is False


def test_max_count_on_non_count_option():
    with pytest.raises(TypeError, match="'max_count' is only valid with 'count'"):
        click.Option(["-v"], max_count=3)
    with pytest.raises(TypeError, match="'max_count' is only valid with 'count'"):
        click.Option(["--flag"], is_flag=True, max_count=3)


@pytest.mark.parametrize("value", [0, -1])
def test_max_count_below_one(value):
    with pytest.raises(ValueError):
        click.Option(["-v"], count=True, max_count=value)


def test_max_count_one_boundary():
    cli = _cli(max_count=1)
    assert CliRunner().invoke(cli, ["-v"]).output == "v=1\n"
    result = CliRunner().invoke(cli, ["-vv"])
    assert result.exit_code == 2
    assert "maximum: 1" in result.output
