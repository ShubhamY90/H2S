# Command Aliases for `click`

## Motivation

Users often want short or alternative names for subcommands (e.g. `app rm` as a shortcut for `app remove`). This feature lets a command declare `aliases`, resolves them within a `Group`, and shows them in help output, without changing behaviour for commands that don't use aliases.

The repository is at `/app`.

## Requirements

### 1. `aliases` parameter and attribute on `Command`

- `click.Command.__init__` accepts a new optional keyword argument `aliases`: an iterable of strings (list, tuple, etc.) or `None`. The default is `None`.
- Every command has an attribute `aliases`, which is always a **list** of strings:
  - `None` or an empty iterable gives `[]`.
  - Otherwise it is a list copy of the given iterable, in the given order. For example, `click.Command("x", aliases=("a",)).aliases == ["a"]`.
- The `aliases` argument must also be accepted through the decorators `@click.command(...)` and `@group.command(...)`, and `@click.group(...)` / `@group.group(...)`. It is forwarded to the command class constructor like other keyword arguments. For example, `@cli.command(aliases=["rm", "del"])` produces a command whose `.aliases == ["rm", "del"]`.

### 2. Resolution in `Group`

- `Group.get_command(ctx, name)` returns the registered command whose primary name equals `name`. If there is none, it returns the command that lists `name` in its `aliases`. If neither matches, it returns `None`. For a command `remove` with aliases `["rm", "del"]`, `get_command(ctx, "remove")`, `get_command(ctx, "rm")` and `get_command(ctx, "del")` all return the same `Command` object, and `get_command(ctx, "nope")` returns `None`.
- `Group.list_commands(ctx)` returns only primary names (the keys of `Group.commands`), sorted as before. Aliases are never included. For the example above, with another command `add`, it returns `["add", "remove"]`.
- Aliases are not added as keys of `Group.commands`. `Group.commands` keeps only primary names, so `"del" not in cli.commands` when `del` is an alias of `remove`.

### 3. Registration validation (`Group.add_command`)

`Group.add_command(cmd, name=None)` (which `Group.command` / `Group.group` call to register) must raise `ValueError` in these cases. In every one of them the command must **not** be registered, so `Group.commands` is left unchanged. Validation happens before the command is stored.

- Any alias of `cmd` equals the name under which `cmd` is being registered (`name`, or `cmd.name` if `name` is not given). For example, `click.Command("x", aliases=["x"])` is rejected.
- `cmd.aliases` contains the same alias more than once (e.g. `["y", "y"]`).
- Any alias of `cmd` equals the primary name of an already registered command, or an alias of an already registered command.
- The name under which `cmd` is registered equals an alias of an already registered command. For example, after registering `remove` with alias `del`, `@cli.command(name="del")` raises `ValueError` and `"del"` is not in `cli.commands`.

Replacing a command: registering a command under a name that already exists (as a primary name) still replaces it, as before. When checking the new command against existing ones, the command being replaced is ignored. Its own aliases are not conflicts and its primary name is not a collision. Any other registered command's aliases and names still count. When `name` differs from `cmd.name`, the name used for all checks is the registration `name`.

Commands with no aliases must register exactly as before, apart from the "name equals an existing alias" check above.

### 4. Invocation

When a command is invoked through a group by an alias, it runs normally, and the name the user typed is what is reported:

- The subcommand's `ctx.info_name` is the typed token (e.g. `"rm"`), not the primary name.
- The parent context's `ctx.invoked_subcommand` is the typed token (e.g. `"rm"`).
- When invoked by the primary name, both are the primary name (as before).

This works in the normal (non-chained) flow. In chain mode (`chain=True`), aliases must also resolve and run: `cli a second` runs `first` then `second`. In chain mode `invoked_subcommand` keeps its existing behaviour (the existing `'*'` placeholder), which is unchanged. Unknown names still fail as before: `cli f` with no matching command exits with code 2 and prints `No such command 'f'.`.

### 5. Help output

In a group's `--help`, the "Commands" section lists each non-hidden command in the existing two-column layout (name column, then help column). For a command that has aliases, the **name column text** is the primary name followed by a space and the aliases in parentheses, comma-plus-space separated, in the order of the `aliases` list:

```
remove (rm, del)
```

- This is a single piece of text in the first column. Do not use a separate column for aliases. The literal substring `remove (rm, del)` must appear unbroken on one line of the output (it must not be split by wrapping). Existing column-width computation should account for the longer text as it does for any other name text.
- A command without aliases is shown exactly as before: just its name. If it has no help text, the line is just the name with surrounding whitespace only, so after stripping the line equals exactly `add`. Nothing extra (no parentheses, no placeholder text) is added.
- Help output for a group in which no command has aliases must contain no `(` character. Do not add any parenthesis to the output in that case.
- Hidden commands remain hidden.

## Examples

```python
@click.group()
def cli(): pass

@cli.command(aliases=["rm", "del"])
def remove(): click.echo("removed")

@cli.command()
def add(): click.echo("added")
```

- `cli rm` → prints `removed`.
- `cli --help` Commands section contains a line with `remove (rm, del)`, and a line which, stripped, is exactly `add`.
- `@cli.command(aliases=["add"]) def other(): ...` → raises `ValueError`; `"other" not in cli.commands`.
- `cli.add_command(click.Command("x", aliases=["y", "y"]))` → raises `ValueError`; `"x" not in cli.commands`.

## Out of scope / constraints

- Existing behaviour must not change: commands and groups without aliases behave exactly as before (resolution, listing, help text, error messages such as `No such command 'f'.`, exit code 2).
- Aliases are not shell-completion, shortcut-prefix or case-insensitive matching features. Matching is exact.
- No changes to how `Command` (non-group) is invoked on its own.
- No new dependencies. Do not modify existing tests. The repository is at `/app`.
