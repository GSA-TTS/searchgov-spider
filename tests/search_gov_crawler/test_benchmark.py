import os
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from freezegun import freeze_time
from opensearchpy import OpenSearch

from search_gov_crawler import scrapy_scheduler
from search_gov_crawler.benchmark import (
    BenchmarkJobArguments,
    benchmark_from_args,
    benchmark_from_file,
    create_apscheduler_job,
    init_scheduler,
)
from search_gov_crawler.search_gov_app.crawl_config import CrawlConfig


@pytest.fixture(name="mock_opensearch_client")
def fixture_mock_opensearch_client():
    client = MagicMock(spec=OpenSearch)
    client.indices = MagicMock()
    client.indices.exists = MagicMock()
    client.indices.create = MagicMock()
    return client


@pytest.mark.parametrize(("scrapy_max_workers", "expected_val"), [("100", 100), (None, 5)])
def test_init_scheduler(caplog, monkeypatch, scrapy_max_workers, expected_val):
    if scrapy_max_workers:
        monkeypatch.setenv("SPIDER_SCRAPY_MAX_WORKERS", scrapy_max_workers)
    else:
        monkeypatch.delenv("SPIDER_SCRAPY_MAX_WORKERS", raising=False)

    monkeypatch.setattr(os, "cpu_count", lambda: 10)

    with caplog.at_level("INFO"):
        scheduler = init_scheduler()

    # ensure config does not change without a failure here
    assert scheduler._job_defaults == {
        "misfire_grace_time": None,
        "coalesce": True,
        "max_instances": 1,
    }
    assert f"Max workers for schedule set to {expected_val}" in caplog.messages


@freeze_time("2024-01-01 00:00:00", tz_offset=0)
@pytest.mark.parametrize(
    ("handle_javascript", "spider_arg"),
    [(True, "domain_spider_js"), (False, "domain_spider")],
)
def test_create_apscheduler_job(handle_javascript, spider_arg):
    test_args = BenchmarkJobArguments(
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
        allowed_domains_strict=False,
        starting_urls="https://www.example.com",
        handle_javascript=handle_javascript,
        output_target="csv",
        runtime_offset_seconds=5,
        depth_limit=3,
        allow_paths=["/good-stuff"],
        deny_paths=["/deny-path1/", "/deny-path2/"],
        sitemap_domains="example.com",
        sitemap_urls=["https://www.example.com/sitemap.xml"],
        job_id=None,
    )

    assert create_apscheduler_job(spider="domain_spider", benchmark_job_args=test_args) == {
        "func": scrapy_scheduler.run_scrapy_crawl,
        "id": f"benchmark - {test_args.name}",
        "name": f"benchmark - {test_args.name}",
        "next_run_time": datetime(2024, 1, 1, 0, 0, 5, tzinfo=UTC),
        "kwargs": {
            "spider": spider_arg,
            "allow_query_string": test_args.allow_query_string,
            "allowed_domains": test_args.allowed_domains,
            "allowed_domains_strict": test_args.allowed_domains_strict,
            "start_urls": test_args.starting_urls,
            "output_target": test_args.output_target,
            "depth_limit": test_args.depth_limit,
            "allow_paths": test_args.allow_paths,
            "deny_paths": test_args.deny_paths,
            "started_by": "manual_run",
        },
    }


class MockScheduler:
    @staticmethod
    def add_job(*_args, **_kwargs):
        return True

    @staticmethod
    def start():
        return True

    @staticmethod
    def shutdown():
        return True


