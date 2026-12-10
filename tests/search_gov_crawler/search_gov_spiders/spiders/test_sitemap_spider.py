import pytest
from scrapy import Request
from scrapy.http import Response

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem
from search_gov_crawler.search_gov_spiders.spiders import SITEMAP_LOCATIONS
from search_gov_crawler.search_gov_spiders.spiders.sitemap_spider import SearchgovSitemapSpider


@pytest.fixture
def required_sitemap_spider_kwargs():
    return {"allowed_domains": "www.example.gov", "start_urls": "https://www.example.gov"}


@pytest.fixture
def create_sitemap_spider(mocker, required_sitemap_spider_kwargs):
    def _sitemap_spider(test_kwargs: dict | None = None):
        mock_domain_visits = mocker.patch(
            "search_gov_crawler.search_gov_spiders.helpers.domain_spider.get_domain_visits"
        )
        mock_domain_visits.return_value = {}
        spider_kwargs = required_sitemap_spider_kwargs | (test_kwargs or {})
        sitemap_spider = SearchgovSitemapSpider(**spider_kwargs)
        sitemap_spider.crawler = mocker.MagicMock()

        return sitemap_spider

    return _sitemap_spider


@pytest.fixture
def base_sitemap_spider(create_sitemap_spider):
    return create_sitemap_spider()


@pytest.mark.parametrize(
    ("spider_kwargs", "additional_sitemaps"),
    [
        ({}, 1),
        ({"sitemap_urls": ["https://www.example.gov/sitemap.xml", "https://www.example.gov/custom-sitemap.xml"]}, 2),
        ({"start_urls": "https://www.example.gov,https://www.example-two.gov"}, len(SITEMAP_LOCATIONS) + 2),
    ],
    ids=["no input, expect robots.txt", "one new, one duplicate", "multiple start urls, double urls"],
)
def test_sitemap_spider_sitemap_urls(create_sitemap_spider, spider_kwargs, additional_sitemaps):
    sitemap_spider = create_sitemap_spider(spider_kwargs)
    assert len(sitemap_spider.sitemap_urls) == len(SITEMAP_LOCATIONS) + additional_sitemaps


def test_sitemap_spider_sitemap_filter_no_args(base_sitemap_spider):
    entries = [
        {"loc": url}
        for url in [
            "https://www.example.gov/1",
            "https://www.example.gov/2",
            "https://www.example.gov/3",
            "https://www.example.gov/4.7z",
        ]
    ]
    assert list(base_sitemap_spider.sitemap_filter(entries=entries)) == entries[:3]


@pytest.fixture
def sitemap_spider_args_allow_paths():
    return {"allow_paths": "/allowed/"}


@pytest.fixture
def sitemap_spider_args_deny_paths():
    return {"deny_paths": "/deny-1/,/deny-2/"}


@pytest.fixture
def sitemap_spider_args_allow_paths_deny_paths():
    return {"allow_paths": "/allowed/", "deny_paths": "/deny-1/,/deny-2/"}


@pytest.mark.parametrize(
    ("fixture_name", "expected_urls"),
    [
        ("sitemap_spider_args_allow_paths", 3),
        ("sitemap_spider_args_deny_paths", 3),
        ("sitemap_spider_args_allow_paths_deny_paths", 2),
    ],
)
def test_sitemap_spider_sitemap_filter_args(request, create_sitemap_spider, fixture_name, expected_urls):
    spider_kwargs = request.getfixturevalue(fixture_name)
    sitemap_spider = create_sitemap_spider(spider_kwargs)
    entries = [
        {"loc": url}
        for url in [
            "https://www.example.gov/allowed/page",
            "https://www.example.gov/allowed/another/page",
            "https://www.example.gov/allowed/deny-1/page",
            "https://www.example.gov/deny-2/page",
            "https://www.example.gov",
        ]
    ]

    filtered_urls = list(sitemap_spider.sitemap_filter(entries=entries))
    assert len(filtered_urls) == expected_urls


def test_sitemap_spider_parse(mocker, base_sitemap_spider):
    mock_get_content_type = mocker.patch(
        "search_gov_crawler.search_gov_spiders.helpers.domain_spider.get_simple_content_type"
    )
    mock_get_content_type.return_value = "text/html"

    mock_get_download_milliseconds = mocker.patch(
        "search_gov_crawler.search_gov_spiders.helpers.domain_spider.get_download_milliseconds"
    )
    mock_get_download_milliseconds.return_value = 100

    mock_get_response_language_code = mocker.patch(
        "search_gov_crawler.search_gov_spiders.helpers.domain_spider.get_response_language_code"
    )
    mock_get_response_language_code.return_value = "en"

    request = Request(url="https://www.example.gov/sitemap.xml")
    request.meta["source_url"] = "https://www.example.gov/sitemap.xml"
    response = Response(
        url="https://www.example.gov/home/",
        body=b"This is a website! can you believe it??",
        status=200,
        request=request,
    )

    item = next(base_sitemap_spider.parse(response))
    assert isinstance(item, SearchGovSpidersItem)
    assert dict(item) == {
        "content_type": "text/html",
        "creator": "manual_run",
        "crawl_depth": 1,
        "download_milliseconds": 100,
        "output_target": "opensearch",
        "response_bytes": b"This is a website! can you believe it??",
        "response_language": "en",
        "source_url": "https://www.example.gov/sitemap.xml",
        "url": "https://www.example.gov/home/",
    }


