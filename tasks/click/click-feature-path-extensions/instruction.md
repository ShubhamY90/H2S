# Extension filtering for `click.Path`

## Motivation

Commands that read or write a particular file format (JSON, YAML, archives, and so on) currently have to validate file suffixes by hand after Click has converted the parameter. Add an `extensions` option to `click.Path` so that Click can reject paths with the wrong suffix and report a standard `BadParameter` error.

The repository is at `/app`. The change belongs in `click.Path` (`src/click/types.py`).

## Requirements

### New parameter

`click.Path.__init__` accepts a new keyword argument:

- `extensions`: an iterable of strings, or `None`. The default is `None`, which means no extension filtering. All existing parameters and their behaviour stay unchanged.
- If a single `str` is passed instead of an iterable, treat it as a one-element list. For example, `extensions=".json"` is the same as `extensions=[".json"]`. Do not split it into characters.

### Normalisation

When `extensions` is not `None`, store the normalised list on the instance as `self.extensions`:

- Each entry is lower-cased.
- Each entry gets a leading `.` if it does not already start with one. `"json"` becomes `".json"`, and `".JSON"` becomes `".json"`.
- The original order is preserved.

When `extensions` is `None`, `self.extensions` is `None`.

### Matching rules

These rules apply to the final path component (the basename) of the value. Comparison is case-insensitive.

1. **Single-part entries** (exactly one dot, such as `.gz` or `.json`): the path's final suffix must equal the entry. Final suffix means the part of the basename from its last dot, as `os.path.splitext` defines it.
   - `a.tar.gz` matches `.gz` and does not match `.tar`.
   - `A.json` and `a.JsOn` both match `.json` or `.JSON`.
   - `ajson` (no dot) does not match `json` or `.json`.
2. **Multi-part entries** (more than one dot, such as `.tar.gz`): the lower-cased basename must end with the whole entry, and the basename must be strictly longer than the entry.
   - `a.tar.gz` and `A.TAR.GZ` match `.tar.gz`.
   - `a.gz`, `a.tar`, `a.zip.gz` and `.tar.gz` do not match `.tar.gz`. The last one is only the extension, with no filename stem.
3. **Paths with no extension are rejected** whenever `extensions` is set. Examples with `extensions=[".json"]`:
   - `data` is rejected.
   - `dir.d/data` is rejected. Only the basename counts, so a dot in a directory name does not count.
   - `.json` is rejected. A leading-dot name is a hidden file with no suffix.
   - `a.` is rejected.
4. A path is accepted if at least one entry matches it.
5. The value may be a `str` or an `os.PathLike`. Convert it to a string with `os.fsdecode` before matching.

### Validation behaviour

- Run the extension check in `convert()`, before `resolve_path`, the existence check and the file/dir type checks. A wrong extension is therefore always reported as an extension error, even if the path is missing or is a directory.
- The check applies regardless of `exists`. With `exists=False`, an existing file with the wrong extension is still rejected.
- A path that passes the extension check continues through the normal validation. For example, with `exists=True`, a missing `missing.json` raises the usual "does not exist" error.
- The check is skipped for the dash value (`-`) when `allow_dash=True` and `file_okay=True`. In that case the existing stdin/stdout handling still applies.
- On success, `convert()` returns the value exactly as before. It does not change the string or its case. For example, `"A.json"` is returned as `"A.json"`.

### Error

On failure, call `self.fail(...)`, which raises `click.BadParameter`. The `message` must be exactly:

```
{Name} {filename!r} must have one of the extensions: {exts}.
```

- `{Name}` is `self.name.title()`: `Path`, `File` or `Directory`, depending on the `file_okay` and `dir_okay` flags, as in the existing messages.
- `{filename!r}` is the `repr` of `click.utils.format_filename(value)`. This matches the existing "does not exist" messages.
- `{exts}` is the normalised extensions joined with `", "`.
- The message ends with a period.

### `to_info_dict()`

- When `extensions` is set, the returned dict contains an `"extensions"` key. Its value is the normalised list. For example, `Path(extensions=["json", ".YAML"])` gives `[".json", ".yaml"]`.
- When `extensions` is `None`, the `"extensions"` key is absent. The dict is otherwise unchanged.
- Update the `PathInfoDict` typing to include the optional key, and document the new parameter in the `Path` docstring.

## Examples

```python
t = click.Path(extensions=[".json", ".yaml"])
t.convert("a.json", None, None)   # -> "a.json"
t.convert("a.txt", None, None)
# raises click.BadParameter, message:
# "Path 'a.txt' must have one of the extensions: .json, .yaml."
```

```python
t = click.Path(extensions=["tar.gz"])
t.convert("A.TAR.GZ", None, None)   # -> "A.TAR.GZ"
t.convert("a.gz", None, None)       # raises click.BadParameter
t.convert(".tar.gz", None, None)    # raises click.BadParameter
```

```python
click.Path(extensions=["json", ".YAML"]).to_info_dict()["extensions"]
# -> [".json", ".yaml"]
"extensions" in click.Path().to_info_dict()   # -> False
```

In a command, `click.Path(extensions=[".json"], path_type=pathlib.Path)` given `a.txt` exits with code 2. The output includes `must have one of the extensions: .json.`

## Out of scope / constraints

- Do not change the behaviour of `click.Path` when `extensions` is not given.
- Do not change other parameter types, such as `click.File`.
- Do not add new dependencies.
- No shell completion or other new features are needed.
- The repository is at `/app`.
