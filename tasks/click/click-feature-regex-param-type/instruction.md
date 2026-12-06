# Add a `click.Regex` parameter type

## Motivation

Many command-line inputs have a well-defined textual format (ticket IDs, version strings, `user@host` pairs, and so on). Today, validating them means writing a custom callback or `ParamType` each time. This feature adds a built-in parameter type, `click.Regex`, that validates input against a regular expression. It can optionally hand back the match object or the captured groups, so the command doesn't have to re-parse the value.

## Requirements

### Public names

- Add a class `RegexParamType` in `click.types`. It must be a subclass of `click.ParamType`.
- Add a module-level alias in `click.types`: `Regex = RegexParamType`. The alias must be the same object as the class, so `click.types.Regex is click.types.RegexParamType`.
- Export `Regex` from the top-level `click` package, so that `click.Regex is click.types.RegexParamType` and `click.Regex("a")` returns a `RegexParamType` instance.
- The type's `name` attribute is `"regex"`.

### Constructor

```
Regex(pattern, flags=0, result="string")
```

- `pattern`: a `str` or a compiled `re.Pattern`.
- `flags`: an `int` or `re.RegexFlag`, passed to `re.compile(pattern, flags)`. Default `0`.
- `result`: one of `"string"`, `"match"`, `"groups"`. Default `"string"`.
- Any other `result` value, including the empty string `""`, raises `ValueError` at construction time. The message should name the invalid value and list the allowed values.

### Conversion

`convert(value, param, ctx)` matches `value` against the pattern using `re.fullmatch` semantics. The whole string must match. A partial match, a prefix match, or a match that only occurs somewhere inside the string is a failure. For example, with `\d+`, the inputs `"12a"`, `"a12"` and `""` all fail.

On success the return value depends on `result`:

- `"string"` (default): return the input string unchanged.
- `"match"`: return the `re.Match` object produced by the full match.
- `"groups"`: return `match.groups()`, which is a tuple. Groups that did not participate in the match are `None`. For example, `Regex(r"(\w+)@(\w+?)(x)?", result="groups")` converts `"bob@home"` to `("bob", "home", None)`.

If `value` is already a `re.Match` instance, treat it as an already-computed match. Do not match it again, and apply the `result` rules to it directly.

Flags are honoured. `Regex("abc", flags=re.I)` accepts `"AbC"`, while `Regex("abc")` rejects it.

### Failure

If the value does not match, fail through the standard `ParamType.fail` mechanism. This raises `click.BadParameter`, so `click.BadParameter` must be what a caller sees. The exception's `message` attribute must be exactly:

```
{value!r} does not match the pattern {pattern!r}.
```

Here `value` is the offending input and `pattern` is the pattern's source string, i.e. `compiled.pattern`. Both are formatted with `repr`. The message is wrapped in click's gettext function `_` so it is translatable. For the pattern `\d+` and the input `abc`, the message is the string `'abc' does not match the pattern '\\d+'.`. That is the repr of the pattern text, so the backslash appears doubled.

### Other behaviour

- `to_info_dict()` returns the base info dict (from `ParamType.to_info_dict`) extended with the keys `"pattern"` (the pattern's source string), `"flags"` (the compiled pattern's `flags` integer) and `"result"` (the result mode).
- `repr()` of an instance is `Regex(<repr of pattern string>)`, for example `Regex('\\d+')`.
- When used as an option or argument type, the help metavar is `REGEX`. It comes from the type's `name` upper-cased, with no custom `get_metavar` needed. So `--help` shows `--code REGEX`.
- `click.types.convert_type` must not be changed. It still returns a `ParamType` instance unchanged, and still maps `str` to `click.STRING`.

## Usage examples

```python
import re
import click

click.Regex(r"\d+-\d+").convert("12-34", None, None)
# -> "12-34"

m = click.Regex(r"(\w+)@(\w+)", result="match").convert("bob@home", None, None)
# m is an re.Match; m.group(1) == "bob"; m.group(0) == "bob@home"

click.Regex(r"\d+").convert("abc", None, None)
# raises click.BadParameter, message == "'abc' does not match the pattern '\\\\d+'."
```

Used on a command:

```python
@click.command()
@click.option("--code", type=click.Regex(r"([A-Z]+)-(\d+)", result="groups"))
def cli(code):
    click.echo(repr(code))
```

- `cli --code AB-12` prints `('AB', '12')` and exits with code 0.
- `cli --code ab-12` exits with code 2, and the output contains `does not match the pattern`.
- `cli --help` shows `--code REGEX`.

## Out of scope / constraints

- The repository is at `/app`. Make the change there.
- Existing behaviour must not change. In particular, `convert_type` and all existing parameter types stay as they are.
- Do not add new dependencies. Use only the standard library (`re`).
- No new CLI features, documentation site changes, or changes to other types are required.