@pytest.mark.parametrize(
    ("meta_key", "meta_value"),
    [("playwright", True), ("source_url", "http://www.example.gov/source")],
)
def test_update_request_meta(base_sitemap_spider, meta_key, meta_value):
    request = Request(url="http://example.gov/page", encoding="utf-8")
    response_request = Request(url="http://www.example.gov/source", encoding="utf-8")

    base_sitemap_spider.handle_javascript = True
    updated_request = base_sitemap_spider.update_request_meta(
        request=request, response=Response(url="http://www.example.com", request=response_request)
    )

    assert updated_request.meta[meta_key] == meta_value


@pytest.fixture
def sitemap_spider_from_crawler(mocker, project_settings, required_sitemap_spider_kwargs):
    mock_domain_visits = mocker.patch("search_gov_crawler.search_gov_spiders.helpers.domain_spider.get_domain_visits")
    mock_domain_visits.return_value = {}

    mock_crawler = mocker.MagicMock()
    mock_crawler.settings = project_settings

    sitemap_spider_kwargs = required_sitemap_spider_kwargs | {"handle_javascript": True}
    return SearchgovSitemapSpider.from_crawler(crawler=mock_crawler, **sitemap_spider_kwargs)


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("PLAYWRIGHT_ABORT_REQUEST", helpers.should_abort_playwright_request),
        ("PLAYWRIGHT_BROWSER_TYPE", "chromium"),
        ("PLAYWRIGHT_LAUNCH_OPTIONS", {"headless": True}),
        (
            "DOWNLOAD_HANDLERS",
            {
                "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
                "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
            },
        ),
    ],
)
def test_sitemap_spider_from_crawler(sitemap_spider_from_crawler, setting, value):
    assert sitemap_spider_from_crawler.settings.get(setting) == value


@pytest.fixture
def sitemap_spider_settings(project_settings):
    SearchgovSitemapSpider.update_settings(settings=project_settings)
    return project_settings


PROJECT_SETTINGS_TEST_CASES = [
    ("CONCURRENT_REQUESTS", 1),
    ("CONCURRENT_REQUESTS_PER_DOMAIN", 1),
    ("DOWNLOAD_DELAY", 1),
    ("ROBOTSTXT_OBEY", True),
    ("SCHEDULER_PRIORITY_QUEUE", "scrapy.pqueues.DownloaderAwarePriorityQueue"),
    ("CLOSESPIDER_TIMEOUT_NO_ITEM", 86400),
    ("DUPEFILTER_CLASS", "search_gov_spiders.job_state.dupefilter.SearchGovSpiderRedisDupeFilter"),
    ("SCHEDULER", "search_gov_spiders.job_state.scheduler.SearchGovSpiderRedisScheduler"),
    ("SCHEDULER_PERSIST", True),
    ("SCHEDULER_QUEUE_KEY", "spider.%(spider)s.requests"),
    ("SCHEDULER_QUEUE_CLASS", "search_gov_spiders.job_state.queue.SearchGovSpiderFifoQueue"),
    ("SCHEDULER_DUPEFILTER_KEY", "spider.%(spider)s.dupefilter"),
    ("SCHEDULER_KEY_ORPHAN_AGE", 604800),
    (
        "SPIDER_MIDDLEWARES",
        {
            "scrapy.spidermiddlewares.start.StartSpiderMiddleware": 0,
            "search_gov_spiders.middlewares.SearchGovSpidersSpiderMiddleware": 543,
        },
    ),
    (
        "DOWNLOADER_MIDDLEWARES",
        {
            "search_gov_spiders.middlewares.SearchGovSpidersOffsiteMiddleware": 100,
            "search_gov_spiders.middlewares.SearchGovSpidersDownloaderMiddleware": 543,
        },
    ),
    (
        "EXTENSIONS",
        {
            "search_gov_spiders.extensions.json_logging.JsonLogging": -1,
            "search_gov_spiders.extensions.scheduler_queue.RedisSchedulerQueue": 500,
            "spidermon.contrib.scrapy.extensions.Spidermon": 600,
        },
    ),
    (
        "ITEM_PIPELINES",
        {
            "search_gov_spiders.pipelines.pipelines.DeDeuplicatorPipeline": 100,
            "search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline": 200,
        },
    ),
    ("REDIS_HOST", "localhost"),
    ("REDIS_PORT", 6379),
    ("REDIS_DB", 1),
    ("REDIS_PARAMS", {}),
]


@pytest.mark.parametrize(("setting", "value"), PROJECT_SETTINGS_TEST_CASES)
def test_sitemap_spider_update_settings(sitemap_spider_settings, setting, value):
    assert sitemap_spider_settings.get(setting) == value
