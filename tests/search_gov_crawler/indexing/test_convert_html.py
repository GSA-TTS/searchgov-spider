import pytest

from search_gov_crawler.indexing import transform
from search_gov_crawler.search_gov_spiders.helpers import content
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem


@pytest.fixture(name="create_item_with_content")
def fixture_create_item_with_content():
    def _create_item_with_content(content: str, url: str = "https://example.com/test-article", lang: str = "en"):
        return SearchGovSpidersItem(
            response_bytes=content.encode(),
            crawl_depth=2,
            creator="test",
            content_type="text/html",
            download_milliseconds=100,
            output_target="opensearch",
            response_language=lang,
            source_url="test",
            url=url,
        )

    return _create_item_with_content


def test_convert_html_valid_article(create_item_with_content, convert_html_valid_article):
    item = create_item_with_content(content=convert_html_valid_article)
    result = transform.convert_html(item=item)

    assert result is not None
    assert result["title_en"] == "Test Article Title"
    assert result["description_en"] == "Test article description."
    assert "This is the main content of the test article." in result["content_en"]
    assert result["thumbnail_url"] == "https://example.com/image.jpg"
    assert result["language"] == "en"
    assert result["path"] == "https://example.com/test-article"
    assert result["basename"] == "test-article"
    assert result["extension"] is None
    assert result["domain_name"] == "example.com"
    assert result["url_path"] == "/test-article"
    assert len(result["id"]) == 64  # SHA256 hash
    assert result["dap_domain_visits_count"] is None


def test_convert_html_no_content(create_item_with_content, convert_html_no_content):
    item = create_item_with_content(content=convert_html_no_content)
    result = transform.convert_html(item=item)

    assert result == {}


def test_convert_html_uses_xpath_when_trafilatura_returns_no_content(
    create_item_with_content, convert_html_xpath_fallback, monkeypatch
):
    monkeypatch.setattr(transform.trafilatura, "extract", lambda *_args, **_kwargs: None)
    item = create_item_with_content(content=convert_html_xpath_fallback)

    result = transform.convert_html(item=item)

    assert "Linked paragraph text continues here." in result["content_en"]
    assert "Keep this sentence." in result["content_en"]
    assert "Header content" not in result["content_en"]
    assert "Nested header content" not in result["content_en"]
    assert "Banner class content" not in result["content_en"]
    assert "Nested banner class content" not in result["content_en"]
    assert "Ignore this sentence." not in result["content_en"]


def test_convert_html_uses_trafilatura_content(create_item_with_content, monkeypatch, simple_html_page):
    calls = {}

    def extract(content, **kwargs):
        calls["content"] = content
        calls["kwargs"] = kwargs
        return "Trafilatura extracted text. ### Ignore everything after this marker."

    monkeypatch.setattr(transform.trafilatura, "extract", extract)
    item = create_item_with_content(content=simple_html_page)

    result = transform.convert_html(item=item)

    assert result["content_en"] == "Trafilatura extracted text."
    assert calls["content"] == simple_html_page
    assert calls["kwargs"]["url"] == "https://example.com/test-article"
    assert calls["kwargs"]["prune_xpath"] == "//*[contains(@class, 'usa-banner')]"
    options = calls["kwargs"]["options"]
    assert options.fast is True
    assert options.comments is False
    assert options.formatting is False
    assert options.images is False
    assert options.links is False
    assert options.tables is True
    assert options.format == "txt"
    assert options.tei_validation is False
    assert options.max_tree_size == 50_000
    assert options.config["DEFAULT"]["EXTENSIVE_DATE_SEARCH"] == "off"
    assert options.config["DEFAULT"]["MAX_TREE_SIZE"] == "50000"


def test_convert_html_keeps_table_text_without_pipe_delimiters(create_item_with_content, convert_html_table):
    item = create_item_with_content(content=convert_html_table)

    result = transform.convert_html(item=item)

    assert "Program Funding" in result["content_en"]
    assert "Research $10 million" in result["content_en"]
    assert "Public services $20 million" in result["content_en"]
    assert "Banner class content" not in result["content_en"]
    assert "Nested banner class content" not in result["content_en"]
    assert "|" not in result["content_en"]


def test_convert_html_no_title_or_description(create_item_with_content, convert_html_no_title_or_description):
    item = create_item_with_content(content=convert_html_no_title_or_description)
    result = transform.convert_html(item=item)
    expected_content = "This is the main content of the test article."
    assert result is not None
    assert result["title_en"] is None
    assert result["description_en"] == expected_content
    assert result["content_en"] == expected_content


def test_convert_html_with_meta_site_name(create_item_with_content, convert_html_with_site_name):
    item = create_item_with_content(content=convert_html_with_site_name)
    result = transform.convert_html(item=item)
    assert result is not None
    assert result["title_en"] == "Example Site"  # Uses meta_site_name
    assert "This is the main content." in result["content_en"]


def test_convert_html_with_publish_date(create_item_with_content, convert_html_with_publish_date):
    item = create_item_with_content(content=convert_html_with_publish_date)
    result = transform.convert_html(item=item)
    assert result is not None
    assert result["updated"] is not None


def test_convert_html_with_out_publish_date(create_item_with_content, convert_html_without_publish_date):
    item = create_item_with_content(content=convert_html_without_publish_date)
    result = transform.convert_html(item=item)
    assert result is not None
    assert result["updated"] is None


def test_convert_html_languages(create_item_with_content, convert_html_languages):
    item = create_item_with_content(content=convert_html_languages, url="https://example.cn/article", lang="zh")
    result = transform.convert_html(item=item)

    assert result is not None
    assert result["content_zh"] == (
        "労化合測断秒化任面件気子人球分向無圧。了作果批入選教済球主運私信成笑論情禁。首着場研打表阪東日善能最囲値名陣必。"
        "想必愛交備見事新演内高青録断狙。詳期斉幕善確込対危継属会提円和動会分子。中常特処秘局創企真刊葉戸獲人師。前場明持二本聞通調写何観。"
        "薫大本設紋証済球取縮不園。辺案惑報湖買含応給奥専申琴真集情月続。"
    )
    assert result["title_zh"] == "Some Title"
    assert result["description_zh"] == content.sanitize_text("这是一个测试描述")
