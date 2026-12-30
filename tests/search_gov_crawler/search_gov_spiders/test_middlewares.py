import operator

import pytest
from scrapy import Request, Spider
from scrapy.exceptions import IgnoreRequest
from scrapy.http.response import Response
from scrapy.settings import Settings
from scrapy.spiders import SitemapSpider
from scrapy.utils.reactor import install_reactor
from scrapy.utils.test import get_crawler

from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem
from search_gov_crawler.search_gov_spiders.middlewares import (
    FreshnessSpiderDownloaderMiddleware,
    SearchGovSitemapRequestMiddleware,
    SearchGovSpidersDownloaderMiddleware,
    SearchGovSpidersOffsiteMiddleware,
    SearchGovSpidersSpiderMiddleware,
)


@pytest.fixture(name="intsall_reactor", autouse=True)
def fixture_install_reactor():
    install_reactor("twisted.internet.asyncioreactor.AsyncioSelectorReactor")


@pytest.fixture(name="test_crawler")
def fixture_test_crawler():
    return get_crawler(Spider)


MIDDLEWARE_TEST_CASES = [
    (["example.com"], False, "http://www.example.com/1", True),
    (["example.com"], True, "http://www.example.com/1", False),
    (["sub.example.com"], False, "http://sub.example.com/1", True),
    (["sub.example.com"], True, "http://www.example.com/1", False),
    (["example.com"], False, "http://example.com/1", True),
    (["example.com"], True, "http://example.com/1", True),
    (["sub.example.com"], False, "http://sub.example.com/path/more/more", True),
    (["sub.example.com"], True, "http://sub.example.com/path/more/more", True),
    (["example.gov"], False, "https://example.gov.some-service.com", False),
    (["example.gov"], True, "https://example.gov.some-service.com", False),
]


@pytest.mark.parametrize(("allowed_domain", "strict", "url", "allowed"), MIDDLEWARE_TEST_CASES)
def test_offsite_process_request_domain_filtering(test_crawler, allowed_domain, strict, url, allowed):
    spider = Spider.from_crawler(
        crawler=test_crawler,
        name="offsite_test",
        allowed_domains=allowed_domain,
        allowed_domains_strict=strict,
    )
    test_crawler.spider = spider
    mw = SearchGovSpidersOffsiteMiddleware.from_crawler(test_crawler)
    mw.spider_opened(spider)
    request = Request(url)
    if allowed:
        assert mw.process_request(request) is None
    else:
        with pytest.raises(IgnoreRequest):
            mw.process_request(request)


def test_offsite_invalid_domain_in_starting_urls(test_crawler, caplog):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="offsite_test",
        allowed_domains=["example.com"],
        start_urls=["http://www.not-an-example.com/"],
    )
    mw = SearchGovSpidersOffsiteMiddleware.from_crawler(test_crawler)
    mw.spider_opened(test_crawler.spider)

    request = Request("http://www.not-an-example.com")
    with pytest.raises(IgnoreRequest), caplog.at_level("ERROR"):
        mw.process_request(request=request)

    msg = (
        "IgnoreRequest raised for starting URL due to Offsite request: "
        f"{request.url}, allowed_domains: {test_crawler.spider.allowed_domains}"
    )
    assert msg in caplog.messages


@pytest.fixture(name="downloader_middleware")
def test_spider_downloader_middleware(test_crawler):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=False,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersDownloaderMiddleware()
    request = Request("http://www.example.com/test")
    return (mw, request)


def test_downloader_middleware_process_response(downloader_middleware):
    mw, request = downloader_middleware
    response = Response("http://www.example.com/test")
    assert mw.process_response(request, response) == response


def test_downloader_middleware_process_request(downloader_middleware):
    mw, request = downloader_middleware
    assert mw.process_request(request) is None


@pytest.mark.parametrize(
    ("path", "blocked"),
    [
        ("/blog/blog/", True),
        ("/en/en/page", True),
        ("/a/b/a/b/", True),
        ("/a/b/a/b/page.html", True),
        ("/08/08/", False),
        ("/release-notes/2024/08/08/release-notes/", False),
        ("/08/09/", False),
        ("/08/09/08/09/", True),
        ("/a/b/c/", False),
        ("/blog/post", False),
    ],
)
def test_downloader_middleware_repeating_path_filter(downloader_middleware, path, blocked):
    mw, _ = downloader_middleware
    request = Request(f"https://example.com{path}")

    if blocked:
        with pytest.raises(IgnoreRequest, match="repeating path segments"):
            mw.process_request(request)
    else:
        assert mw.process_request(request) is None


def test_downloader_middleware_process_exception(downloader_middleware):
    mw, request = downloader_middleware
    exception = Exception("This is just a test!")
    assert mw.process_exception(request, exception) is None


