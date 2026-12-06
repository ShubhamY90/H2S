import pathlib

import pytest

import click


def _path(**kw):
    return click.Path(**kw)


def test_accepts_and_rejects_with_message():
    t = _path(extensions=[".json", ".yaml"])
    assert t.convert("a.json", None, None) == "a.json"
    assert t.convert("b.yaml", None, None) == "b.yaml"
    with pytest.raises(click.BadParameter) as e:
        t.convert("a.txt", None, None)
    assert (
        e.value.message
        == "Path 'a.txt' must have one of the extensions: .json, .yaml."
    )


def test_case_insensitive():
    t = _path(extensions=[".JSON"])
    assert t.convert("A.json", None, None) == "A.json"
    assert t.convert("a.JsOn", None, None) == "a.JsOn"


def test_leading_dot_optional():
    t = _path(extensions=["json", "yaml"])
    assert t.convert("a.json", None, None) == "a.json"
    with pytest.raises(click.BadParameter, match=r"\.json, \.yaml"):
        t.convert("a.txt", None, None)
    with pytest.raises(click.BadParameter):
        t.convert("ajson", None, None)


def test_only_final_suffix():
    t = _path(extensions=[".gz"])
    assert t.convert("a.tar.gz", None, None) == "a.tar.gz"
    with pytest.raises(click.BadParameter):
        _path(extensions=[".tar"]).convert("a.tar.gz", None, None)


def test_multi_part_extension():
    t = _path(extensions=[".tar.gz"])
    assert t.convert("a.tar.gz", None, None) == "a.tar.gz"
    assert t.convert("A.TAR.GZ", None, None) == "A.TAR.GZ"
    for bad in ("a.gz", "a.tar", "a.zip.gz", ".tar.gz"):
        with pytest.raises(click.BadParameter):
            t.convert(bad, None, None)


def test_no_extension_rejected():
    t = _path(extensions=[".json"])
    for bad in ("data", "dir.d/data", ".json", "a."):
        with pytest.raises(click.BadParameter):
            t.convert(bad, None, None)


def test_check_before_existence_and_type(tmp_path):
    d = tmp_path / "sub"
    d.mkdir()
    t = _path(extensions=[".json"], exists=True, dir_okay=False)
    with pytest.raises(click.BadParameter, match="extensions"):
        t.convert(str(d), None, None)
    with pytest.raises(click.BadParameter, match="extensions"):
        t.convert(str(tmp_path / "missing.txt"), None, None)
    with pytest.raises(click.BadParameter, match="does not exist"):
        t.convert(str(tmp_path / "missing.json"), None, None)


def test_applies_when_exists_false_and_existing_file(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("hi")
    t = _path(extensions=[".json"], exists=False)
    with pytest.raises(click.BadParameter, match="extensions"):
        t.convert(str(f), None, None)
    assert _path(extensions=["txt"]).convert(str(f), None, None) == str(f)


def test_to_info_dict():
    info = _path(extensions=["json", ".YAML"]).to_info_dict()
    assert info["extensions"] == [".json", ".yaml"]
    assert "extensions" not in _path().to_info_dict()


def test_in_command_and_pathlib():
    from click.testing import CliRunner

    @click.command()
    @click.argument("p", type=click.Path(extensions=[".json"], path_type=pathlib.Path))
    def cli(p):
        click.echo(repr(p.name))

    r = CliRunner().invoke(cli, ["a.json"])
    assert r.exit_code == 0
    assert r.output == "'a.json'\n"
    r = CliRunner().invoke(cli, ["a.txt"])
    assert r.exit_code == 2
    assert "must have one of the extensions: .json." in r.output
