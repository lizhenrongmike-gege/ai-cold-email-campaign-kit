from lib.enrich.posts import Post, is_authored_by


def test_authored_by_name_match():
    p = Post(text="x", author="Dana Lee", url="https://linkedin.com/posts/danalee_abc")
    assert is_authored_by(p, "Dana Lee")
    assert is_authored_by(p, "dana lee")            # case-insensitive
    assert not is_authored_by(p, "Jordan Kim")


def test_authored_by_handle_in_url():
    p = Post(text="x", author="", url="https://www.linkedin.com/posts/danalee_activity-1")
    assert is_authored_by(p, "Dana Lee", "https://linkedin.com/in/danalee")
    assert not is_authored_by(p, "Dana Lee", "https://linkedin.com/in/someoneelse")


def test_authored_by_empty_is_false():
    assert not is_authored_by(Post(text="x"), "Dana Lee")
