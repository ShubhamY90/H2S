import pytest

import click
from click.testing import CliRunner


def make_cli():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    def remove():
        click.echo("removed")

    @cli.command()
    def add():
        click.echo("added")

    return cli


def test_aliases_attribute():
    cli = make_cli()
    assert cli.commands["remove"].aliases == ["rm", "del"]
    assert cli.commands["add"].aliases == []
    assert click.Command("x", aliases=("a",)).aliases == ["a"]


def test_get_command_resolves_aliases():
    cli = make_cli()
    ctx = click.Context(cli)
    remove = cli.commands["remove"]
    assert cli.get_command(ctx, "remove") is remove
    assert cli.get_command(ctx, "rm") is remove
    assert cli.get_command(ctx, "del") is remove
    assert cli.get_command(ctx, "nope") is None


def test_list_commands_primary_only():
    cli = make_cli()
    assert cli.list_commands(click.Context(cli)) == ["add", "remove"]


def test_help_shows_aliases():
    result = CliRunner().invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "remove (rm, del)" in result.output
    lines = [x.strip() for x in result.output.splitlines()]
    assert any(x == "add" for x in lines)


def test_alias_collides_with_command_name():
    cli = make_cli()
    with pytest.raises(ValueError):

        @cli.command(aliases=["add"])
        def other():
            pass

    assert "other" not in cli.commands


def test_alias_collides_with_alias_and_name_with_alias():
    cli = make_cli()
    with pytest.raises(ValueError):

        @cli.command(aliases=["rm"])
        def other():
            pass

    assert "other" not in cli.commands

    with pytest.raises(ValueError):

        @cli.command(name="del")
        def third():
            pass

    assert "del" not in cli.commands


def test_duplicate_alias_within_command():
    cli = make_cli()
    with pytest.raises(ValueError):
        cli.add_command(click.Command("x", aliases=["y", "y"]))
    with pytest.raises(ValueError):
        cli.add_command(click.Command("x", aliases=["x"]))
    assert "x" not in cli.commands


def test_invoke_by_alias_reports_typed_name():
    seen = {}

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.pass_context
    def remove(ctx):
        seen["info_name"] = ctx.info_name
        seen["parent_sub"] = ctx.parent.invoked_subcommand
        click.echo("removed")

    result = CliRunner().invoke(cli, ["rm"])
    assert result.output == "removed\n"
    assert seen == {"info_name": "rm", "parent_sub": "rm"}

    seen.clear()
    CliRunner().invoke(cli, ["remove"])
    assert seen == {"info_name": "remove", "parent_sub": "remove"}


def test_chain_mode_alias():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["a"])
    def first():
        click.echo("first")

    @cli.command()
    def second():
        click.echo("second")

    result = CliRunner().invoke(cli, ["a", "second"])
    assert result.output == "first\nsecond\n"


def test_no_aliases_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def foo():
        pass

    assert foo.aliases == []
    assert cli.get_command(click.Context(cli), "f") is None
    result = CliRunner().invoke(cli, ["--help"])
    assert "  foo" in result.output
    assert "(" not in result.output
    result = CliRunner().invoke(cli, ["f"])
    assert result.exit_code == 2
    assert "No such command 'f'." in result.output
