import hashlib
import secrets

API_KEY_PREFIX = "flyrank_"


def generate_api_key() -> str:
    """Generate a cryptographically secure tenant API key."""
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"


def hash_api_key(api_key: str) -> str:
    """Return the SHA-256 hash of an API key."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()
