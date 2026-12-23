from app.core.security import generate_api_key, hash_api_key


def test_api_key_has_expected_prefix():
    api_key = generate_api_key()

    assert api_key.startswith("flyrank_")


def test_api_key_generation_is_unique():
    first_key = generate_api_key()
    second_key = generate_api_key()

    assert first_key != second_key


def test_api_key_hash_is_64_character_hexadecimal():
    api_key = generate_api_key()

    hashed_key = hash_api_key(api_key)

    assert len(hashed_key) == 64
    assert all(character in "0123456789abcdef" for character in hashed_key)


def test_same_api_key_produces_same_hash():
    api_key = generate_api_key()

    first_hash = hash_api_key(api_key)
    second_hash = hash_api_key(api_key)

    assert first_hash == second_hash


def test_hash_does_not_equal_original_api_key():
    api_key = generate_api_key()

    assert hash_api_key(api_key) != api_key
