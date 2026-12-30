import re

import pytest
from scrapy.http.request import Request
from scrapy.http.response import Response

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.search_gov_spiders.spiders.domain_spider import DomainSpider
from search_gov_crawler.search_gov_spiders.spiders.domain_spider_js import DomainSpiderJs


@pytest.fixture
def spider_kwargs() -> dict:
    return {
        "allowed_domains": "example.com",
        "start_urls": "http://example.com/",
        "output_target": "csv",
        "allow_query_string": True,
        "deny_paths": "/deny/path",
        "sitemap_url": "http://example.com/sitemap.xml",
    }


@pytest.fixture
def domain_spider(monkeypatch, spider_kwargs) -> DomainSpider:
    monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
    return DomainSpider(**spider_kwargs)


@pytest.fixture
def domain_spider_js(monkeypatch, spider_kwargs) -> DomainSpiderJs:
    monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
    return DomainSpiderJs(**spider_kwargs)


@pytest.fixture
def sample_request() -> Request:
    return Request(url="http://example.com", encoding="utf-8")


@pytest.mark.parametrize(
    ("spider_fixture", "content_type"),
    [
        ("domain_spider", "text/html"),
        ("domain_spider_js", "text/html"),
        ("domain_spider", "text/html;utf-8"),
        ("domain_spider_js", "text/html;utf-8"),
        ("domain_spider", "text/plain"),
        ("domain_spider_js", "text/plain"),
    ],
)
def test_valid_content(request, spider_fixture, sample_request, content_type):
    spider = request.getfixturevalue(spider_fixture)
    response = Response(url="http://example.com", request=sample_request, headers={"content-type": content_type})
    results = next(spider.parse_item(response), None)
    assert results is not None
    assert results.get("url") == "http://example.com"
    assert results.get("creator") == f"manual-{spider.name}.py"


@pytest.mark.parametrize(
    ("spider_cls", "expected_creator"),
    [
        (DomainSpider, "scheduled-domain_spider.py"),
        (DomainSpiderJs, "scheduled-domain_spider_js.py"),
    ],
)
def test_scheduled_crawl_creator(monkeypatch, spider_kwargs, sample_request, spider_cls, expected_creator):
    monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
    spider = spider_cls(**spider_kwargs, started_by="scheduled_spider")
    response = Response(url="http://example.com", request=sample_request, headers={"content-type": "text/html"})

    item = next(spider.parse_item(response))

    assert item.get("creator") == expected_creator


@pytest.mark.parametrize(
    ("spider_fixture", "content_type"),
    [
        ("domain_spider", "media/image"),
        ("domain_spider_js", "media/image"),
    ],
)
def test_invalid_content(request, spider_fixture, sample_request, content_type):
    spider = request.getfixturevalue(spider_fixture)
    response = Response(url="http://example.com", request=sample_request, headers={"content-type": content_type})
    results = next(spider.parse_item(response), None)
    assert results is None


INVALID_ARGS_TEST_CASES = [
    (
        DomainSpider,
        {"allowed_domains": "test.example.com", "output_target": "csv"},
        TypeError,
        "DomainSpider.__init__() missing 1 required keyword-only argument: 'start_urls'",
    ),
    (
        DomainSpiderJs,
        {"allowed_domains": "test.example.com", "output_target": "csv"},
        TypeError,
        "DomainSpiderJs.__init__() missing 1 required keyword-only argument: 'start_urls'",
    ),
    (
        DomainSpider,
        {"allowed_domains": "test.example.com", "start_urls": "http://test.example.com/", "output_target": "yaml"},
        ValueError,
        "Invalid arguments: output_target must be one of the following: ['csv', 'opensearch']",
    ),
    (
        DomainSpiderJs,
        {"allowed_domains": "test.example.com", "start_urls": "http://test.example.com/", "output_target": "yaml"},
        ValueError,
        "Invalid arguments: output_target must be one of the following: ['csv', 'opensearch']",
    ),
    (
        DomainSpider,
        {"allowed_domains": "test.example.com", "start_urls": "123456", "output_target": "yaml"},
        ValueError,
        "Invalid argument! '123456' must be a valid list of URLs or domain names.",
    ),
    (
        DomainSpiderJs,
        {"allowed_domains": "1", "start_urls": "http://test.example.com/", "output_target": "yaml"},
        ValueError,
        "Invalid argument! '1' must be a valid list of URLs or domain names.",
    ),
    (
        DomainSpider,
        {
            "allowed_domains": "test.example.com",
            "start_urls": "http://test.example.com/",
            "output_target": "csv",
            "sitemap_url": "waaaaaa",
        },
        ValueError,
        "Invalid argument! 'waaaaaa' must be a valid list of URLs or domain names.",
    ),
    (
        DomainSpiderJs,
        {
            "allowed_domains": "test.example.com",
            "start_urls": "http://test.example.com/",
            "output_target": "csv",
            "sitemap_url": "sitemap",
        },
        ValueError,
        "Invalid argument! 'sitemap' must be a valid list of URLs or domain names.",
    ),
]


