"""
Starts scrapy scheduler.  Takes job details from the crawl_configs table in the searchgov database.

Use the env var SPIDER_SCRAPY_MAX_WORKERS to control how many jobs can run at once.  If the max number of
jobs are running when other jobs are supposed to run, those jobs will queue until one or more of the running
jobs finishes.
"""

import logging
import os
import time
from pathlib import Path

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, EVENT_JOB_SUBMITTED
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv
from pythonjsonlogger.json import JsonFormatter

from search_gov_crawler.run.crawl import run_scrapy_crawl
from search_gov_crawler.scheduling.jobstores import SpiderRedisJobStore
from search_gov_crawler.scheduling.redis import get_redis_connection_args
from search_gov_crawler.scheduling.schedulers import SpiderBackgroundScheduler
from search_gov_crawler.search_gov_app.crawl_config import CrawlConfigs
from search_gov_crawler.search_gov_spiders.extensions.json_logging import LOG_FMT
from search_gov_crawler.search_gov_spiders.spiders import SpiderStartedBy

load_dotenv()

logging.basicConfig(level=os.environ.get("SCRAPY_LOG_LEVEL", "INFO"))
logging.getLogger().handlers[0].setFormatter(JsonFormatter(fmt=LOG_FMT))
log = logging.getLogger("search_gov_crawler.scrapy_scheduler")

CRAWL_CONFIGS_INTERVAL = int(os.environ.get("SPIDER_CRAWL_CONFIGS_CHECK_INTERVAL", "300"))  # in seconds
CRAWL_SITES_FILE = (
    Path(__file__).parent / "domains" / os.environ.get("SPIDER_CRAWL_SITES_FILE_NAME", "crawl-sites-production.json")
)


def transform_crawl_configs(crawl_configs: CrawlConfigs) -> list[dict]:
    """
    Transform crawl sites records into a format that can be used to create apscheduler jobs.  CrawlConfig
    entries can have a `schedule` or `sitemap_schedule` field which can indicate two distict jobs but start
    different spiders.
    """

    transformed_crawl_configs = []

    for crawl_config in crawl_configs.scheduled():
        if crawl_config.schedule:
            spider_name = "domain_spider" if not crawl_config.handle_javascript else "domain_spider_js"
            transformed_crawl_configs.append(
                {
                    "func": run_scrapy_crawl,
                    "id": crawl_config.job_id,
                    "name": crawl_config.name,
                    "trigger": CronTrigger.from_crontab(expr=crawl_config.schedule, timezone="UTC"),
                    "kwargs": {
                        "spider": spider_name,
                        "allow_query_string": crawl_config.allow_query_string,
                        "allowed_domains": crawl_config.allowed_domains,
                        "allowed_domains_strict": crawl_config.allowed_domains_strict,
                        "start_urls": crawl_config.starting_urls,
                        "output_target": crawl_config.output_target,
                        "depth_limit": crawl_config.depth_limit,
                        "allow_paths": crawl_config.allow_paths or [],
                        "deny_paths": crawl_config.deny_paths or [],
                        "started_by": SpiderStartedBy.SCHEDULED.with_spider_name(name=spider_name),
                    },
                },
            )
        if crawl_config.sitemap_schedule:
            spider_name = "sitemap_spider"
            transformed_crawl_configs.append(
                {
                    "func": run_scrapy_crawl,
                    "id": crawl_config.job_id,
                    "name": crawl_config.name,
                    "trigger": CronTrigger.from_crontab(expr=crawl_config.sitemap_schedule, timezone="UTC"),
                    "kwargs": {
                        "spider": spider_name,
                        "output_target": crawl_config.output_target,
                        "handle_javascript": crawl_config.handle_javascript,
                        "sitemap_domains": crawl_config.sitemap_domains,
                        "sitemap_urls": crawl_config.sitemap_urls or [],
                        "started_by": SpiderStartedBy.SCHEDULED.with_spider_name(name=spider_name),
                    },
                }
            )

    return transformed_crawl_configs


