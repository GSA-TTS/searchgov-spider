"""
Allow benchmarking and testing of spider.  Run this script in one of two ways:
- For a single non-js domain:
  - Run `python benchmark.py -d example.com -u 'https://www.example.com'`

- For multiple domains, specify a json file as input:
  - Run `python benchmark.py -f ./example_input_file.json
  - Input file should be a json array of objects in the same format as our crawl-sites-sample.json file:
    [
      {
        "name": "Example",
        "allowed_domains": "example.com",
        "allow_query_string": false,
        "handle_javascript": false,
        "schedule": null,
        "output_target": "csv",
        "starting_urls": "https://www.example.com",
        "depth_limit: 3
      }
    ]
  - Values in schedule are ignored for benchmark runs.

- Run `python benchmark.py -h` or review code below for more details on arguments
"""

import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from pythonjsonlogger.json import JsonFormatter

from search_gov_crawler.run.crawl import run_scrapy_crawl
from search_gov_crawler.search_gov_app.crawl_config import CrawlConfig, CrawlConfigs
from search_gov_crawler.search_gov_spiders.extensions.json_logging import LOG_FMT
from search_gov_crawler.search_gov_spiders.helpers.domain_spider import ALLOWED_CONTENT_TYPE_OUTPUT_MAP
from search_gov_crawler.search_gov_spiders.spiders import SpiderStartedBy

load_dotenv()

logging.basicConfig(level=os.environ.get("SCRAPY_LOG_LEVEL", "INFO"))
logging.getLogger().handlers[0].setFormatter(JsonFormatter(fmt=LOG_FMT))

log = logging.getLogger("search_gov_crawler.benchmark")


@dataclass
class BenchmarkJobArguments:
    """Defines arguments for creating a benchmark scheduled job"""

    name: str
    allow_query_string: bool
    allowed_domains: str
    allowed_domains_strict: bool
    starting_urls: str
    handle_javascript: bool
    output_target: str
    runtime_offset_seconds: int
    depth_limit: int
    allow_paths: list
    deny_paths: list
    sitemap_urls: list
    sitemap_domains: str
    job_id: str | None = None

    @classmethod
    def from_crawl_config(cls, runtime_offset_seconds: int, crawl_config: CrawlConfig):
        """Classmethod to create BenchmarkJobArguments class from crawl configs"""
        return cls(
            name=crawl_config.name,
            allow_query_string=crawl_config.allow_query_string,
            allowed_domains=crawl_config.allowed_domains,
            allowed_domains_strict=crawl_config.allowed_domains_strict,
            starting_urls=crawl_config.starting_urls,
            handle_javascript=crawl_config.handle_javascript,
            output_target=crawl_config.output_target,
            runtime_offset_seconds=runtime_offset_seconds,
            depth_limit=crawl_config.depth_limit,
            allow_paths=crawl_config.allow_paths or [],
            deny_paths=crawl_config.deny_paths or [],
            sitemap_urls=crawl_config.sitemap_urls or [],
            sitemap_domains=crawl_config.sitemap_domains,
            job_id=None,
        )


def init_scheduler() -> BackgroundScheduler:
    """
    Create and return instance of scheduler.  Set `max_workers`, i.e. the maximum number of spider
    processes this scheduler will spawn at one time to either the value of an environment variable
    or the default value from pythons concurrent.futures ThreadPoolExecutor.
    """

    # Initalize scheduler - 'min(32, (os.cpu_count() or 1) + 4)' is default from concurrent.futures
    # but set to default of 5 to ensure consistent numbers between environments and for schedule
    max_workers = int(os.environ.get("SPIDER_SCRAPY_MAX_WORKERS", "5"))
    log.info("Max workers for schedule set to %s", max_workers)

    return BackgroundScheduler(
        jobstores={"memory": MemoryJobStore()},
        executors={"default": ThreadPoolExecutor(max_workers)},
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None},
        timezone="UTC",
    )


