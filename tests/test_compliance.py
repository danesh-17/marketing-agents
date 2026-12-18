from market_agents.compliance import all_strings, check_claims, text_violations


def test_all_strings_walks_nested():
    assert sorted(all_strings({"a": "x", "b": ["y", {"c": "z"}], "n": 3})) == ["x", "y", "z"]


def test_banned_words_whole_word_only(brand, product_info):
    v = text_violations(brand, product_info, {"t": "A cheap deal"})
    assert any("banned word 'cheap'" in x for x in v)
    assert text_violations(brand, product_info, {"t": "Cheapskate is a different word"}) == []


def test_risky_claims_flagged_unless_approved(brand, product_info):
    assert any("guaranteed" in x for x in text_violations(brand, product_info, {"t": "Guaranteed to relax you"}))
    assert any("100%" in x for x in text_violations(brand, product_info, {"t": "100% natural"}))
    approved = product_info.model_copy(update={"approved_claims": ["Guaranteed delivery in 2 days"]})
    assert text_violations(brand, approved, {"t": "Guaranteed delivery in 2 days"}) == []


def test_cure_does_not_match_inside_secure(brand, product_info):
    assert text_violations(brand, product_info, {"t": "A secure lid and a procure-free life"}) == []


def test_check_claims_maps_issues_to_items(llm, product_info):
    llm.claim_issue = ("item_1", "Burns for 200 hours", "burn time is 45 hours")
    out = check_claims(llm, product_info, {"item_0": "ok", "item_1": "Burns for 200 hours"})
    assert list(out) == ["item_1"] and "200 hours" in out["item_1"][0]
    assert check_claims(llm, product_info, {}) == {}