def init_scheduler() -> SpiderBackgroundScheduler:
    """
    Create and return instance of scheduler.  Set `max_workers`, i.e. the maximum number of spider
    processes this scheduler will spawn at one time to either the value of an environment variable
    or the default value from pythons concurrent.futures ThreadPoolExecutor.
    """

    # Initalize scheduler - 'min(32, (os.cpu_count() or 1) + 4)' is default from concurrent.futures
    # but set to default of 5 to ensure consistent numbers between environments and for schedule
    max_workers = int(os.environ.get("SPIDER_SCRAPY_MAX_WORKERS", "5"))
    log.info("Max workers for schedule set to %s", max_workers)

    redis_connection_kwargs = get_redis_connection_args()

    return SpiderBackgroundScheduler(
        jobstores={
            "redis": SpiderRedisJobStore(
                jobs_key="spider.schedule.jobs",
                run_times_key="spider.schedule.run_times",
                pending_jobs_key="spider.schedule.pending_jobs",
                **redis_connection_kwargs,
            ),
        },
        executors={"default": ThreadPoolExecutor(max_workers)},
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None},
        timezone="UTC",
    )


def keep_scheduler_alive() -> None:
    """
    Keeps the scheduler alive by sleeping in an infinite loop

    """
    while True:
        time.sleep(5)


def wait_for_next_interval(interval: int, *, keep_running: bool = True) -> bool:
    """
    Sleeps for the specified interval in seconds, then returns the keep_running value.

    """
    time.sleep(interval)
    log.debug("Woke up after sleeping for %s seconds", interval)
    return keep_running


def start_scrapy_scheduler_from_db():
    """
    Initializes schedule from database, schedules jobs and runs scheduler
    THIS IS FOR FUTURE USE - CURRENTLY NOT CALLED ANYWHERE
    """

    # Initialize Scheduler and add listeners
    scheduler = init_scheduler()
    scheduler.add_listener(scheduler.add_pending_job, EVENT_JOB_SUBMITTED)
    scheduler.add_listener(scheduler.remove_pending_job, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    scheduler.start(paused=True)

    try:
        # Load and transform crawl configs
        crawl_configs = CrawlConfigs.from_database()
        if not list(crawl_configs.scheduled()):
            msg = "No crawl configs with a schedule found in database! No jobs scheduled."
            log.error(msg)
        else:
            scheduler.remove_all_jobs(jobstore="redis", include_pending_jobs=False)
            crawl_jobs = transform_crawl_configs(crawl_configs)
            scheduler.add_jobs(jobs=crawl_jobs, jobstore="redis")

        # Set any pending jobs to run immediately and clear the pending jobs queue
        scheduler.trigger_pending_jobs()

        # Resume Scheduler and start infinite loop while checking for updates
        scheduler.resume()
    except Exception:
        log.exception("Error initializing scheduler!")

    while wait_for_next_interval(interval=CRAWL_CONFIGS_INTERVAL):
        try:
            # check for updates to crawl configs
            crawl_configs = CrawlConfigs.from_database()
            crawl_jobs = transform_crawl_configs(crawl_configs)

            # Remove jobs that no longer exist in the database
            crawl_job_ids = [crawl_job["id"] for crawl_job in crawl_jobs]
            job_ids_to_remove = [job.id for job in scheduler.get_jobs(jobstore="redis") if job.id not in crawl_job_ids]
            scheduler.remove_jobs(job_ids_to_remove, jobstore="redis")

            # Add new jobs and update existing jobs
            scheduler.add_jobs(crawl_jobs, jobstore="redis", update_existing=True)
        except Exception:
            log.exception("Error updating scheduler!")


def start_scrapy_scheduler(input_file: Path) -> None:
    """Initializes schedule from input file, schedules jobs and runs scheduler"""
    if not input_file.exists():
        msg = f"Cannot start scheduler! Input file {input_file} does not exist."
        raise ValueError(msg)

    # Load and transform crawl configs
    crawl_sites = CrawlConfigs.from_file(file=input_file)
    apscheduler_jobs = transform_crawl_configs(crawl_sites)

    # Initialize Scheduler and add listeners
    scheduler = init_scheduler()
    scheduler.add_listener(scheduler.add_pending_job, EVENT_JOB_SUBMITTED)
    scheduler.add_listener(scheduler.remove_pending_job, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    scheduler.start(paused=True)

    # Remove all jobs from scheduler, and add new version of jobs from config
    scheduler.remove_all_jobs(jobstore="redis", include_pending_jobs=False)
    for apscheduler_job in apscheduler_jobs:
        scheduler.add_job(**apscheduler_job, jobstore="redis")

    # Set any pending jobs to run immeidately and clear the pending jobs queue
    scheduler.trigger_pending_jobs()

    # Resume Scheduler and start infinite loop to keep the scheduler process open
    scheduler.resume()
    keep_scheduler_alive()


if __name__ == "__main__":
    start_scrapy_scheduler(input_file=CRAWL_SITES_FILE)
