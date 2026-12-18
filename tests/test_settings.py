import dataclasses

import pytest

from dockhand_mcp import __version__
from dockhand_mcp.server import Settings, env_bool, load_settings


def base_env(**overrides):
    env = {
        "DOCKHAND_URL": "https://dockhand.example.com",
        "DOCKHAND_API_TOKEN": "dh_test_token_1234567890",
    }
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


class TestLoadSettings:
    def test_defaults(self):
        s = load_settings(base_env())
        assert s == Settings(
            url="https://dockhand.example.com",
            api_token="dh_test_token_1234567890",
            user_agent=f"dockhand-mcp/{__version__}",
            timeout=30.0,
            tls_insecure=False,
            read_only=True,
            max_rows=100,
        )

    def test_full_custom(self):
        s = load_settings(
            base_env(
                DOCKHAND_USER_AGENT="my-agent/9.9",
                DOCKHAND_TIMEOUT="60",
                DOCKHAND_TLS_INSECURE="true",
                DOCKHAND_READ_ONLY="false",
                DOCKHAND_MAX_ROWS="250",
            )
        )
        assert s.user_agent == "my-agent/9.9"
        assert s.timeout == 60.0
        assert s.tls_insecure is True
        assert s.read_only is False
        assert s.max_rows == 250

    def test_lan_http_url_is_allowed(self):
        s = load_settings(base_env(DOCKHAND_URL="http://192.168.1.10:3000/"))
        assert s.url == "http://192.168.1.10:3000"

    def test_url_trailing_slash_stripped(self):
        s = load_settings(base_env(DOCKHAND_URL="https://dockhand.example.com/"))
        assert s.url == "https://dockhand.example.com"

    def test_url_subpath_is_preserved(self):
        s = load_settings(base_env(DOCKHAND_URL="https://example.com/dockhand/"))
        assert s.url == "https://example.com/dockhand"

    def test_blank_optional_user_agent_defaults(self):
        s = load_settings(base_env(DOCKHAND_USER_AGENT="   "))
        assert s.user_agent == f"dockhand-mcp/{__version__}"

    def test_missing_url_raises(self):
        with pytest.raises(RuntimeError, match="DOCKHAND_URL"):
            load_settings({"DOCKHAND_API_TOKEN": "dh_test_token_1234567890"})

    def test_missing_token_raises(self):
        with pytest.raises(RuntimeError, match="DOCKHAND_API_TOKEN"):
            load_settings({"DOCKHAND_URL": "https://dockhand.example.com"})

    def test_blank_url_raises(self):
        with pytest.raises(RuntimeError, match="DOCKHAND_URL"):
            load_settings(base_env(DOCKHAND_URL="  "))

    @pytest.mark.parametrize(
        "value", ["dockhand.example.com", "ftp://dockhand.example.com", "https://"]
    )
    def test_invalid_url_raises(self, value):
        with pytest.raises(RuntimeError, match="absolute http"):
            load_settings(base_env(DOCKHAND_URL=value))

    @pytest.mark.parametrize(
        "value",
        ["https://user:pass@dockhand.example.com", "https://user@dockhand.example.com"],
    )
    def test_url_credentials_are_rejected(self, value):
        with pytest.raises(RuntimeError, match="must not contain credentials"):
            load_settings(base_env(DOCKHAND_URL=value))

    @pytest.mark.parametrize(
        "value",
        [
            "https://dockhand.example.com?token=secret",
            "https://dockhand.example.com/dh?x=1",
            "https://dockhand.example.com/dh#fragment",
        ],
    )
    def test_url_query_and_fragment_are_rejected(self, value):
        with pytest.raises(RuntimeError, match="must not contain a query string or fragment"):
            load_settings(base_env(DOCKHAND_URL=value))

    def test_token_requires_dh_prefix(self):
        with pytest.raises(RuntimeError, match="starting with 'dh_'"):
            load_settings(base_env(DOCKHAND_API_TOKEN="not-a-token"))

    def test_token_with_whitespace_is_rejected_without_echoing_value(self):
        with pytest.raises(RuntimeError, match="whitespace") as caught:
            load_settings(base_env(DOCKHAND_API_TOKEN="dh_secret\nline"))
        assert "dh_secret" not in str(caught.value)

    @pytest.mark.parametrize("value", ["true", "TRUE", "1", "Yes", "on"])
    def test_bool_true_variants(self, value):
        assert load_settings(base_env(DOCKHAND_TLS_INSECURE=value)).tls_insecure is True

    @pytest.mark.parametrize("value", ["false", "FALSE", "0", "No", "off"])
    def test_bool_false_variants(self, value):
        assert load_settings(base_env(DOCKHAND_TLS_INSECURE=value)).tls_insecure is False

    def test_invalid_bool_raises(self):
        with pytest.raises(RuntimeError, match="DOCKHAND_TLS_INSECURE"):
            load_settings(base_env(DOCKHAND_TLS_INSECURE="maybe"))

    def test_invalid_timeout_raises(self):
        with pytest.raises(RuntimeError, match="DOCKHAND_TIMEOUT"):
            load_settings(base_env(DOCKHAND_TIMEOUT="abc"))

    @pytest.mark.parametrize("value", ["0", "-1", "inf", "-inf", "nan", "Infinity"])
    def test_nonpositive_or_nonfinite_timeout_raises(self, value):
        with pytest.raises(RuntimeError, match="DOCKHAND_TIMEOUT"):
            load_settings(base_env(DOCKHAND_TIMEOUT=value))

    def test_read_only_defaults_and_parses(self):
        assert load_settings(base_env()).read_only is True
        assert load_settings(base_env(DOCKHAND_READ_ONLY="true")).read_only is True
        assert load_settings(base_env(DOCKHAND_READ_ONLY="false")).read_only is False
        assert load_settings(base_env(DOCKHAND_READ_ONLY="0")).read_only is False

    def test_max_rows(self):
        assert load_settings(base_env()).max_rows == 100
        assert load_settings(base_env(DOCKHAND_MAX_ROWS="250")).max_rows == 250
        assert load_settings(base_env(DOCKHAND_MAX_ROWS="  7 ")).max_rows == 7

    @pytest.mark.parametrize("value", ["0", "-1", "abc"])
    def test_invalid_max_rows_raises(self, value):
        with pytest.raises(RuntimeError, match="DOCKHAND_MAX_ROWS"):
            load_settings(base_env(DOCKHAND_MAX_ROWS=value))

    def test_api_token_is_not_in_repr(self):
        settings = load_settings(base_env(DOCKHAND_API_TOKEN="dh_super_secret_token"))
        assert "dh_super_secret_token" not in repr(settings)


class TestEnvBool:
    def test_unset_returns_default(self):
        assert env_bool("NOPE", {}, True) is True
        assert env_bool("NOPE", {}, False) is False

    def test_blank_returns_default(self):
        assert env_bool("NOPE", {"NOPE": ""}, True) is True


def test_settings_frozen():
    s = load_settings(base_env())
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.url = "other"  # type: ignore[misc]