def create_apscheduler_job(spider: str, benchmark_job_args: BenchmarkJobArguments) -> dict:
    """Creates job record in format needed by apscheduler"""

    spider_name = f"{spider}_js" if spider.startswith("domain") and benchmark_job_args.handle_javascript else spider
    job_name = f"benchmark - {benchmark_job_args.name} - {spider_name}"

    if spider_name.startswith("domain"):
        spider_kwargs = {
            "spider": "domain_spider" if not benchmark_job_args.handle_javascript else "domain_spider_js",
            "allow_query_string": benchmark_job_args.allow_query_string,
            "allowed_domains": benchmark_job_args.allowed_domains,
            "allowed_domains_strict": benchmark_job_args.allowed_domains_strict,
            "start_urls": benchmark_job_args.starting_urls,
            "output_target": benchmark_job_args.output_target,
            "depth_limit": benchmark_job_args.depth_limit,
            "allow_paths": benchmark_job_args.allow_paths or [],
            "deny_paths": benchmark_job_args.deny_paths or [],
            "started_by": SpiderStartedBy.MANUAL.with_spider_name(name=spider_name),
        }
    else:
        spider_kwargs = {
            "spider": spider_name,
            "output_target": benchmark_job_args.output_target,
            "sitemap_domains": benchmark_job_args.sitemap_domains,
            "sitemap_urls": benchmark_job_args.sitemap_urls or [],
            "handle_javascript": benchmark_job_args.handle_javascript,
            "started_by": SpiderStartedBy.MANUAL.with_spider_name(name=spider_name),
        }

    return {
        "func": run_scrapy_crawl,
        "id": benchmark_job_args.job_id or job_name,
        "name": job_name,
        "next_run_time": datetime.now(tz=UTC) + timedelta(seconds=benchmark_job_args.runtime_offset_seconds),
        "kwargs": spider_kwargs,
    }


def benchmark_from_file(input_file: Path, spider: str, runtime_offset_seconds: int):
    """
    Run a benchmark process using the specified spider process based input from a file.

    The maximum number of jobs allowed to run at once is set by the scheduler but here we control
    how jobs not yet running behave.  The `max_instance` arg ensures only a single job with a given
    id can run at one time. The `misfire_grace_time` and `coalesce` args, ensure that jobs are
    automatically run as soon as possible even if they have missed their scheduled time because of
    other constraints, such as too many other concurrent jobs, and that if they have missed multiple
    runs, they are only run once.
    """

    if not input_file.exists():
        msg = f"Input file {input_file} does not exist!"
        raise FileNotFoundError(msg)

    msg = "Starting benchmark from file! input_file=%s spider=%s runtime_offset_seconds=%s"
    log.info(msg, input_file.name, spider, runtime_offset_seconds)
    crawl_configs = CrawlConfigs.from_file(file=input_file)

    scheduler = init_scheduler()
    for crawl_config in crawl_configs:
        from_file_job_args = BenchmarkJobArguments.from_crawl_config(
            runtime_offset_seconds=runtime_offset_seconds, crawl_config=crawl_config
        )
        apscheduler_job = create_apscheduler_job(spider=spider, benchmark_job_args=from_file_job_args)
        scheduler.add_job(**apscheduler_job, jobstore="memory")

    if len(scheduler.get_jobs()):
        scheduler.start()
        time.sleep(runtime_offset_seconds + 2)
        scheduler.shutdown()  # this will wait until all jobs are finished
    else:
        log.info("No jobs present in %s for spider %s Stopping benchmark process.", input_file, spider)


def benchmark_from_args(  # noqa: PLR0913,PLR0917
    spider: str,
    allow_query_string: bool,  # noqa: FBT001
    allowed_domains: str,
    allowed_domains_strict: bool,  # noqa: FBT001
    starting_urls: str,
    handle_javascript: bool,  # noqa: FBT001
    output_target: str,
    runtime_offset_seconds: int,
    depth_limit: int,
    allow_paths: str,
    deny_paths: str,
    sitemap_domains: str,
    sitemap_urls: str,
):
    """Run an individual benchmarking job based on args"""

    msg = "Starting benchmark for %s spider from args!"
    if spider.startswith("domain"):
        msg += (
            "allow_query_string=%s allowed_domains=%s allowed_domains_strict=%s starting_urls=%s "
            "handle_javascript=%s output_target=%s runtime_offset_seconds=%s "
            "depth_limit=%s allow_paths=%s deny_paths=%s"
        )
        log_fields = (
            allow_query_string,
            allowed_domains,
            allowed_domains_strict,
            starting_urls,
            handle_javascript,
            output_target,
            runtime_offset_seconds,
            depth_limit,
            allow_paths,
            deny_paths,
        )

    elif spider == "sitemap_spider":
        msg += "sitemap_domains=%s sitemap_urls=%s output_target=%s handle_javascript=%s"
        log_fields = (sitemap_domains, sitemap_urls, output_target, handle_javascript)

    log.info(msg, spider, *log_fields)

    from_args_job_args = BenchmarkJobArguments(
        name="benchmark",
        allow_query_string=allow_query_string,
        allowed_domains=allowed_domains,
        allowed_domains_strict=allowed_domains_strict,
        starting_urls=starting_urls,
        handle_javascript=handle_javascript,
        output_target=output_target,
        runtime_offset_seconds=runtime_offset_seconds,
        depth_limit=depth_limit,
        allow_paths=allow_paths.split(","),
        deny_paths=deny_paths.split(","),
        sitemap_domains=sitemap_domains,
        sitemap_urls=sitemap_urls.split(","),
        job_id=None,
    )

    scheduler = init_scheduler()
    apscheduler_job = create_apscheduler_job(spider="", benchmark_job_args=from_args_job_args)
    scheduler.add_job(**apscheduler_job, jobstore="memory")
    scheduler.start()
    time.sleep(runtime_offset_seconds + 2)
    scheduler.shutdown()  # wait until all jobs are finished


