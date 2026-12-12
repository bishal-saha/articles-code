from guard.csp import content_security_policy


def test_the_policy_names_only_the_allowed_image_hosts() -> None:
    csp = content_security_policy(frozenset({"img.example.com"}), "https://api.example.com")
    assert "img-src 'self' https://img.example.com;" in csp
    assert "connect-src 'self' https://api.example.com" in csp
