import json
from pathlib import Path

import pytest

from search_gov_crawler.search_gov_app.crawl_config import CrawlConfigs


@pytest.fixture
def crawl_sites_test_file() -> Path:
    return Path(__file__).parent / "crawl-sites-test.json"


@pytest.fixture
def crawl_sites_test_file_json(crawl_sites_test_file) -> dict:
    return json.loads(crawl_sites_test_file.resolve().read_text())


@pytest.fixture
def crawl_configs_from_test_file(crawl_sites_test_file) -> CrawlConfigs:
    return CrawlConfigs.from_file(file=crawl_sites_test_file)


@pytest.fixture
def crawl_configs_from_test_file_nothing_scheduled(crawl_configs_from_test_file) -> CrawlConfigs:
    for crawl_config in crawl_configs_from_test_file:
        crawl_config.schedule = None
        crawl_config.sitemap_schedule = None
    return crawl_configs_from_test_file
