from pathlib import Path

from athena.verify_fix import extract_python_inline_snapshot_hashes, fingerprint_snapshot_files


def test_python_snapshot_hash_ignores_formatting() -> None:
    a = extract_python_inline_snapshot_hashes('assert x == snapshot([1, 2])\n')
    b = extract_python_inline_snapshot_hashes('assert x == snapshot( [ 1,\n 2 ] )\n')
    c = extract_python_inline_snapshot_hashes('assert x == snapshot([1, 3])\n')
    assert a == b and len(a) == 1
    assert a != c
    assert extract_python_inline_snapshot_hashes('assert x == other([1])\n') == []
    assert extract_python_inline_snapshot_hashes('def broken(:\n') == []


def test_fingerprint_includes_python_inline(tmp_path: Path) -> None:
    (tmp_path / 'test_x.py').write_text('assert y == snapshot({"a": 1})\n', encoding='utf-8')
    hashes = fingerprint_snapshot_files(tmp_path)
    assert 'test_x.py#inline' in hashes
