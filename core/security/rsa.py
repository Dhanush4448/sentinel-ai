from __future__ import annotations

from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization


@dataclass(frozen=True)
class RsaKeyMaterial:
    private_key: object | None
    public_key: object | None


def load_rsa_private_key(pem: str) -> object:
    """
    Load an RSA private key from a PEM string.
    """

    return serialization.load_pem_private_key(pem.encode("utf-8"), password=None)


def load_rsa_public_key(pem: str) -> object:
    """
    Load an RSA public key from a PEM string.
    """

    return serialization.load_pem_public_key(pem.encode("utf-8"))


def load_rsa_key_material(private_pem: str | None, public_pem: str | None) -> RsaKeyMaterial:
    """
    Convenience helper for validating RSA PEM blobs early at startup.
    """

    private_key = load_rsa_private_key(private_pem) if private_pem else None
    public_key = load_rsa_public_key(public_pem) if public_pem else None
    return RsaKeyMaterial(private_key=private_key, public_key=public_key)

