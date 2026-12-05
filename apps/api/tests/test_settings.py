from vmp.settings import Settings


def test_api_key_wins_over_subscription_token():
    s = Settings(anthropic_api_key="key", claude_code_oauth_token="tok", _env_file=None)
    assert s.claude_env() == {"ANTHROPIC_API_KEY": "key"}


def test_subscription_token_is_used_when_there_is_no_api_key():
    s = Settings(anthropic_api_key="", claude_code_oauth_token="tok", _env_file=None)
    assert s.claude_env() == {"CLAUDE_CODE_OAUTH_TOKEN": "tok"}
    assert s.claude_configured


def test_missing_claude_credentials_are_reported_not_fatal():
    s = Settings(anthropic_api_key="", claude_code_oauth_token="", _env_file=None)
    assert not s.claude_configured
    assert s.claude_env() == {}
