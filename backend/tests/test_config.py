from app.config import Settings


def test_parse_str_list_comma_separated():
    s = Settings(
        _env_file=None,
        cors_origins="http://a.test, http://b.test",
        proxy_allowed_hosts="cdn.a.org,cdn.b.org",
    )
    assert s.cors_origins == ["http://a.test", "http://b.test"]
    assert s.proxy_allowed_hosts == ["cdn.a.org", "cdn.b.org"]


def test_parse_str_list_json_array():
    s = Settings(
        _env_file=None,
        cors_origins='["http://localhost:3000"]',
        proxy_allowed_hosts='["img.example.com"]',
    )
    assert s.cors_origins == ["http://localhost:3000"]
    assert s.proxy_allowed_hosts == ["img.example.com"]


def test_parse_str_list_empty_string():
    s = Settings(_env_file=None, cors_origins="  ", proxy_allowed_hosts="")
    assert s.cors_origins == []
    assert s.proxy_allowed_hosts == []
