# Built-in `help` subcommand for click groups

## Motivation

Many CLI tools offer `tool help <command>` as an alternative to `tool <command> --help`. Click currently has no built-in way to provide this. Add a reusable `help` subcommand that can be attached to any `click.Group`, either with a decorator or with a method call.

## Requirements

### 1. Public API

1. **`click.help_command`**: a decorator exported from the top-level `click` package (`from click import help_command`, and `click.help_command`).
   - It takes a `Group` and returns that same `Group` object, after adding the `help` subcommand to it.
   - It must work in both forms:
     - Bare: `help_command(group)` or `@click.help_command` placed above `@click.group()`. It returns the group.
     - Called with keyword arguments: `help_command(hidden=True)(group)` or `@click.help_command(hidden=True)`. `hidden` is keyword-only and defaults to `False`.
   - Using it must not wrap or replace the group. The return value is an instance of `click.Group`, and `group.commands["help"]` exists afterward.

2. **`Group.add_help_command(hidden: bool = False) -> Command`**: a method on `click.Group`.
   - Registers a command named `"help"` on the group and returns that new `Command` object. This is the same object stored in `group.commands["help"]`.
   - `hidden` is passed through to the command's `hidden` attribute. `group.commands["help"].hidden` must be `True` when `hidden=True`.

### 2. Behaviour of the `help` command

The command accepts zero or more positional arguments (`help [COMMAND...]`). Each argument is a command name, resolved one level at a time starting from the group the command was added to.

- **No arguments** (`app help`): prints the group's own help text and exits with code 0. The output is identical to `app --help`.
- **One name** (`app help sub`): prints exactly the same text as `app sub --help`, exit code 0. For example, the usage line reads `Usage: app sub [OPTIONS]`, using the proper command path.
- **Nested names** (`app help grp leaf`): descends through nested groups and prints the same text as `app grp leaf --help`. `app help grp` prints the same text as `app grp --help`.
- **Unknown name**: if any name cannot be resolved, a `click.UsageError` is raised. Its message is `No such command 'NAME'.` (the name is shown with Python `repr` quoting, e.g. `No such command 'nope'.`). With the normal Click runner and standalone mode this means exit code 2, and the message appears in the output. This applies at any depth: `app help nope`, `app help grp nope`.
- **Descending through a non-group**: if a name is given after a command that is not a group (e.g. `app help sub deeper`), it is treated as an unknown name: the same `UsageError` with `No such command 'deeper'.` and exit code 2.
- The help text must be computed with the correct context chain (parent contexts and `info_name`s), so that the usage line shows the full command path (e.g. `app grp leaf`), exactly as `--help` does.
- The `help` command's own help text (as shown in the group's command listing) is exactly: `Show the help of a command.`

### 3. Hiding

- Default (`hidden=False`): the `help` command appears in the group's `--help` command listing, with the description `Show the help of a command.`
- With `hidden=True`: the `help` command does not appear in the group's `--help` listing at all (neither its name nor its description), but it is still invokable (`app help sub` works and exits 0).

### 4. Conflicts

- If the group already has a command named `help` (a user-defined one, or one added by a previous `add_help_command()` call), `add_help_command()` (and therefore `help_command`) must raise `ValueError` and leave the existing command in place and untouched. The existing command must still be what `group.commands["help"]` returns and must still run when invoked.
- The ValueError message should be: `The group already has a 'help' command.`

## Examples

```python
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
def leaf():
    """Leaf help."""

click.help_command(app)
```

```
$ app help sub          # same output as: app sub --help
Usage: app sub [OPTIONS]
...

$ app help grp leaf     # same output as: app grp leaf --help

$ app help nope
Usage: app [OPTIONS] COMMAND [ARGS]...
Try 'app --help' for help.

Error: No such command 'nope'.     # exit code 2
```

## Out of scope / constraints

- Existing Click behaviour must not change. Only the `help_command` decorator and `Group.add_help_command` are added.
- Do not add new dependencies.
- No support for shell completion of the `help` arguments, aliases, or changing the name `help`.
- The repository is at `/app`. The messages `Show the help of a command.` and `No such command {name!r}.` should go through Click's existing gettext helper (`_`) like other user-facing strings.
