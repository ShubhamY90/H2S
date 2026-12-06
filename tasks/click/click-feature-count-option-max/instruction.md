# Add `max_count` and `clamp_count` to count options

## Motivation

Count options such as `-v`/`-vvv` currently accept any number of repetitions. Authors often want an upper bound, for example verbosity levels 0–3. This feature adds an optional maximum. Exceeding it is either a usage error or, if requested, silently clamped to the maximum.

## Requirements

Implement the feature in `click` (repo at `/app`) on `click.Option`, which `@click.option(...)` also uses.

### New parameters

`click.Option.__init__` (and therefore `@click.option(...)`) accepts two new keyword arguments:

- `max_count: int | None = None`
- `clamp_count: bool = False`

Both are stored as same-named instance attributes. With defaults, `opt.max_count is None` and `opt.clamp_count is False`.

### Declaration-time validation

These checks run when the `Option` is constructed. `click.Option(...)` must raise directly, and `@click.option(...)` raises when the decorator is applied.

- If `max_count` is not `None` and the option is not a count option (`count=True` absent), raise `TypeError` with the message `'max_count' is only valid with 'count'.` This applies to plain options (`click.Option(["-v"], max_count=3)`) and to flags (`click.Option(["--flag"], is_flag=True, max_count=3)`). Tests match on the text `'max_count' is only valid with 'count'`, with the quote characters included.
- If `max_count` is not `None`, the option is a count option, and `max_count < 1` (for example `0` or `-1`), raise `ValueError`. Use the message `'max_count' must be at least 1.`
- The non-count `TypeError` check takes precedence over the `ValueError` check.

### Runtime behaviour for count options with `max_count` set

Let `n` be the number of times the flag was given, for example `-vvv` or `-v -v -v` both give 3. `n` is the value the option would otherwise have.

- If `n <= max_count`, the value is `n` unchanged. This includes `n = 0` when the flag is absent, since a count option defaults to 0. A value equal to `max_count` is accepted.
- If `n > max_count` and `clamp_count` is false, fail as a usage error: the command exits with code 2 and prints a usage error. The error is a `click.UsageError` with `ctx` set to the current context. Its message must contain both of these exact substrings:
  - `at most {max_count} times`
  - `(maximum: {max_count})`

  Use this message format, with `{name}` as the option's first declared name, for example `-v`, formatted with `repr()`:
  `Option '-v' can be given at most 3 times (maximum: 3).`
- If `n > max_count` and `clamp_count` is true, the value silently becomes `max_count`. There is no error and no output, and the exit code is 0.
- If `clamp_count` is true but `n <= max_count`, the value is not changed.
- `clamp_count=True` without `max_count` has no effect. It raises no error and does not clamp.
- If `max_count` is `None` (the default), behaviour is exactly as before. For example, ten repetitions give 10.

The limit applies the same way whether the repetitions come as `-vvvv` or `-v -v -v -v`.

## Examples

```python
@click.command()
@click.option("-v", "verbose", count=True, max_count=3)
def cli(verbose):
    click.echo(f"v={verbose}")
```

- `cli -vvv` prints `v=3` (exit 0).
- `cli -vvvv` exits with code 2. The output contains `Option '-v' can be given at most 3 times (maximum: 3).`

With `@click.option("-v", "verbose", count=True, max_count=3, clamp_count=True)`, `cli -vvvvvv` prints `v=3` (exit 0), and `cli -vv` prints `v=2`.

```python
click.Option(["-v"], max_count=3)                # TypeError: 'max_count' is only valid with 'count'.
click.Option(["-v"], count=True, max_count=0)    # ValueError
```

## Out of scope / constraints

- Existing behaviour must not change when `max_count` is `None`. Do not change how other options, flags, `multiple`, or `count` without `max_count` work.
- Add no new dependencies and make no changes outside what the feature needs. Documenting the parameters in the `Option` docstring is welcome.
- Do not add new CLI flags or change help-text output.
- The repo is at `/app`.
