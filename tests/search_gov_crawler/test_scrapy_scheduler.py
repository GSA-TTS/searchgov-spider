from pathlib import Path

import pytest
from apscheduler.triggers.cron import CronTrigger

from search_gov_crawler.scheduling.jobstores import SpiderRedisJobStore
from search_gov_crawler.scrapy_scheduler import (
    init_scheduler,
    keep_scheduler_alive,
    run_scrapy_crawl,
    start_scrapy_scheduler,
    start_scrapy_scheduler_from_db,
    transform_crawl_configs,
    wait_for_next_interval,
)


@pytest.fixture
def mock_jobstore(mocker):
    jobstore = mocker.MagicMock(spec=SpiderRedisJobStore)
    jobstore.get_due_jobs = mocker.MagicMock(return_value=[])
    return jobstore


@pytest.mark.parametrize(
    ("test_kwargs", "expected"),
    [({"interval": 0}, True), ({"interval": 0, "keep_running": False}, False)],
)
def test_wait_for_next_interval(caplog, test_kwargs, expected):
    with caplog.at_level("DEBUG"):
        result = wait_for_next_interval(**test_kwargs)

    assert result is expected
    assert f"Woke up after sleeping for {test_kwargs['interval']} seconds" in caplog.messages


def test_keep_scheduler_alive(mocker):
    mock_sleep = mocker.patch("time.sleep")
    mock_sleep.side_effect = KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        keep_scheduler_alive()


def test_transform_crawl_configs(crawl_configs_from_test_file):
    transformed_crawl_configs = transform_crawl_configs(crawl_configs_from_test_file)

    # CronTrigger class does not implement __eq__
    schedule_triggers = []
    sitemap_schedule_triggers = []
    for site in transformed_crawl_configs:
        spider_name = site["kwargs"]["spider"]
        if str(spider_name).startswith("domain"):
            schedule_triggers.append(str(site.pop("trigger")))
        elif spider_name == ("sitemap_spider"):
            sitemap_schedule_triggers.append(str(site.pop("trigger")))

    for trigger in schedule_triggers:
        assert trigger == str(
            CronTrigger(
                month="*",
                day="*",
                day_of_week="*",
                hour="*",
                minute="0,15,30,45",
                timezone="UTC",
            ),
        )
    for trigger in sitemap_schedule_triggers:
        assert trigger == str(
            CronTrigger(
                month="*",
                day="*",
                day_of_week="wed",
                hour="*",
                minute="12",
                timezone="UTC",
            ),
        )

    assert transformed_crawl_configs == [
        {
            "func": run_scrapy_crawl,
            "id": "quotes-1",
            "name": "Quotes 1",
            "kwargs": {
                "spider": "domain_spider",
                "allow_query_string": False,
                "allowed_domains": "quotes.toscrape.com",
                "allowed_domains_strict": False,
                "start_urls": "https://quotes.toscrape.com/",
                "output_target": "csv",
                "depth_limit": 3,
                "allow_paths": [],
                "deny_paths": [],
                "started_by": "scheduled_spider - domain_spider",
            },
        },
        {
            "func": run_scrapy_crawl,
            "id": "quotes-2",
            "name": "Quotes 2",
            "kwargs": {
                "spider": "domain_spider_js",
                "allow_query_string": False,
                "allowed_domains": "quotes.toscrape.com",
                "allowed_domains_strict": False,
                "start_urls": "https://quotes.toscrape.com/js/",
                "output_target": "csv",
                "depth_limit": 3,
                "allow_paths": ["quotes.toscrape.com/js"],
                "deny_paths": [],
                "started_by": "scheduled_spider - domain_spider_js",
            },
        },
        {
            "func": run_scrapy_crawl,
            "id": "quotes-3",
            "name": "Quotes 3",
            "kwargs": {
                "spider": "domain_spider_js",
                "allow_query_string": False,
                "allowed_domains": "quotes.toscrape.com",
                "allowed_domains_strict": False,
                "start_urls": "https://quotes.toscrape.com/js-delayed/",
                "output_target": "csv",
                "depth_limit": 3,
                "allow_paths": ["quotes.toscrape.com/js-delayed"],
                "deny_paths": ["/author/", "/tag/"],
                "started_by": "scheduled_spider - domain_spider_js",
            },
        },
        {
            "func": run_scrapy_crawl,
            "id": "quotes-4",
            "name": "Quotes 4",
            "kwargs": {
                "spider": "domain_spider",
                "allow_query_string": False,
                "allowed_domains": "quotes.toscrape.com",
                "allowed_domains_strict": False,
                "start_urls": "https://quotes.toscrape.com/tag/love/",
                "output_target": "csv",
                "depth_limit": 3,
                "allow_paths": ["quotes.toscrape.com/tag"],
                "deny_paths": ["/author/"],
                "started_by": "scheduled_spider - domain_spider",
            },
        },
        {
            "func": run_scrapy_crawl,
            "id": "toscrape",
            "name": "ToScrape",
            "kwargs": {
                "spider": "domain_spider",
                "allow_query_string": False,
                "allowed_domains": "toscrape.com",
                "allowed_domains_strict": True,
                "start_urls": "https://toscrape.com/",
                "output_target": "csv",
                "depth_limit": 3,
                "allow_paths": [],
                "deny_paths": [],
                "started_by": "scheduled_spider - domain_spider",
            },
        },
        {
            "func": run_scrapy_crawl,
            "id": "toscrape",
            "name": "ToScrape",
            "kwargs": {
                "spider": "sitemap_spider",
                "output_target": "csv",
                "handle_javascript": False,
                "sitemap_domains": "quotes.toscrape.com",
                "sitemap_urls": [],
                "started_by": "scheduled_spider - sitemap_spider",
            },
        },
    ]


