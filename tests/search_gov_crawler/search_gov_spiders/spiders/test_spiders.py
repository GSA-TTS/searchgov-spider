import pytest

from search_gov_crawler.search_gov_spiders.spiders import SpiderStartedBy

SPIDER_STARTED_BY_TEST_CASES = [
    (SpiderStartedBy.MANUAL, "manual_run"),
    (SpiderStartedBy.SCHEDULED, "scheduled_spider"),
    (SpiderStartedBy.SITEMAP_DELTA, "sitemap_delta_spider"),
]


@pytest.mark.parametrize(("enum_member", "enum_value"), SPIDER_STARTED_BY_TEST_CASES)
def test_spider_started_by_value_unaffected_by_method(enum_member, enum_value):
    assert enum_member.value == enum_value


@pytest.mark.parametrize(("enum_member", "enum_value"), SPIDER_STARTED_BY_TEST_CASES)
def test_spider_started_by_domain_spider(enum_member, enum_value):
    assert enum_member.with_spider_name(name="domain_spider") == f"{enum_value} - domain_spider"


@pytest.mark.parametrize(("enum_member", "enum_value"), SPIDER_STARTED_BY_TEST_CASES)
def test_spider_started_by_sitemap_spider(enum_member, enum_value):
    assert enum_member.with_spider_name(name="sitemap_spider") == f"{enum_value} - sitemap_spider"
