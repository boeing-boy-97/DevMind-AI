"""Secret vault: encryption, binding, rotation and fail-closed behaviour."""
import pytest

from packages.secrets.vault import (DecryptionError, SecretVault, VaultError,
                                    VaultUnavailable, generate_key)


def _vault(active="V1", keys=2):
    env = {f"DEVMIND_KEK_V{i + 1}": generate_key() for i in range(keys)}
    env["DEVMIND_KEK_ACTIVE"] = active
    return SecretVault.from_env(env)


def test_seal_open_roundtrip_never_stores_plaintext():
    vault = _vault()
    sealed = vault.seal("GITHUB_TOKEN", "ghp_supersecret")
    assert "ghp_supersecret" not in sealed.token
    assert sealed.fingerprint.startswith("fp_") and "ghp_supersecret" not in sealed.fingerprint
    assert vault.open("GITHUB_TOKEN", sealed.key_id, sealed.token) == "ghp_supersecret"


def test_ciphertext_is_bound_to_its_name():
    vault = _vault()
    sealed = vault.seal("GITHUB_TOKEN", "value")
    with pytest.raises(DecryptionError):
        vault.open("OTHER_TOKEN", sealed.key_id, sealed.token)


def test_tampering_is_detected():
    vault = _vault()
    sealed = vault.seal("TOKEN", "value")
    tampered = sealed.token[:-4] + ("AAAA" if not sealed.token.endswith("AAAA") else "BBBB")
    with pytest.raises(DecryptionError):
        vault.open("TOKEN", sealed.key_id, tampered)


def test_rotation_reseals_under_the_active_key():
    vault = _vault(active="V1")
    sealed = vault.seal("TOKEN", "value")
    rotated_vault = SecretVault({**vault._keys, "V3": bytes(range(32))}, "V3")
    resealed = rotated_vault.reseal("TOKEN", sealed.key_id, sealed.token)
    assert resealed.key_id == "V3"
    assert rotated_vault.open("TOKEN", resealed.key_id, resealed.token) == "value"
    assert rotated_vault.info()["previous_keys"] == ["V1", "V2"]
    # The old process (without V3) can no longer read the rotated row — that is the point.
    with pytest.raises(DecryptionError):
        vault.open("TOKEN", resealed.key_id, resealed.token)


def test_unknown_key_is_reported():
    vault = _vault()
    with pytest.raises(DecryptionError):
        vault.open("TOKEN", "V9", "AAAA")


def test_unconfigured_vault_fails_closed():
    with pytest.raises(VaultUnavailable):
        SecretVault.from_env({})
    with pytest.raises(VaultUnavailable):
        SecretVault.from_env({"DEVMIND_KEK_V1": "not-base64!!"})
    with pytest.raises(VaultUnavailable):
        SecretVault.from_env({"DEVMIND_KEK_V1": generate_key(), "DEVMIND_KEK_ACTIVE": "V2"})
    with pytest.raises(VaultUnavailable):
        SecretVault({}, "V1")


def test_empty_value_is_refused():
    vault = _vault()
    with pytest.raises(VaultError):
        vault.seal("TOKEN", "")


def test_fingerprint_is_stable_and_value_specific():
    vault = _vault()
    assert vault.fingerprint("T", "a") == vault.fingerprint("T", "a")
    assert vault.fingerprint("T", "a") != vault.fingerprint("T", "b")
