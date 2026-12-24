import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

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
        "id": f"benchmark - {test_args.name} - {spider_arg}",
        "name": f"benchmark - {test_args.name} - {spider_arg}",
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
            "started_by": f"manual_run - {spider_arg}",
        },
    }


@pytest.fixture
def mocks_for_benchmark(mocker):
    mock_scheduler = mocker.MagicMock()
    mock_scheduler.add_job.return_value = True
    mock_scheduler.get_jobs.return_value = ["job1", "job2"]
    mock_scheduler.start.return_value = True
    mock_scheduler.shutdown.return_value = True

    mocker.patch("search_gov_crawler.benchmark.init_scheduler", return_value=mock_scheduler)

    mock_client = mocker.MagicMock(spec=OpenSearch)
    mock_client.indices = mocker.MagicMock()
    mock_client.indices.exists = mocker.MagicMock()
    mock_client.indices.create = mocker.MagicMock()
    mocker.patch("search_gov_crawler.indexing.opensearch.SearchGovOpensearch.client", return_value=mock_client)

    mocker.patch("time.sleep", return_value=True)


@pytest.mark.usefixtures("mocks_for_benchmark")
def test_benchmark_from_args(caplog):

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
        "sitemap_domains": "unit-test.example.com",
        "sitemap_urls": "https://unit-test.example.com/sitemap.xml",
    }
    with caplog.at_level("INFO"):
        benchmark_from_args(spider="domain_spider", **test_args)

    expected_log_msg = (
        "Starting benchmark for domain_spider from args! allow_query_string=True "
        "allowed_domains=unit-test.example.com allowed_domains_strict=False "
        "starting_urls=https://unit-test.example.com handle_javascript=False "
        "output_target=csv runtime_offset_seconds=0 depth_limit=3 allow_paths=/good-stuff-here "
        "deny_paths=/deny-path1/,/deny-path2/"
    )
    assert expected_log_msg in caplog.messages


@pytest.mark.usefixtures("mocks_for_benchmark")
def test_benchmark_from_file(caplog, crawl_sites_test_file):

    with caplog.at_level("INFO"):
        benchmark_from_file(input_file=crawl_sites_test_file, spider="domain_spider", runtime_offset_seconds=0)

    assert (
        "Starting benchmark for domain_spider from file! input_file=crawl-sites-test.json runtime_offset_seconds=0"
        in caplog.messages
    )


@pytest.mark.usefixtures("mocks_for_benchmark")
def test_benchmark_from_file_nothing_scheduled(mocker, caplog, crawl_sites_test_file):
    mock_scheduler = mocker.MagicMock()
    mock_scheduler.add_job.return_value = True
    mock_scheduler.get_jobs.return_value = []
    mocker.patch("search_gov_crawler.benchmark.init_scheduler", return_value=mock_scheduler)

    with caplog.at_level("INFO"):
        benchmark_from_file(input_file=crawl_sites_test_file, spider="domain_spider", runtime_offset_seconds=0)

    assert (
        "No jobs present in crawl-sites-test.json for spider domain_spider Stopping benchmark process."
        in caplog.messages
    )


def test_benchmark_from_file_missing_file():
    input_file = Path("/does/not/exist.json")
    with pytest.raises(FileNotFoundError, match=f"Input file {input_file} does not exist!"):
        benchmark_from_file(input_file=input_file, spider="domain_spider", runtime_offset_seconds=0)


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
        sitemap_domains="example.com",
        sitemap_urls=["https://www.example.com/sitemap.xml"],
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
        sitemap_schedule="* * * * MON",
        sitemap_urls=["https://www.example.com/sitemap.xml"],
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
        "sitemap_domains": "example.com",
        "sitemap_urls": ["https://www.example.com/sitemap.xml"],
        "job_id": None,
    }
