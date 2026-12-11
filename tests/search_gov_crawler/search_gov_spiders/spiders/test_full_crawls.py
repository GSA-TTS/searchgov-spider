import json
import sys
import tempfile
from pathlib import Path

import pytest
from scrapy.crawler import CrawlerProcess
from scrapy.settings import Settings

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.search_gov_spiders.job_state.scheduler import disable_redis_job_state
from search_gov_crawler.search_gov_spiders.spiders.domain_spider import DomainSpider
from search_gov_crawler.search_gov_spiders.spiders.domain_spider_js import (
    DomainSpiderJs,
)


@pytest.fixture
def mock_scrapy_settings():
    def _create_mock_settings(spider_settings: Settings):
        spider_settings.set("SPIDER_MODULES", ["search_gov_crawler.search_gov_spiders.spiders"])
        spider_mw_replacement = {}
        for cls_name, priority in dict(spider_settings.get("SPIDER_MIDDLEWARES")).items():
            if str(cls_name).startswith("search_gov_spiders."):
                spider_mw_replacement[f"search_gov_crawler.{cls_name}"] = priority

        spider_settings.set("SPIDER_MIDDLEWARES", spider_mw_replacement)

        spider_settings.set(
            "DOWNLOADER_MIDDLEWARES",
            {
                f"search_gov_crawler.{k}": v
                for k, v in dict(spider_settings.get("DOWNLOADER_MIDDLEWARES").attributes).items()
            },
        )
        spider_settings.set("EXTENSIONS", {})
        spider_settings.set("JOBDIR", None)
        spider_settings.set("HTTPCACHE_ENABLED", True)  # noqa: FBT003
        spider_settings.set("HTTPCACHE_DBM_MODULE", "dbm.dumb")
        spider_settings.set("HTTPCACHE_DIR", Path(__file__).parent.joinpath("scrapy_httpcache"))
        spider_settings.set("HTTPCACHE_STORAGE", "scrapy.extensions.httpcache.DbmCacheStorage")
        spider_settings.set("DEPTH_LIMIT", 0)

        # Ensures cache does not change, set to False if you need to update or replace cache files
        spider_settings.set("HTTPCACHE_IGNORE_MISSING", True)  # noqa: FBT003

        # Disable scrapy-redis and return
        return disable_redis_job_state(spider_settings)

    yield _create_mock_settings

    try:
        del sys.modules["twisted.internet.reactor"]
        del sys.modules["twisted.internet"]
    except KeyError:  # pragma: no cover
        pass


FULL_CRAWL_TEST_CASES = [
    (
        DomainSpider,
        "domain_spider_settings",
        False,
        {
            "allow_query_string": False,
            "allowed_domains": "quotes.toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://quotes.toscrape.com/",
            "output_target": "csv",
            "depth_limit": 20,
            "deny_paths": None,
        },
        378,
    ),
    (
        DomainSpider,
        "domain_spider_settings",
        False,
        {
            "allow_query_string": False,
            "allowed_domains": "quotes.toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://quotes.toscrape.com/",
            "output_target": "csv",
            "depth_limit": 20,
            "deny_paths": "/tag/",
        },
        74,
    ),
    (
        DomainSpider,
        "domain_spider_settings",
        False,
        {
            "allow_query_string": False,
            "allowed_domains": "quotes.toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://quotes.toscrape.com/",
            "output_target": "csv",
            "depth_limit": 20,
            "allow_paths": ["quotes.toscrape.com/tag"],
            "deny_paths": None,
        },
        120,
    ),
    (
        DomainSpiderJs,
        "domain_spider_settings",
        True,
        {
            "allow_query_string": False,
            "allowed_domains": "quotes.toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://quotes.toscrape.com/js/",
            "output_target": "csv",
            "depth_limit": 20,
            "deny_paths": None,
        },
        388,
    ),
    (
        DomainSpiderJs,
        "domain_spider_settings",
        True,
        {
            "allow_query_string": False,
            "allowed_domains": "quotes.toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://quotes.toscrape.com/js/",
            "output_target": "csv",
            "depth_limit": 20,
            "deny_paths": None,
            "allow_paths": ["quotes.toscrape.com/js/"],
        },
        10,
    ),
    (
        DomainSpider,
        "domain_spider_settings",
        True,
        {
            "allow_query_string": False,
            "allowed_domains": "toscrape.com,quotes.toscrape.com",
            "allowed_domains_strict": True,
            "start_urls": "https://toscrape.com/",
            "output_target": "csv",
            "depth_limit": 3,
            "deny_paths": None,
            "allow_paths": None,
        },
        260,
    ),
    (
        DomainSpider,
        "domain_spider_settings",
        True,
        {
            "allow_query_string": False,
            "allowed_domains": "toscrape.com",
            "allowed_domains_strict": False,
            "start_urls": "https://toscrape.com/",
            "output_target": "csv",
            "depth_limit": 3,
            "deny_paths": None,
            "allow_paths": None,
        },
        846,
    ),
]


@pytest.mark.parametrize(
    ("spider", "settings_fixture", "use_dedup", "crawl_kwargs", "expected_results"), FULL_CRAWL_TEST_CASES
)
def test_full_crawl(
    request, monkeypatch, mock_scrapy_settings, spider, settings_fixture, use_dedup, crawl_kwargs, expected_results
):
    spider_settings = mock_scrapy_settings(spider_settings=request.getfixturevalue(settings_fixture))
    # only use dedup pipeline for js test, otherwise dupes are not cleared between runs

    spider_settings.set(
        "ITEM_PIPELINES",
        {
            f"search_gov_crawler.{k}": v
            for k, v in dict(spider_settings.get("ITEM_PIPELINES")).items()
            if (k == "search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline" or use_dedup)
        },
    )

    max_file_size = 3900  # intentionally kept low to allow for paging of files in small dataset

    with tempfile.NamedTemporaryFile(suffix=".json") as output_file:
        temp_dir = Path(str(output_file.name)).parent
        temp_dir.joinpath("output").mkdir(exist_ok=True)

        def mock_init(pipeline_cls, *_args, temp_dir=temp_dir, **_kwargs):
            pipeline_cls.file_number = 1
            pipeline_cls.output_path = temp_dir / "output"

        monkeypatch.setattr(
            "search_gov_crawler.search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline.PIPELINE_PID", 1234
        )
        monkeypatch.setattr(
            "search_gov_crawler.search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline.__init__",
            mock_init,
        )
        monkeypatch.setattr(helpers, "get_domain_visits", lambda _: {})
        monkeypatch.setattr(
            f"search_gov_crawler.search_gov_spiders.spiders.{spider.name}.BaseSettings.setmodule",
            lambda *_args, **_kwargs: None,
        )
        spider_settings.set("FEEDS", {output_file.name: {"format": "json"}})

        process = CrawlerProcess(spider_settings, install_root_handler=False)
        process.crawl(spider, **crawl_kwargs)
        process.start()

        with open(output_file.name, encoding="UTF") as f:  # noqa: PTH123
            links = json.load(f)

        split_files = list(temp_dir.glob("all-links-p*.csv"))

        # verify total links match expected
        assert len(links) == expected_results

        # verify split files exist and are under max file size
        assert all(split_file.stat().st_size < max_file_size for split_file in split_files)
