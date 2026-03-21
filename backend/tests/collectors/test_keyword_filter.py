from app.collectors.keyword_filter import KeywordFilter


def test_positive_match():
    kf = KeywordFilter(positive=["frustrated", "wish there was"], negative=["hiring"])
    assert kf.should_keep("I'm so frustrated with current tools") is True


def test_negative_match():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring", "job posting"])
    assert kf.should_keep("We are hiring a senior developer") is False


def test_no_match_passes_by_default():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    # Default: no negative match → passes through
    assert kf.should_keep("Nice weather today") is True


def test_require_positive_rejects_no_match():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    assert kf.should_keep("Nice weather today", require_positive=True) is False


def test_require_positive_keeps_match():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    assert kf.should_keep("I'm frustrated", require_positive=True) is True


def test_negative_overrides_positive():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    assert kf.should_keep("Frustrated about our hiring process") is False


def test_case_insensitive():
    kf = KeywordFilter(positive=["FRUSTRATED"], negative=["HIRING"])
    assert kf.should_keep("I'm frustrated") is True
    assert kf.should_keep("We are HIRING") is False


def test_empty_text_passes_by_default():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    # Empty text has no negative match → passes
    assert kf.should_keep("") is True


def test_empty_text_rejected_with_require_positive():
    kf = KeywordFilter(positive=["frustrated"], negative=["hiring"])
    assert kf.should_keep("", require_positive=True) is False


def test_multiple_positive_matches():
    kf = KeywordFilter(positive=["frustrated", "annoying", "wish there was"], negative=[])
    assert kf.should_keep("This is so annoying") is True
