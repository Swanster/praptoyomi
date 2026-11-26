from app.config import Settings


def test_parse_str_list_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'CORS_ORIGINS=http://a.test, http://b.test\n'
        'PROXY_ALLOWED_HOSTS=cdn.a.org,cdn.b.org\n'
    )
    s = Settings(_env_file=env_file)
    assert s.cors_origins == ["http://a.test", "http://b.test"]
    assert s.proxy_allowed_hosts == ["cdn.a.org", "cdn.b.org"]


def test_parse_str_list_json_array_from_env_vars(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000"]')
    monkeypatch.setenv("PROXY_ALLOWED_HOSTS", '["img.example.com"]')
    s = Settings(_env_file=None)
    assert s.cors_origins == ["http://localhost:3000"]
    assert s.proxy_allowed_hosts == ["img.example.com"]


def test_parse_str_list_empty_string_from_env_vars(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "  ")
    monkeypatch.setenv("PROXY_ALLOWED_HOSTS", "")
    s = Settings(_env_file=None)
    assert s.cors_origins == []
    assert s.proxy_allowed_hosts == []
