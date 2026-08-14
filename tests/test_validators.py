from services.validators import is_valid_name, normalize_phone


def test_normalize_phone_variants():
    assert normalize_phone("8 (914) 958-51-88") == "+79149585188"
    assert normalize_phone("+7 914 958 51 88") == "+79149585188"
    assert normalize_phone("89149585188") == "+79149585188"
    assert normalize_phone("9149585188") == "+79149585188"  # 10 цифр → +7


def test_normalize_phone_invalid():
    assert normalize_phone("123") is None
    assert normalize_phone("") is None
    assert normalize_phone("abc") is None


def test_is_valid_name():
    assert is_valid_name("Иван")
    assert is_valid_name("Ан")  # 2 символа — минимум
    assert not is_valid_name("")
    assert not is_valid_name("Я")  # 1 символ
    assert not is_valid_name("   ")