@pytest.mark.parametrize(("scrapy_max_workers", "expected_val"), [("100", 100), (None, 5)])
def test_init_scheduler(caplog, mocker, monkeypatch, scrapy_max_workers, expected_val, mock_jobstore):
    if scrapy_max_workers:
        monkeypatch.setenv("SPIDER_SCRAPY_MAX_WORKERS", scrapy_max_workers)
    else:
        monkeypatch.delenv("SPIDER_SCRAPY_MAX_WORKERS", raising=False)

    mocker.patch("os.cpu_count", return_value=10)
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderRedisJobStore", return_value=mock_jobstore)

    with caplog.at_level("INFO"):
        scheduler = init_scheduler()

    # ensure config does not change without a failure here
    assert scheduler._job_defaults == {
        "misfire_grace_time": None,
        "coalesce": True,
        "max_instances": 1,
    }
    assert list(scheduler._jobstores.keys()) == ["redis"]
    assert f"Max workers for schedule set to {expected_val}" in caplog.messages


def test_start_scrapy_scheduler_bad_input_file():
    with pytest.raises(ValueError, match=r"Cannot start scheduler! Input file invalid_file.json does not exist."):
        start_scrapy_scheduler(input_file=Path("invalid_file.json"))


def test_start_scrapy_scheduler(caplog, mocker, crawl_sites_test_file, mock_jobstore):
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderBackgroundScheduler.resume", return_value=True)
    mocker.patch("search_gov_crawler.scrapy_scheduler.keep_scheduler_alive", return_value=True)
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderRedisJobStore", return_value=mock_jobstore)

    with caplog.at_level("INFO"):
        start_scrapy_scheduler(input_file=crawl_sites_test_file)

        messages = [f'Added job "Quotes {job_num}" to job store "redis"' for job_num in range(1, 5)]
        assert all(message in caplog.messages for message in messages)


def test_start_scrapy_scheduler_from_db_bad_initialization(caplog, mocker, monkeypatch):
    monkeypatch.setenv("SPIDER_CRAWL_CONFIGS_CHECK_INTERVAL", "0")

    mocker.patch(
        "search_gov_crawler.scrapy_scheduler.CrawlConfigs.from_database",
        side_effect=[ValueError("Sorry database is down!")],
    )
    mocker.patch("search_gov_crawler.scrapy_scheduler.wait_for_next_interval", return_value=False)
    with caplog.at_level("ERROR"):
        start_scrapy_scheduler_from_db()

    assert "Error initializing scheduler!" in caplog.messages


def test_start_scrapy_scheduler_from_db(mocker, caplog, monkeypatch, crawl_configs_from_test_file, mock_jobstore):
    monkeypatch.setenv("SPIDER_CRAWL_CONFIGS_CHECK_INTERVAL", "0")
    mocker.patch(
        "search_gov_crawler.scrapy_scheduler.CrawlConfigs.from_database",
        side_effect=[crawl_configs_from_test_file, crawl_configs_from_test_file, ValueError("DB down!")],
    )
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderBackgroundScheduler.resume", return_value=True)
    mocker.patch("search_gov_crawler.scrapy_scheduler.wait_for_next_interval", side_effect=[True, True, False])
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderRedisJobStore", return_value=mock_jobstore)

    with caplog.at_level("INFO"):
        start_scrapy_scheduler_from_db()

        messages = [f'Added job "Quotes {job_num}" to job store "redis"' for job_num in range(1, 5)]
        messages.append("Error updating scheduler!")

        assert all(message in caplog.messages for message in messages)


def test_start_scrapy_scheduler_from_db_no_jobs_scheduled(
    caplog,
    mocker,
    monkeypatch,
    mock_jobstore,
    crawl_configs_from_test_file_nothing_scheduled,
):

    monkeypatch.setenv("SPIDER_CRAWL_CONFIGS_CHECK_INTERVAL", "0")
    mocker.patch(
        "search_gov_crawler.scrapy_scheduler.CrawlConfigs.from_database",
        return_value=crawl_configs_from_test_file_nothing_scheduled,
    )
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderBackgroundScheduler.resume", return_value=True)
    mocker.patch("search_gov_crawler.scrapy_scheduler.wait_for_next_interval", return_value=False)
    mocker.patch("search_gov_crawler.scrapy_scheduler.SpiderRedisJobStore", return_value=mock_jobstore)

    with caplog.at_level("ERROR"):
        start_scrapy_scheduler_from_db()

    assert "No crawl configs with a schedule found in database! No jobs scheduled." in caplog.messages
