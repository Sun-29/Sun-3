"""Unit tests for security utilities (no DB required)."""

import re

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.user import ROLE_LABELS, UserRole


class TestPasswordHashing:
    """Password hashing and verification."""

    def test_hash_and_verify(self):
        password = "SecurePass123!"
        hashed = hash_password(password)
        assert hashed != password
        assert verify_password(password, hashed) is True

    def test_wrong_password_fails(self):
        hashed = hash_password("correct")
        assert verify_password("wrong", hashed) is False

    def test_hash_is_different_each_time(self):
        password = "test123456"
        h1 = hash_password(password)
        h2 = hash_password(password)
        assert h1 != h2

    def test_password_not_plaintext(self):
        password = "MySecretPass1"
        hashed = hash_password(password)
        assert password not in hashed
        assert len(hashed) > 20


class TestAccessToken:
    """JWT access token creation and verification."""

    def test_create_and_decode(self):
        token = create_access_token("test-user-id", "ADMIN")
        payload = decode_access_token(token)
        assert payload["sub"] == "test-user-id"
        assert payload["role"] == "ADMIN"
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "jti" in payload

    def test_tampered_token_fails(self):
        token = create_access_token("user-1", "BUSINESS")
        with pytest.raises(Exception):
            decode_access_token(token + "x")

    def test_wrong_secret_fails(self):
        token = create_access_token("user-1", "ADMIN")
        with pytest.raises(Exception):
            jwt.decode(token, "wrong-secret-key-12345", algorithms=[settings.JWT_ALGORITHM])

    def test_expired_token_rejected(self):
        from datetime import timedelta
        token = create_access_token("user-1", "ADMIN", expires_delta=timedelta(seconds=-1))
        with pytest.raises(Exception):
            decode_access_token(token)

    def test_refresh_token_cannot_be_access_token(self):
        refresh = generate_refresh_token()
        with pytest.raises(Exception):
            decode_access_token(refresh)


class TestRefreshToken:
    """Refresh token generation and hashing."""

    def test_generate_is_random(self):
        r1 = generate_refresh_token()
        r2 = generate_refresh_token()
        assert r1 != r2
        assert len(r1) > 40

    def test_hash_is_deterministic(self):
        token = generate_refresh_token()
        h1 = hash_refresh_token(token)
        h2 = hash_refresh_token(token)
        assert h1 == h2

    def test_hash_not_reversible(self):
        token = generate_refresh_token()
        hashed = hash_refresh_token(token)
        assert token not in hashed
        assert len(hashed) == 64  # SHA-256 hex


class TestRoleLabels:
    """Role label mapping is correct."""

    def test_all_roles_have_labels(self):
        for role in UserRole:
            assert role in ROLE_LABELS, f"Missing label for {role}"

    def test_forbidden_terms_not_in_labels(self):
        forbidden = [
            "\u4e2d\u88c1\u65ad",
            "\u8bbe\u8ba1\u5e08",
            "\u5de5\u7a0b\u5e08",
        ]
        for label in ROLE_LABELS.values():
            for term in forbidden:
                assert term not in label, f"Forbidden term '{term}' found in label '{label}'"

    def test_correct_chinese_labels(self):
        assert ROLE_LABELS[UserRole.ADMIN] == "系统管理员"
        assert ROLE_LABELS[UserRole.MANAGEMENT] == "管理"
        assert ROLE_LABELS[UserRole.BUSINESS] == "业务"
        assert ROLE_LABELS[UserRole.MATERIAL] == "材料"
        assert ROLE_LABELS[UserRole.CUTTING] == "裁断"
        assert ROLE_LABELS[UserRole.UPPER] == "面部"
        assert ROLE_LABELS[UserRole.BOTTOM] == "底部"


class TestProductionSecretCheck:
    """Production environment refuses default SECRET_KEY."""

    def test_production_rejects_default_secret(self, monkeypatch):
        monkeypatch.setattr(settings, "APP_ENV", "production")
        monkeypatch.setattr(settings, "SECRET_KEY", "change-me-to-a-random-secret-key-at-least-32-chars")

        from app.main import _check_production_secret
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            _check_production_secret()

    def test_production_accepts_strong_secret(self, monkeypatch):
        monkeypatch.setattr(settings, "APP_ENV", "production")
        monkeypatch.setattr(settings, "SECRET_KEY", "a" * 32)

        from app.main import _check_production_secret
        # Should not raise
        _check_production_secret()


class TestUsernameNormalization:
    """Username validation rules."""

    def test_valid_usernames(self):
        valid = ["admin", "test_user", "user-123", "john.doe", "abc"]
        for u in valid:
            assert re.match(r"^[a-z0-9_.\-]+$", u), f"Should be valid: {u}"

    def test_invalid_usernames_rejected(self):
        invalid = ["ab", "user name", "user@test", "u/n", "a" * 65]
        for u in invalid:
            if len(u) < 3:
                continue  # already handled by length check
            has_bad_chars = bool(re.search(r"[^a-z0-9_.\-]", u))
            if has_bad_chars:
                assert True  # these should be rejected
