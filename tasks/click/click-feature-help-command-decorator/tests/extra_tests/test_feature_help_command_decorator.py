import pytest

from click.testing import CliRunner


def make_app():
    import click

    @click.group()
    def app():
        """App help."""

    @app.command()
    @click.option("--x", help="An x.")
    def sub(x):
        """Sub help."""

    @app.group()
    def grp():
        """Grp help."""

    @grp.command()
    @click.option("--y", help="A y.")
    def leaf(y):
        """Leaf help."""

    return app


def test_decorator_bare_and_exported():
    import click

    app = click.help_command(make_app())
    assert isinstance(app, click.Group)
    assert "help" in app.commands


def test_no_args_prints_group_help():
    import click

    app = click.help_command(make_app())
    r = CliRunner().invoke(app, ["help"])
    assert r.exit_code == 0
    assert r.output == CliRunner().invoke(app, ["--help"]).output
    assert "App help." in r.output


def test_sub_matches_sub_help():
    import click

    app = click.help_command(make_app())
    r = CliRunner().invoke(app, ["help", "sub"])
    assert r.exit_code == 0
    assert r.output == CliRunner().invoke(app, ["sub", "--help"]).output
    assert "Usage: app sub [OPTIONS]" in r.output


def test_nested_path():
    import click

    app = click.help_command(make_app())
    r = CliRunner().invoke(app, ["help", "grp", "leaf"])
    assert r.exit_code == 0
    assert r.output == CliRunner().invoke(app, ["grp", "leaf", "--help"]).output
    r = CliRunner().invoke(app, ["help", "grp"])
    assert r.output == CliRunner().invoke(app, ["grp", "--help"]).output


def test_unknown_name():
    import click

    app = click.help_command(make_app())
    r = CliRunner().invoke(app, ["help", "nope"])
    assert r.exit_code == 2
    assert "No such command 'nope'." in r.output


def test_unknown_nested_and_through_non_group():
    import click

    app = click.help_command(make_app())
    r = CliRunner().invoke(app, ["help", "grp", "nope"])
    assert r.exit_code == 2
    assert "No such command 'nope'." in r.output
    r = CliRunner().invoke(app, ["help", "sub", "deeper"])
    assert r.exit_code == 2
    assert "No such command 'deeper'." in r.output


def test_hidden():
    import click

    shown = click.help_command(make_app())
    assert "Show the help of a command." in CliRunner().invoke(shown, ["--help"]).output
    hidden = make_app()
    hidden.add_help_command(hidden=True)
    out = CliRunner().invoke(hidden, ["--help"]).output
    assert "Show the help of a command." not in out
    assert "  help " not in out
    assert CliRunner().invoke(hidden, ["help", "sub"]).exit_code == 0
    deco = click.help_command(hidden=True)(make_app())
    assert deco.commands["help"].hidden is True


def test_existing_help_command_not_overridden():
    import click

    app = make_app()

    @app.command("help")
    def mine():
        click.echo("mine")

    with pytest.raises(ValueError):
        app.add_help_command()
    assert app.commands["help"] is mine
    assert CliRunner().invoke(app, ["help"]).output == "mine\n"


def test_add_twice_raises():
    app = make_app()
    app.add_help_command()
    with pytest.raises(ValueError):
        app.add_help_command()
