# Plain-text table formatter: `click.format_table` and `click.echo_table`

## Motivation

Command-line programs often need to print tabular data with aligned columns. Doing this by hand is error-prone when cells contain ANSI styles (for example from `click.style`) or wide East Asian characters. This feature adds two public helpers to `click`:

- `click.format_table(rows, headers=None, align=None)` returns the table as a string.
- `click.echo_table(rows, headers=None, align=None, file=None, err=False, color=None)` prints it.

Both must be importable from the top-level `click` package (`click.format_table`, `click.echo_table`). The repo is at `/app`. Implement them in `src/click/termui.py` and export them from `src/click/__init__.py`.

## Requirements

### `format_table(rows, headers=None, align=None) -> str`

**Parameters**

- `rows`: an iterable of rows, where each row is a sequence of cells. It may be any iterable, such as a list or a generator, and is consumed once. Every cell is converted to text with `str()`, so non-string cells (for example integers) are allowed.
- `headers`: optional sequence of header cells, converted with `str()` like any other cell. The default is `None`.
- `align`: optional sequence of single-character strings, one per column. Each entry must be exactly `'l'` (left), `'r'` (right) or `'c'` (center). The default is `None`, which means every column is left-aligned.

**Return value**: a single string. Lines are joined with `"\n"`, and there is **no** trailing newline.

**Layout rules**

1. **Column widths.** A column's width is the display width of its widest cell in that column. The header cells count as cells, so they take part in the maximum. The separator row does not.
2. **Display width.** The width of a cell is measured after removing ANSI escape sequences with `click.unstyle`. Each remaining character counts as 2 columns if its `unicodedata.east_asian_width` is `'W'` or `'F'`, and as 1 column otherwise. Cell text is emitted verbatim, so ANSI codes stay in the output. They are just not counted when measuring or padding.
3. **Padding and separators.** Each cell is padded with spaces to its column width. Cells in a row are joined with exactly two spaces (`"  "`).
4. **Alignment.**
   - `'l'`: the text comes first, and all padding goes after it.
   - `'r'`: all padding goes before the text.
   - `'c'`: with `pad = width - cell_width`, `pad // 2` spaces go before the text and `pad - pad // 2` after it. When the padding is odd, the extra space goes on the right.
   - If `align` has fewer entries than there are columns, the missing trailing columns are left-aligned.
   - If `align` has more entries than there are columns, the extra entries are still validated (see Errors) but are otherwise ignored.
5. **Trailing whitespace.** After a line is assembled, trailing whitespace is stripped from it. This applies to every line, including the header and separator lines. Leading whitespace is kept.
6. **Headers.** If `headers` is not `None`, a header row is emitted first. It is followed by a separator row. The separator has one run of `-` characters per column, and each run is as long as that column's width. The runs are joined with two spaces. After that come the data rows. The separator is formatted like the other rows, so it is subject to alignment and trailing-whitespace stripping. Because it fills the whole column width, alignment has no visible effect on it.
7. **Empty input.**
   - No rows and `headers=None` returns `""`.
   - No rows with headers given returns just the header row and the separator row. The column count is taken from the headers.

**Errors**

All errors are `ValueError`.

- Any `align` entry that is not exactly `'l'`, `'r'` or `'c'` raises `ValueError`. Matching is case-sensitive, so `'L'` is invalid. The message is `Invalid alignment 'x', expected 'l', 'r' or 'c'.`, where `'x'` is the `repr()` of the offending entry. This is checked first, before row lengths. It is also checked when the table is otherwise empty, and when `align` is longer than the column count.
- If the rows (including the header row, when given) do not all have the same number of cells, `ValueError("All rows must have the same number of columns.")` is raised. This covers a data row that differs from the other data rows, and a header row whose length differs from the data rows.

### `echo_table(rows, headers=None, align=None, file=None, err=False, color=None) -> None`

- It builds the text with `format_table(rows, headers=headers, align=align)`. Any `ValueError` from `format_table` propagates.
- If the resulting text is non-empty, it prints it with `click.echo(text, file=file, err=err, color=color)`. `echo` adds the usual trailing newline. If the text is empty, nothing is printed at all, not even a blank line.

## Examples

```python
>>> click.format_table([["a", "bbb"], ["cccc", "d"]])
'a     bbb\ncccc  d'

>>> print(click.format_table([["x", "1"], ["yyy", "22"]], headers=["name", "n"]))
name  n
----  --
x     1
yyy   22

>>> click.format_table([["a", "b", "c"], ["aaaa", "bbbb", "cccc"]], align=["r", "c", "l"]).split("\n")
['   a   b    c', 'aaaa  bbbb  cccc']
```

More behaviours:

- `click.format_table([["ab"], ["abcde"]], align=["c"])` gives `" ab\nabcde"`.
- `click.format_table([], headers=["a", "b"])` gives `"a  b\n-  -"`.
- `click.format_table([["a", ""], ["bb", "c"]])` gives `"a\nbb  c"`, because the trailing padding on the first line is stripped.
- `click.format_table([["日本", "x"], ["ab", "y"]])` gives `"日本  x\nab    y"`, because `日本` is 4 columns wide.
- With `styled = click.style("hi", fg="red")`, `click.format_table([[styled, "1"], ["hello", "2"]])` has a first line equal to `styled + "     1"`. `styled` is counted as 2 columns wide, so the padding is 3 spaces plus the 2 column separator. The second line is `"hello  2"`.
- `click.echo_table([["a", "b"]], headers=["h1", "h2"])` writes `"h1  h2\n--  --\na   b\n"` to stdout. `click.echo_table([])` writes nothing.

## Out of scope / constraints

- Existing behaviour of click must not change, and existing functions keep their signatures.
- Do not add new dependencies. `unicodedata` is part of the standard library.
- No handling is required for zero-width or combining characters, beyond the width rule above.
- Wrapping, truncating, borders and column-width limits are not required.
- The repo is at `/app`.
