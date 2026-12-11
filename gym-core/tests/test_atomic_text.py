import pytest

from gym.adapters import atomic_text


def test_failed_publish_preserves_previous_receipt(tmp_path, monkeypatch):
    path = tmp_path / "receipt.json"
    path.write_text("old", encoding="utf-8")

    def fail(staged, destination):
        assert staged.read_text(encoding="utf-8") == "new"
        assert destination.read_text(encoding="utf-8") == "old"
        raise OSError("publish failed")

    with monkeypatch.context() as patch:
        patch.setattr(atomic_text.os, "replace", fail)
        with pytest.raises(OSError, match="publish failed"):
            atomic_text.write_text(path, "new")
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_text(encoding="utf-8") == "old"
    atomic_text.write_text(path, "new")
    assert path.read_text(encoding="utf-8") == "new"


def test_forward_publication_preserves_previous_receipt_and_cleans_failed_temporary(tmp_path, monkeypatch):
    from gym.services.forward.io_utils import write_text_atomic

    path = tmp_path / "forward" / "state.json"
    write_text_atomic(path, "previous\n")
    with monkeypatch.context() as patch:
        patch.setattr(atomic_text.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("interrupted")))
        with pytest.raises(OSError, match="interrupted"):
            write_text_atomic(path, "partial replacement\n")
    assert path.read_text() == "previous\n"
    assert list(path.parent.iterdir()) == [path]


def test_forward_concurrent_threads_publish_complete_independent_snapshots(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from gym.services.forward.io_utils import write_text_atomic

    path, ready = tmp_path / "state.json", Barrier(4, timeout=5)
    values = [(str(i) + "\n") * 10000 for i in range(4)]

    def publish(value):
        ready.wait()
        write_text_atomic(path, value)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(publish, values))
    assert path.read_text() in values
    assert list(tmp_path.iterdir()) == [path]
