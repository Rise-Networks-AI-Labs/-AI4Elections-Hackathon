import os
import time

from eri.retention import purge


def test_purge_old_keeps_new_and_saved(tmp_path):
    old, new = tmp_path / "old.jpg", tmp_path / "new.jpg"
    saved = tmp_path / "saved"
    saved.mkdir()
    (saved / "keep.jpg").write_bytes(b"x")
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    two_days_ago = time.time() - 48 * 3600
    os.utime(old, (two_days_ago, two_days_ago))
    assert purge(tmp_path) == ["old.jpg"]
    assert new.exists() and (saved / "keep.jpg").exists()