def parse_benchmark_args(cli_args: list[str]) -> argparse.Namespace:
    """Parse incoming CLI args and return args back to main"""

    input_file_arg = all(arg not in cli_args for arg in ["-f", "--input_file"])

    parser = argparse.ArgumentParser(description="Run a scrapy schedule or benchmark based on input.")
    parser.add_argument(
        "spider_name",
        type=str,
        choices=("domain_spider", "sitemap_spider"),
        help="Name of the spider to use for this run",
    )
    parser.add_argument(
        "-f",
        "--input_file",
        type=str,
        help="Path to file containing list of domains to schedule",
    )
    parser.add_argument(
        "-d",
        "--allowed_domains",
        type=str,
        help="domains allowed to crawl",
        required=not input_file_arg,
    )
    parser.add_argument(
        "-ds",
        "--allowed_domains_strict",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Flag to enable strict domain following",
    )
    parser.add_argument(
        "-u",
        "--starting_urls",
        type=str,
        help="url used to start crawl",
        required=not input_file_arg,
    )
    parser.add_argument(
        "-o",
        "--output_target",
        type=str,
        help="Point the output of the crawls to a backend",
        default="opensearch",
        choices=list(ALLOWED_CONTENT_TYPE_OUTPUT_MAP.keys()),
    )
    parser.add_argument(
        "-js",
        "--handle_js",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Flag to enable javascript",
    )
    parser.add_argument(
        "-qs",
        "--allow_query_string",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Flag to enable capturing URLs with query strings",
    )
    parser.add_argument(
        "-t",
        "--runtime_offset",
        type=int,
        default=5,
        help="Number of seconds to offset job start",
    )
    parser.add_argument(
        "-l",
        "--depth_limit",
        type=int,
        default=3,
        help="How far down should spider crawl",
        choices=range(1, 250),
    )
    parser.add_argument(
        "-dp",
        "--deny_paths",
        type=str,
        default="",
        help="Comma separated list of paths to deny",
    )
    parser.add_argument(
        "-ap",
        "--allow_paths",
        type=str,
        default="",
        help="Comma separated list of paths to allow",
    )
    parser.add_argument(
        "-sd",
        "--sitemap_domains",
        type=str,
        help="sitemap domains to use to search for sitemaps (required for sitemap spider",
    )
    parser.add_argument(
        "-su",
        "--sitemap_urls",
        type=str,
        help="Sitemap URLs to use as input",
    )
    args = parser.parse_args()

    if args.action == "deploy" and args.env is None:
        parser.error("--env is required when action is 'deploy'")

    return args


if __name__ == "__main__":
    args = parse_benchmark_args(cli_args=sys.argv)

    if not args.input_file:
        benchmark_args = {
            "allow_query_string": args.allow_query_string,
            "allowed_domains": args.allowed_domains,
            "allowed_domains_strict": args.allowed_domains_strict,
            "starting_urls": args.starting_urls,
            "handle_javascript": args.handle_js,
            "output_target": args.output_target,
            "runtime_offset_seconds": args.runtime_offset,
            "depth_limit": args.depth_limit,
            "allow_paths": args.allow_paths,
            "deny_paths": args.deny_paths,
            "sitemap_domains": args.sitemap_domains,
            "sitemap_url": args.sitemap_urls,
        }
        benchmark_from_args(spider=args.spider_name, **benchmark_args)
    else:
        benchmark_from_file(
            spider=args.spider_name, input_file=Path(args.input_file), runtime_offset_seconds=args.runtime_offset
        )