def test_benchmark_from_args(caplog, monkeypatch, mock_opensearch_client):
    with patch(
        "search_gov_crawler.indexing.opensearch.SearchGovOpensearch.client",
        return_value=mock_opensearch_client,
    ):
        monkeypatch.setattr(time, "sleep", lambda _: True)
        monkeypatch.setattr("search_gov_crawler.benchmark.init_scheduler", lambda: MockScheduler())  # noqa: PLW0108
        test_args = {
            "allow_query_string": True,
            "allowed_domains": "unit-test.example.com",
            "allowed_domains_strict": False,
            "starting_urls": "https://unit-test.example.com",
            "handle_javascript": False,
            "output_target": "csv",
            "runtime_offset_seconds": 0,
            "depth_limit": 3,
            "allow_paths": "/good-stuff-here",
            "deny_paths": "/deny-path1/,/deny-path2/",
        }
        with caplog.at_level("INFO"):
            benchmark_from_args(**test_args)

        expected_log_msg = (
            "Starting benchmark from args! allow_query_string=True allowed_domains=unit-test.example.com "
            "allowed_domains_strict=False starting_urls=https://unit-test.example.com handle_javascript=False "
            "output_target=csv runtime_offset_seconds=0 depth_limit=3 allow_paths=/good-stuff-here "
            "deny_paths=/deny-path1/,/deny-path2/"
        )
        assert expected_log_msg in caplog.messages


def test_benchmark_from_file(caplog, monkeypatch, mock_opensearch_client):
    with patch(
        "search_gov_crawler.indexing.opensearch.SearchGovOpensearch.client",
        return_value=mock_opensearch_client,
    ):
        monkeypatch.setattr(time, "sleep", lambda _: True)
        monkeypatch.setattr("search_gov_crawler.benchmark.init_scheduler", lambda: MockScheduler())  # noqa: PLW0108

        input_file = Path(__file__).parent.parent / "crawl-sites-test.json"
        with caplog.at_level("INFO"):
            benchmark_from_file(input_file=input_file, runtime_offset_seconds=0)

        assert (
            "Starting benchmark from file! input_file=crawl-sites-test.json runtime_offset_seconds=0" in caplog.messages
        )


def test_benchmark_from_file_missing_file():
    input_file = Path("/does/not/exist.json")
    with pytest.raises(FileNotFoundError, match=f"Input file {input_file} does not exist!"):
        benchmark_from_file(input_file=input_file, runtime_offset_seconds=0)


@pytest.fixture
def benchmark_test_args():
    return BenchmarkJobArguments(
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
        allowed_domains_strict=False,
        starting_urls="https://www.example.com",
        handle_javascript=False,
        output_target="csv",
        runtime_offset_seconds=5,
        depth_limit=3,
        allow_paths=["/good-stuff"],
        deny_paths=["/deny-path1/", "/deny-path2/"],
        job_id=None,
    )


@pytest.fixture
def from_crawl_configs_test_args():
    crawl_config = CrawlConfig(
        name="test",
        allow_query_string=True,
        allowed_domains="example.com",
        allowed_domains_strict=False,
        starting_urls="https://www.example.com",
        handle_javascript=False,
        output_target="csv",
        depth_limit=3,
        allow_paths=["/good-stuff"],
        deny_paths=["/deny-path1/", "/deny-path2/"],
        schedule="* * * * *",
        sitemap_schedule=None,
        sitemap_urls=None,
        sitemap_domains="example.com",
    )
    return BenchmarkJobArguments.from_crawl_config(runtime_offset_seconds=5, crawl_config=crawl_config)


@pytest.mark.parametrize("benchmark_job_args", ["benchmark_test_args", "from_crawl_configs_test_args"])
def test_benchmark_job_arguments(request, benchmark_job_args):

    assert asdict(request.getfixturevalue(benchmark_job_args)) == {
        "name": "test",
        "allow_query_string": True,
        "allowed_domains": "example.com",
        "allowed_domains_strict": False,
        "starting_urls": "https://www.example.com",
        "handle_javascript": False,
        "output_target": "csv",
        "runtime_offset_seconds": 5,
        "depth_limit": 3,
        "allow_paths": ["/good-stuff"],
        "deny_paths": ["/deny-path1/", "/deny-path2/"],
        "job_id": None,
    }
