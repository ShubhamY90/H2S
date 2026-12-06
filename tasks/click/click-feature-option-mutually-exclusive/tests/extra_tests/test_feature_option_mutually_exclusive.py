import pytest

import click
from click.testing import CliRunner


def _cli(**json_kwargs):
    @click.command()
    @click.option("--json", "json_", is_flag=True, **json_kwargs)
    @click.option("--yaml", "yaml_", is_flag=True)
    def cli(json_, yaml_):
        click.echo(f"json={json_} yaml={yaml_}")

    return cli


def test_conflict_fails_with_usage_error():
    cli = _cli(mutually_exclusive=["yaml_"])
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert "Option --json cannot be used with --yaml." in result.output


def test_single_option_ok():
    cli = _cli(mutually_exclusive=["yaml_"])
    runner = CliRunner()
    r = runner.invoke(cli, ["--json"])
    assert r.exit_code == 0
    assert r.output == "json=True yaml=False\n"
    r = runner.invoke(cli, ["--yaml"])
    assert r.exit_code == 0
    assert r.output == "json=False yaml=True\n"
    assert runner.invoke(cli, []).exit_code == 0


def test_symmetric_declared_on_one_side():
    cli = _cli(mutually_exclusive=["yaml_"])
    result = CliRunner().invoke(cli, ["--yaml", "--json"])
    assert result.exit_code == 2
    assert "Option --json cannot be used with --yaml." in result.output

    # Declared only on the other option.
    @click.command()
    @click.option("--json", "json_", is_flag=True)
    @click.option("--yaml", "yaml_", is_flag=True, mutually_exclusive=["json_"])
    def cli2(json_, yaml_):
        pass

    result = CliRunner().invoke(cli2, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert "Option --yaml cannot be used with --json." in result.output


def test_environment_does_not_count():
    @click.command()
    @click.option("--a", envvar="ME_A", mutually_exclusive=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, ["--b", "2"], env={"ME_A": "1"})
    assert result.exit_code == 0
    assert result.output == "1|2\n"

    result = CliRunner().invoke(cli, ["--a", "1", "--b", "2"], env={"ME_A": "1"})
    assert result.exit_code == 2


def test_defaults_do_not_count():
    @click.command()
    @click.option("--a", default="x", mutually_exclusive=["b"])
    @click.option("--b", default="y")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    runner = CliRunner()
    assert runner.invoke(cli, []).output == "x|y\n"
    assert runner.invoke(cli, ["--a", "1"]).output == "1|y\n"
    assert runner.invoke(cli, ["--b", "2"]).output == "x|2\n"
    assert runner.invoke(cli, ["--a", "1", "--b", "2"]).exit_code == 2


def test_default_map_does_not_count():
    @click.command()
    @click.option("--a", mutually_exclusive=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, ["--b", "2"], default_map={"a": "1"})
    assert result.exit_code == 0
    assert result.output == "1|2\n"


def test_unknown_name_raises_on_invocation():
    @click.command()
    @click.option("--json", mutually_exclusive=["nope"])
    def cli(json):
        pass

    # Declaring is fine; the error appears when the command is invoked.
    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, (TypeError, RuntimeError))
    assert "nope" in str(result.exception)

    result = CliRunner().invoke(cli, ["--json", "x"])
    assert isinstance(result.exception, (TypeError, RuntimeError))


def test_to_info_dict_and_help_unchanged():
    cli = _cli(mutually_exclusive=["yaml_"])
    info = cli.to_info_dict(click.Context(cli))
    by_name = {p["name"]: p for p in info["params"]}
    assert by_name["json_"]["mutually_exclusive"] == ["yaml_"]
    assert "mutually_exclusive" not in by_name["yaml_"]

    plain = CliRunner().invoke(_cli(), ["--help"]).output
    with_me = CliRunner().invoke(cli, ["--help"]).output
    assert plain == with_me
    assert "exclusive" not in with_me


def test_multiple_conflicts_and_default_attribute():
    @click.command()
    @click.option("-a", "--aa", mutually_exclusive=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cli(aa, b, c):
        click.echo("ok")

    runner = CliRunner()
    assert runner.invoke(cli, ["--b", "1", "--c", "2"]).output == "ok\n"
    r = runner.invoke(cli, ["-a", "1", "--c", "2"])
    assert r.exit_code == 2
    assert "Option --aa cannot be used with --c." in r.output
    assert click.Option(["--x"]).mutually_exclusive == []
    assert click.Option(["--x"], mutually_exclusive="y").mutually_exclusive == ["y"]