@pytest.mark.parametrize(
    ("dont_filter", "allow_query_string", "none_test"),
    [(True, True, "is_not"), (True, False, "is_not"), (False, True, "is_not"), (False, False, "is_")],
)
def test_spider_middleware_allow_query_string_request(test_crawler, dont_filter, allow_query_string, none_test):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=allow_query_string,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    request = Request("http://www.example.com/test?parm=value", dont_filter=dont_filter)

    assert getattr(operator, none_test)(mw.get_processed_request(request=request, response=None), None)


@pytest.mark.parametrize(
    ("request_url", "allowed_domains_strict", "bool_test"),
    [("https://www.example.com/", False, "truth"), ("https://www.example.com/", True, "not_")],
)
def test_spider_middleware_dont_filter_update(test_crawler, request_url, allowed_domains_strict, bool_test):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        start_urls="https://www.example.com/",
        allowed_domains="example.com",
        allowed_domains_strict=allowed_domains_strict,
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    request = Request(request_url, dont_filter=True)
    output = mw.get_processed_request(request=request, response=None)
    assert isinstance(output, Request)
    assert getattr(operator, bool_test)(output.dont_filter)


JSESSIONID_REMOVAL_TEST_CASES = [
    ("https://www.example.com/test", "https://www.example.com/test"),
    ("http://www.example.com/test;jsessionid=12345", "http://www.example.com/test"),
    ("http://www.example.com/test;JSESSIONID=12345", "http://www.example.com/test"),
    (
        "https://www.example.com/test/1/more;jsessionid=67890",
        "https://www.example.com/test/1/more",
    ),
    ("http://www.example.com/test;jsessionid=12345?query=string", "http://www.example.com/test?query=string"),
]


@pytest.mark.parametrize(("url_in", "url_out"), JSESSIONID_REMOVAL_TEST_CASES)
def test_spider_middleware_jsessionid_removal_request(test_crawler, url_in, url_out):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    request = Request(url_in)
    processed_request = mw.get_processed_request(request=request, response=None)
    assert processed_request.url == url_out


URL_PORT_REMOVAL_TEST_CASES = [
    ("https://www.example.com:8080/test", "https://www.example.com/test"),
    ("https://www.example.com:8080/test/test/test.html", "https://www.example.com/test/test/test.html"),
    ("https://www.example.com:8080/test/test/test.pdf", "https://www.example.com/test/test/test.pdf"),
    ("https://www.example.com:8080/", "https://www.example.com/"),
]

URL_PORT_REMOVE_REQUEST_TEST_CASES = [
    ("https://www.example.com:8080", "https://www.example.com/"),
    ("https://www.example.com:443", "https://www.example.com/"),
]


@pytest.mark.parametrize(("url_in", "url_out"), URL_PORT_REMOVAL_TEST_CASES + URL_PORT_REMOVE_REQUEST_TEST_CASES)
def test_spider_middleware_port_removal_request(test_crawler, url_in, url_out):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    request = Request(url_in)
    processed_request = mw.get_processed_request(request=request, response=None)
    assert processed_request.url == url_out


@pytest.mark.parametrize(
    ("dont_filter", "allow_query_string", "none_test"),
    [(True, True, "is_not"), (True, False, "is_not"), (False, True, "is_not"), (False, False, "is_")],
)
def test_spider_middleware_allow_query_string_item(test_crawler, dont_filter, allow_query_string, none_test):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=allow_query_string,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    item = SearchGovSpidersItem(url="http://www.example.com/test?parm=value")
    response = Response(
        url="http://www.example.com/test?parm=value",
        status=200,
        request=Request("http://www.example.com/test?parm=value", dont_filter=dont_filter),
    )

    assert getattr(operator, none_test)(mw.get_processed_item(item, response), None)


@pytest.mark.parametrize(("url_in", "url_out"), JSESSIONID_REMOVAL_TEST_CASES)
def test_spider_middleware_jsessionid_removal_item(test_crawler, url_in, url_out):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    item = SearchGovSpidersItem(url=url_in)
    response = Response(url=url_in, status=200, request=Request(url_in))

    assert mw.get_processed_item(item, response).get("url") == url_out


URL_PORT_REMOVE_ITEM_TEST_CASES = [
    ("https://www.example.com:8080", "https://www.example.com"),
    ("https://www.example.com:443", "https://www.example.com"),
]


@pytest.mark.parametrize(("url_in", "url_out"), URL_PORT_REMOVAL_TEST_CASES + URL_PORT_REMOVE_ITEM_TEST_CASES)
def test_spider_middleware_port_removal_item(test_crawler, url_in, url_out):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    item = SearchGovSpidersItem(url=url_in)
    response = Response(url=url_in, status=200, request=Request(url_in))

    assert mw.get_processed_item(item, response).get("url") == url_out


def test_spider_middleware_process_spider_input(test_crawler):
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allowed_domains="example.com",
        start_urls=["http://www.example.com"],
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)

    assert mw.process_spider_input(response=Response(url="example.com", status=200)) is None


