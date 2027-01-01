from auth import create_password, verify_password


def test_verify_correct_and_incorrect_passwords():
    salt, password_hash = create_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", salt, password_hash)
    assert not verify_password("incorrect password", salt, password_hash)


def test_same_password_gets_different_salts_and_hashes():
    first_salt, first_hash = create_password("correct horse battery staple")
    second_salt, second_hash = create_password("correct horse battery staple")

    assert first_salt != second_salt
    assert first_hash != second_hash
