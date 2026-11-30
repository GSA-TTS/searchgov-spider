import os

import pytest
from scrapy import Spider
from scrapy.crawler import Crawler
from scrapy.utils.reactor import install_reactor
from scrapy.utils.test import get_crawler

from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem
from search_gov_crawler.search_gov_spiders.pipelines.pipelines import SearchGovSpidersPipeline


@pytest.fixture(autouse=True)
def intsall_reactor():
    install_reactor("twisted.internet.asyncioreactor.AsyncioSelectorReactor")


@pytest.fixture
def sample_crawler() -> Crawler:
    crawler = get_crawler(Spider)
    spider = Spider.from_crawler(
        crawler=crawler,
        name="urls_test",
        allow_query_string=True,
        allowed_domains="example.com",
        output_target="csv",
    )
    crawler.spider = spider
    return crawler


@pytest.fixture
def sample_item_csv() -> SearchGovSpidersItem:
    """Fixture for a sample item with a URL."""
    item = SearchGovSpidersItem()
    item["url"] = "http://example.com"
    item["output_target"] = "csv"
    return item


@pytest.fixture(name="sample_item_long")
def fixture_sample_item_long() -> SearchGovSpidersItem:
    """Fixture for a longer sample item to make triggering rotate a bit easier"""
    item = SearchGovSpidersItem()
    item["url"] = f"http://example.com/this/is/a/{'really/' * 141}long/url"  # len 1024
    item["output_target"] = "csv"
    return item


@pytest.fixture
def mock_open(mocker):
    return mocker.patch("builtins.open", mocker.mock_open())


@pytest.fixture
def mock_pipeline(mocker, sample_crawler) -> SearchGovSpidersPipeline:
    mocker.patch("builtins.open", mocker.mock_open())
    mocker.patch.dict(os.environ, {})
    mocker.patch("search_gov_crawler.search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline.APP_PID", 1234)
    return SearchGovSpidersPipeline.from_crawler(sample_crawler)


def test_write_to_file(mock_pipeline, mock_open, sample_item_csv, mocker):
    """Test that URLs are written to files when SPIDER_URLS_API is not set."""
    mocker.patch.object(SearchGovSpidersPipeline, "_file_size", return_value=100)
    mock_pipeline.process_item(sample_item_csv)

    assert "html_content" not in sample_item_csv, "Key 'html_content' should not be in the item after it's processed"
    assert "output_target" not in sample_item_csv, "Key 'output_target' should not be in the item after it's processed"

    # Ensure file is opened and written to
    mock_open.assert_called_once_with(mock_pipeline.file_path, "a", encoding="utf-8")
    mock_open().write.assert_any_call(sample_item_csv["url"] + "\n")


def test_close_spider_file(mock_pipeline, sample_item_csv, mock_open, mocker):
    """Test that the spider file is closed after processing."""
    mocker.patch.object(SearchGovSpidersPipeline, "_file_size", return_value=100)
    mock_pipeline.process_item(sample_item_csv)
    mock_pipeline.close_spider()
    mock_open().close.assert_called_once()


def test_rotate_file(mock_pipeline, mock_open, sample_item_csv, mocker):
    """Test that file rotation occurs when max size is exceeded."""
    mock_rename = mocker.patch("os.rename")
    mocker.patch.object(
        SearchGovSpidersPipeline,
        "_file_size",
        return_value=SearchGovSpidersPipeline.MAX_URL_BATCH_SIZE_BYTES,
    )
    mock_pipeline.process_item(sample_item_csv)

    # Check if the file was rotated
    mock_open.assert_called_with(mock_pipeline.file_path, "a", encoding="utf-8")
    mock_open().close.assert_called()
    mock_rename.assert_called_once()
