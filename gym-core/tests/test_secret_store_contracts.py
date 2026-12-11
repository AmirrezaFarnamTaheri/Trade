"""Platform-independent failure boundaries; native DPAPI/ACL checks live alongside."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gym.adapters import secret_store


def _windows_security(monkeypatch, *, conversion_ok=True, protection_ok=True):
    convert = Mock(return_value=conversion_ok)
    protect = Mock(return_value=protection_ok)
    free = Mock()
    windll = SimpleNamespace(
        advapi32=SimpleNamespace(
            ConvertStringSecurityDescriptorToSecurityDescriptorW=convert,
            SetFileSecurityW=protect,
        ),
        kernel32=SimpleNamespace(LocalFree=free),
    )
    monkeypatch.setattr(secret_store.ctypes, "windll", windll, raising=False)
    # Replace this module's os reference, not the process-wide os.name used by pathlib.
    monkeypatch.setattr(secret_store, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(secret_store, "_current_sid", lambda: "S-1-5-21-1-2-3-1001")
    return convert, protect, free


def test_windows_protection_explicitly_sets_owner_and_single_user_dacl(tmp_path, monkeypatch):
    convert, protect, free = _windows_security(monkeypatch)
    path = tmp_path / "new-key.tmp"
    secret_store._protect(path)
    # The OS default owner may be a group. Both owner assignment and the
    # non-inheriting single-user DACL must be supplied to the Windows API.
    assert convert.call_args.args[0] == "O:S-1-5-21-1-2-3-1001D:P(A;;FA;;;S-1-5-21-1-2-3-1001)"
    assert protect.call_args.args[:2] == (str(path), 0x80000005)
    free.assert_called_once()


@pytest.mark.parametrize("conversion_ok,protection_ok,freed", [(False, True, False), (True, False, True)])
def test_windows_protection_errors_propagate(tmp_path, monkeypatch, conversion_ok, protection_ok, freed):
    _, protect, free = _windows_security(
        monkeypatch, conversion_ok=conversion_ok, protection_ok=protection_ok,
    )
    with pytest.raises(OSError, match="key file"):
        secret_store._protect(tmp_path / "new-key.tmp")
    assert bool(protect.call_count) is conversion_ok
    assert bool(free.call_count) is freed


@pytest.mark.parametrize("boundary", ["_protect", "_check_owner"])
def test_sealing_fails_before_encryption_and_preserves_existing_blob(tmp_path, monkeypatch, boundary):
    path = tmp_path / "wallex-read.dpapi"
    path.write_bytes(b"previous encrypted blob")
    monkeypatch.setattr(secret_store, "_protect", lambda _path: None)
    monkeypatch.setattr(secret_store, "_check_owner", lambda _path: None)

    def reject(_path):
        raise OSError("security setup failed")

    monkeypatch.setattr(secret_store, boundary, reject)
    encrypt = Mock(side_effect=AssertionError("must not encrypt after security setup fails"))
    monkeypatch.setattr(secret_store, "_crypt", encrypt)
    with pytest.raises(OSError, match="security setup failed"):
        secret_store._seal(path, "synthetic secret", "wallex-read")
    encrypt.assert_not_called()
    assert path.read_bytes() == b"previous encrypted blob"
    assert not path.with_suffix(".tmp").exists()


def test_foreign_owner_is_rejected_before_decryption(tmp_path, monkeypatch):
    path = tmp_path / "wallex-read.dpapi"
    path.write_bytes(b"untrusted encrypted blob")
    monkeypatch.setattr(secret_store, "os", SimpleNamespace(name="nt", lstat=secret_store.os.lstat))
    monkeypatch.setattr(secret_store, "_current_sid", lambda: "S-1-5-21-1-2-3-1001")
    monkeypatch.setattr(secret_store, "_owner", lambda _path: "S-1-5-32-544")
    decrypt = Mock(side_effect=AssertionError("must not decrypt a foreign-owned blob"))
    monkeypatch.setattr(secret_store, "_crypt", decrypt)
    with pytest.raises(ValueError, match="owned by another account"):
        secret_store._unseal(path, "wallex-read")
    decrypt.assert_not_called()
    assert path.read_bytes() == b"untrusted encrypted blob"
