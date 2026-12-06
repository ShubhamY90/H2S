# Mutually Exclusive Options for `click.Option`

## Motivation

Commands often have options that make no sense together (e.g. `--json` and `--yaml` output formats). Today each command has to hand-write that check. This feature adds a declarative `mutually_exclusive` argument to `click.Option`. Click then rejects, during argument parsing, any command line that supplies two conflicting parameters.

The repo is at `/app`.

## Requirements

### 1. New `Option` argument and attribute

- `click.Option.__init__` accepts a new keyword argument `mutually_exclusive`. It is a sequence of strings and defaults to `None`.
- Each string is the **parameter name** of another parameter on the same command. This is the Python name (`param.name`), not the option string. For example, with `@click.option("--yaml", "yaml_", ...)` the name is `"yaml_"`. With `@click.option("--b")` the name is `"b"`.
- The value is stored on the instance as the attribute `Option.mutually_exclusive`, which is always a `list`:
  - `click.Option(["--x"]).mutually_exclusive == []` (default `None` gives an empty list).
  - A single plain `str` is treated as a one-element list: `click.Option(["--x"], mutually_exclusive="y").mutually_exclusive == ["y"]`. It must not be split into characters.
  - Any other sequence is converted to a list preserving order.
- The argument works with every kind of option (flags and options that take values).

### 2. Conflict detection

- A conflict exists between two parameters A and B if A declares B in `mutually_exclusive`, **or** B declares A. The relationship is symmetric. Declaring it on one side is enough.
- A conflict is raised only when **both** parameters were supplied on the command line. A parameter counts as supplied only if its parameter source is `ParameterSource.COMMANDLINE`. Values that come from any other source do not count. This includes defaults, environment variables and the context's `default_map`. The `default_map` is the existing `default_map` argument to `Context`, which `CliRunner().invoke(cli, args, default_map=...)` forwards. Nothing new is needed to support it.
- When a conflict is detected, raise `click.UsageError`. The command exits with code 2 and the usual usage error output is shown.
- Check timing: the check runs once all parameters of the command have been processed during argument parsing. It runs on every parse of the command, including when no arguments are given. It must be implemented at command level, so that it also runs for commands whose other parameters never mention the name.
- It does not run when the context uses `resilient_parsing`, which is used for shell completion. In that case no conflict error is raised, but the unknown-name check below still applies.
- If more than one conflict exists, raising an error for the first one found is enough. Tests only exercise a single conflict.

### 3. Error message format

The message is exactly:

```
Option {name} cannot be used with {other}.
```

- It ends with a period.
- `{name}` is the label of the option that **declares** the conflict. `{other}` is the label of the other, conflicting parameter.
- If the conflict is declared on both sides, either option may be used as `{name}`. Tests do not depend on which one.
- If only one side declares it, `{name}` is the declaring option, regardless of the order of the flags on the command line. For example, `--yaml` declares `json_` and the command line is `--json --yaml`. The message is `Option --yaml cannot be used with --json.`. If `--json` declares `yaml_` and the command line is `--yaml --json`, the message is `Option --json cannot be used with --yaml.`.
- The label of a parameter is its longest option string from `param.opts`, with the longest compared by string length. For `@click.option("-a", "--aa")` the label is `--aa`. If the parameter has no option strings, use its `human_readable_name`.
- If an option declares several names (e.g. `mutually_exclusive=["b", "c"]`), the message names only the conflicting partner that was actually supplied. For example, `-a 1 --c 2` gives `Option --aa cannot be used with --c.`, not `--b`. No conflict arises from `b` and `c` being used together, since they do not declare each other.
- The message is passed through click's translation function `_()` as the template `"Option {name} cannot be used with {other}."`, with the two values formatted into it. The usage error carries the context, so it prints the normal usage line and `Error:` prefix. The tests check that the message appears in the output.

### 4. Unknown names

- If a name in `mutually_exclusive` does not match the `name` of any parameter of the command, an exception that is an instance of `RuntimeError` is raised. A `TypeError` is also acceptable, but use `RuntimeError`.
- Declaring the option is fine. The error appears only when the command is parsed or invoked, i.e. in the same parse step as the conflict check, and it surfaces as `result.exception` in `CliRunner`.
- The exception message must contain the unknown name (e.g. `nope`). It should also identify the option and the command.
- This check runs on every parse of the command, whatever the arguments are. It runs **after** all parameters have been processed and therefore after any parsing errors of the earlier steps. Tests use the arguments `[]` and `["--json", "x"]`, where `--json` takes a value. Both must produce the exception. Parameter processing in these cases succeeds, so no other error takes precedence.
- Within the post-processing check, validate unknown names first. When an option's names are validated, the unknown-name error takes priority over a conflict error for that option. Process options and their names in declaration order, checking each name in turn.
- It also applies under `resilient_parsing`.
- Only names declared on `Option` instances are checked (an `Argument` has no `mutually_exclusive`). The names it refers to may be any parameter of the command, including arguments.

### 5. Introspection and help

- `Option.to_info_dict()` (and so `Command.to_info_dict(ctx)`, under `info["params"]`) includes the key `"mutually_exclusive"` with a list of the names, **only when** the list is non-empty. For an option without it, the key is absent. All other existing keys are unchanged.
- E.g. with `--json` declaring `["yaml_"]`, the entry for `json_` has `"mutually_exclusive": ["yaml_"]`, and the entry for `yaml_` has no such key. Entries are looked up by their `"name"` key as in existing click.
- The `--help` output must be exactly the same as for an option without the argument. Do not add any text. The word "exclusive" must not appear.

## Examples

```python
@click.command()
@click.option("--json", "json_", is_flag=True, mutually_exclusive=["yaml_"])
@click.option("--yaml", "yaml_", is_flag=True)
def cli(json_, yaml_): ...
```

- `cli --json --yaml` -> exit code 2, output contains `Option --json cannot be used with --yaml.`
- `cli --yaml --json` -> same message and exit code 2.
- `cli --json` or `cli --yaml` or `cli` -> succeeds.

```python
@click.command()
@click.option("--a", envvar="ME_A", mutually_exclusive=["b"])
@click.option("--b")
def cli(a, b): ...
```

- With env `ME_A=1` and args `--b 2` -> succeeds, `a == "1"`, `b == "2"`.
- With env `ME_A=1` and args `--a 1 --b 2` -> exit code 2.

```python
@click.option("--json", mutually_exclusive=["nope"])
```

- Invoking the command with `[]` or `["--json", "x"]` -> `result.exception` is a `RuntimeError` whose text contains `nope`.

## Out of scope / constraints

- Existing behaviour must not change for options and commands that don't use `mutually_exclusive`: no new keys in info dicts, no help changes, no changes to existing messages or parameter processing.
- No new dependencies. Do not change the public API beyond the new `Option` argument and attribute.
- The repo is at `/app`. Tests exercise the behaviour through `CliRunner`.