def testspider_middleware_process_spider_output(test_crawler):
    sample_result = ["1", "2", "3"]
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allowed_domains="example.com",
        start_urls=["http://www.example.com"],
    )
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)
    assert (
        list(mw.process_spider_output(response=Response(url="example.com", status=200), result=sample_result))
        == sample_result
    )


def test_spider_middleware_spider_exception_start_url(caplog, test_crawler):
    spider = Spider.from_crawler(
        crawler=test_crawler,
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
        start_urls=["http://www.example.com/"],
    )
    test_crawler.spider = spider
    mw = SearchGovSpidersSpiderMiddleware.from_crawler(test_crawler)

    mw.spider_opened(spider)
    response = Response(
        url="http://www.example.com/",
        status=403,
        request=Request("http://www.example.com/", meta={"is_start_request": True}),
    )

    with caplog.at_level("ERROR"):
        mw.process_spider_exception(
            response=response,
            exception=IgnoreRequest("Ignore this test request"),
        )
        msg = (
            "Error occured while accessing start url: http://www.example.com/: response: <403 http://www.example.com/>"
        )
        assert msg in caplog.messages


def test_freshness_spider_downloader_middleware(caplog, test_crawler):
    test_crawler.spider = Spider.from_crawler(name="test", crawler=test_crawler)

    with caplog.at_level("INFO"):
        mw = FreshnessSpiderDownloaderMiddleware.from_crawler(test_crawler)
    mw_kwargs = {"request": Request("http://www.example.com/"), "exception": Exception("This is just a test!")}
    result = mw.process_exception(**mw_kwargs)
    expected_result = Response(url="http://www.example.com/", status=0, request=mw_kwargs["request"])
    expected_result.meta["exception"] = mw_kwargs["exception"]

    assert isinstance(result, Response)
    assert result.url == "http://www.example.com/"
    assert result.status == 0
    assert result.request == mw_kwargs["request"]
    assert result.meta["exception"] == mw_kwargs["exception"]
    assert "Error occured while accessing URL: http://www.example.com/: This is just a test!" in caplog.messages


@pytest.mark.parametrize("handle_javascript", [True, False])
def test_searchgov_sitemap_request_middleware(test_crawler, handle_javascript):
    test_crawler.settings = Settings(
        {
            "JS_RENDER_WAIT_MILLISECONDS": 2500,
            "SITEMAP_DOWNLOAD_MAXSIZE": 35 * 1024 * 1024,
            "SITEMAP_DOWNLOAD_TIMEOUT": 45,
        }
    )
    test_crawler.spider = Spider.from_crawler(
        crawler=test_crawler, name="test_spider", handle_javascript=handle_javascript
    )

    def _parse_sitemap(_response):
        return None

    mw = SearchGovSitemapRequestMiddleware.from_crawler(test_crawler)
    sitemap_request = Request("https://example.com/sitemap.xml", callback=_parse_sitemap)
    page_request = Request("https://example.com/page", callback=test_crawler.spider.parse)

    mw.process_request(sitemap_request)
    mw.process_request(page_request)

    assert not sitemap_request.meta.get("playwright")
    assert bool(page_request.meta.get("playwright")) is handle_javascript
    if handle_javascript:
        page_method = page_request.meta["playwright_page_methods"][0]
        assert page_method.method == "wait_for_timeout"
        assert page_method.args == (2500,)
    assert sitemap_request.meta["download_maxsize"] == 35 * 1024 * 1024
    assert sitemap_request.meta["download_timeout"] == 45
    assert "download_maxsize" not in page_request.meta
    assert "download_timeout" not in page_request.meta


@pytest.mark.parametrize(
    "sitemap_url",
    ["https://www.example.gov/sitemap.xml", "https://www.example.gov/sitemap.aspx"],
)
def test_sitemap_request_middleware_limits(sitemap_url):
    test_crawler = get_crawler(
        Spider,
        settings_dict={"SITEMAP_DOWNLOAD_MAXSIZE": 35 * 1024 * 1024, "SITEMAP_DOWNLOAD_TIMEOUT": 45},
    )
    test_crawler.spider = SitemapSpider.from_crawler(
        crawler=test_crawler,
        name="test_sitemap",
        handle_javascript=False,
    )
    middleware = SearchGovSitemapRequestMiddleware.from_crawler(test_crawler)
    sitemap_request = Request(sitemap_url, callback=test_crawler.spider._parse_sitemap)
    page_request = Request("https://www.example.gov/page", callback=test_crawler.spider.parse)

    middleware.process_request(sitemap_request)
    middleware.process_request(page_request)

    assert sitemap_request.meta["download_maxsize"] == 35 * 1024 * 1024
    assert sitemap_request.meta["download_timeout"] == 45
    assert "download_maxsize" not in page_request.meta
    assert "download_timeout" not in page_request.meta
