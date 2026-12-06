# Unique-Prefix Matching for `click.Choice`

## Motivation

Users of CLI tools often want to type a shortened form of a choice value, for example `--env prod` instead of `--env production`. This feature adds an opt-in flag to `click.Choice` that accepts an unambiguous prefix of a choice and converts it to the full canonical choice. The default behaviour of `Choice` must not change.

## Requirements

### New parameter

`click.Choice.__init__` gains a third parameter:

```python
Choice(choices, case_sensitive=True, prefix_match=False)
```

- `prefix_match` is a `bool`, defaulting to `False`.
- It is stored as a public instance attribute, `prefix_match`. With the default, `Choice([...]).prefix_match is False`.
- The existing parameters and their order are unchanged. `prefix_match` comes after `case_sensitive`.
- Document the parameter in the `Choice` docstring: "Set to true to accept an unambiguous prefix of a choice. An exact match always wins. Defaults to false." Add a `versionchanged:: 8.5.2` note for it.

### Conversion behaviour (`Choice.convert`)

These rules apply only when `prefix_match=True`. With `prefix_match=False`, behaviour is exactly as before. For example, `Choice(["production", "staging"]).convert("prod", None, None)` still raises `click.BadParameter` with the message `'prod' is not one of 'production', 'staging'.`

1. **Unique prefix converts to the full choice.** `Choice(["production", "staging"], prefix_match=True)` converts `"prod"` to `"production"` and `"s"` to `"staging"`. The return value is the original choice object, not the typed text.
2. **Exact match always wins.** Exact matching is tried first. Prefix matching is used only when no exact match exists. With choices `["test", "testing"]`, `"test"` returns `"test"` (it does not count as ambiguous), and `"testi"` returns `"testing"`.
3. **Ambiguous prefix fails.** If the value is a prefix of more than one choice and matches none exactly, `convert` raises `click.BadParameter`. Its `message` must:
   - contain the text `'<value>' is ambiguous`, with the value shown via `repr` (e.g. `'al' is ambiguous`). The value is the string as the user typed it;
   - list every matching candidate, each shown via `repr` (e.g. `'alpha'`, `'alpine'`), separated by `", "`;
   - not mention choices that do not match the prefix.

   The exact message format is: `{value!r} is ambiguous; it matches {candidates}.` For example, for `Choice(["alpha", "alpine", "beta"], prefix_match=True)` and the value `"al"`, the message is `'al' is ambiguous; it matches 'alpha', 'alpine'.`
4. **No match uses the usual error.** If the value matches no choice exactly and is not a prefix of any choice, `convert` raises the same `click.BadParameter` as before. For `Choice(["production", "staging"], prefix_match=True)` and the value `"xyz"`, the message is exactly `'xyz' is not one of 'production', 'staging'.`
5. **Case handling follows `case_sensitive`.**
   - With `case_sensitive=False`, prefix comparison is case-insensitive and the result is the choice in its original case. For `Choice(["Production", "Staging"], case_sensitive=False, prefix_match=True)`, `"PROD"` gives `"Production"` and `"st"` gives `"Staging"`.
   - With `case_sensitive=True` (the default), prefix comparison is case-sensitive. `Choice(["production"], prefix_match=True).convert("PROD", None, None)` raises `click.BadParameter`.
   - Candidates in an ambiguity message are shown in the form used for comparison.
6. **Enum choices work.** When `Choice` is built from an `enum.Enum` class, the same rules apply to the enum member names. For `Color` with members `RED`, `REDDISH` and `BLUE`, and `Choice(Color, prefix_match=True)`:
   - `"BL"` returns `Color.BLUE`;
   - `"RED"` returns `Color.RED` (exact match wins);
   - `"RE"` raises `click.BadParameter` (ambiguous).
7. **Prefixes are matched against the string form of each choice**, the same normalized form used for exact matching. This includes any existing normalization, such as the `token_normalize_func` on the context, if one is set. Candidates keep the order in which the choices were defined.

### `to_info_dict()`

- The returned dict keeps its existing keys, `choices` and `case_sensitive`, plus the base keys.
- When `prefix_match` is `True`, it also contains `"prefix_match": True`.
- When `prefix_match` is `False`, the `"prefix_match"` key must be **absent**. The default info dict is unchanged.
- Update the `ChoiceInfoDict` typing so `prefix_match` is an optional key.

### Integration with options

A `click.Choice(..., prefix_match=True)` used as an option type must work through the normal command-line flow:

- `--env prod` with `Choice(["production", "staging"], prefix_match=True)` exits with code 0, and the command receives `"production"`.
- `--env x`, with no match, exits with code 2. The output contains `is not one of`.

## Examples

```python
import click
from click import Choice

t = Choice(["production", "staging"], prefix_match=True)
t.convert("prod", None, None)   # -> "production"
t.convert("xyz", None, None)    # BadParameter: 'xyz' is not one of 'production', 'staging'.

t = Choice(["test", "testing"], prefix_match=True)
t.convert("test", None, None)   # -> "test"   (exact match wins)
t.convert("testi", None, None)  # -> "testing"

t = Choice(["alpha", "alpine", "beta"], prefix_match=True)
t.convert("al", None, None)     # BadParameter: 'al' is ambiguous; it matches 'alpha', 'alpine'.
```

## Out of scope / constraints

- The repository is at `/app`. Make the change in the existing `click` source, in the `Choice` type.
- Existing behaviour must not change when `prefix_match` is not enabled. This covers the exact-match logic, the invalid-choice message and the default `to_info_dict()` output.
- Do not add new dependencies.
- No changes to shell completion, help-text rendering or other parameter types are required.
- Do not change the signature or behaviour of `get_invalid_choice_message`.
