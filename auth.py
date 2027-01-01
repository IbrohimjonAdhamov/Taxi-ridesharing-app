import hashlib
import hmac
import secrets


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def create_password(password: str) -> tuple[bytes, bytes]:
    salt = secrets.token_bytes(16)
    return salt, hash_password(password, salt)


def verify_password(password: str, salt: bytes, expected_hash: bytes) -> bool:
    password_hash = hash_password(password, salt)
    return hmac.compare_digest(password_hash, expected_hash)


def create_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