@pytest.mark.parametrize(("spider_cls", "kwargs", "error", "msg"), INVALID_ARGS_TEST_CASES)
def test_invalid_args(spider_cls, kwargs, error, msg):
    with pytest.raises(error, match=re.escape(msg)):
        spider_cls(**kwargs)


INVALID_DEPTH_LIMIT_TEST_CASES = [
    (
        DomainSpider,
        {
            "allowed_domains": "test.example.com",
            "start_urls": "http://test.example.com/",
            "output_target": "csv",
        },
        "Search Depth must be between 1 and 250 inclusive. You submitted: %s ",
    ),
    (
        DomainSpiderJs,
        {
            "allowed_domains": "test.example.com",
            "start_urls": "http://test.example.com/",
            "output_target": "csv",
        },
        "Search Depth must be between 1 and 250 inclusive. You submitted: %s ",
    ),
]


@pytest.mark.parametrize(("spider_cls", "kwargs", "msg"), INVALID_DEPTH_LIMIT_TEST_CASES)
def test_invalid_args_crawl_limit(mocker, monkeypatch, spider_cls, kwargs, msg):
    monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
    depth_limit = 5000
    with pytest.raises(ValueError, match=msg % depth_limit):
        spider_cls.from_crawler(crawler=mocker.MagicMock(), **kwargs, depth_limit=depth_limit)


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("allowed_domains", ["example.com"]),
        ("start_urls", ["http://example.com/"]),
        ("output_target", "csv"),
        ("allow_query_string", True),
        ("_deny_paths", "/deny/path"),
    ],
)
def test_domain_spider_init(domain_spider, attribute, value):
    assert getattr(domain_spider, attribute) == value


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("allowed_domains", ["example.com"]),
        ("start_urls", ["http://example.com/"]),
        ("output_target", "csv"),
        ("allow_query_string", True),
        ("_deny_paths", "/deny/path"),
    ],
)
def test_domain_spider_js_init(domain_spider_js, attribute, value):
    assert getattr(domain_spider_js, attribute) == value


@pytest.mark.parametrize(
    ("spider_cls", "allow_query_string"),
    [
        (DomainSpider, "False"),
        (DomainSpider, "something else"),
        (DomainSpiderJs, "false"),
        (DomainSpiderJs, "not a boolean"),
    ],
)
def test_spider_init_allow_query_string_str_input(monkeypatch, spider_cls, spider_kwargs, allow_query_string):
    monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
    spider_kwargs["allow_query_string"] = allow_query_string
    spider = spider_cls(**spider_kwargs)
    assert spider.allow_query_string is False


@pytest.mark.parametrize(
    ("spider_fixture", "meta_key", "meta_value"),
    [
        ("domain_spider", "source_url", "http://www.example.com/source"),
        ("domain_spider_js", "source_url", "http://www.example.com/source"),
        ("domain_spider_js", "playwright", True),
    ],
)
def test_update_request_meta(request, spider_fixture, sample_request, meta_key, meta_value):
    spider = request.getfixturevalue(spider_fixture)
    response_request = Request(url="http://www.example.com/source", encoding="utf-8")
    updated_request = spider.update_request_meta(
        request=sample_request, response=Response(url="http://www.example.com", request=response_request)
    )

    assert updated_request.meta[meta_key] == meta_value


@pytest.mark.asyncio
async def test_domain_spider_js_start_requests_enable_playwright(domain_spider_js):
    requests = [request async for request in domain_spider_js.start()]

    assert [request.url for request in requests] == ["http://example.com/"]
    assert requests[0].dont_filter
    assert requests[0].meta["playwright"] is True


@pytest.mark.parametrize("spider_fixture", ["domain_spider", "domain_spider_js"])
def test_parse_start_url(mocker, request, spider_fixture):
    spider = request.getfixturevalue(spider_fixture)
    mock_parse_item = mocker.patch(
        f"search_gov_crawler.search_gov_spiders.spiders.{spider_fixture}.{spider.__class__.__name__}.parse_item"
    )
    response_request = Request(url="http://www.example.com/source", encoding="utf-8")

    spider.parse_start_url(response=Response(url="http://www.example.com", request=response_request))
    assert mock_parse_item.call_args.kwargs["response"].request.meta["source_url"] == "http://example.com/sitemap.xml"
