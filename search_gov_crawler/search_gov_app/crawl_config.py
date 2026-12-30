import json
import logging
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Self

from apscheduler.triggers.cron import CronTrigger

from search_gov_crawler.search_gov_app.database import get_database_connection, select_active_crawl_configs
from search_gov_crawler.search_gov_spiders.helpers.domain_spider import ALLOWED_CONTENT_TYPE_OUTPUT_MAP

log = logging.getLogger(__name__)


class CrawlConfigValidationError(Exception):
    """Custom exception for crawl config validation errors."""


class CrawlConfigsValidationError(Exception):
    """Custom exception for crawl configs validation errors."""


@dataclass
class CrawlConfig:
    """
    Represents a single crawl config record.  All fields required except schedule and depth_limit.
    In normal operations, When schedule is blank, a job will not be scheduled.  When running
    a benchmark, schedule is ignored.
    """

    name: str
    allow_query_string: bool
    allowed_domains: str
    allowed_domains_strict: bool
    handle_javascript: bool
    starting_urls: str
    output_target: str
    depth_limit: int
    sitemap_domains: str
    job_id: str | None = field(default=None, init=False)
    allow_paths: list | None = None
    deny_paths: list | None = None
    schedule: str | None = None
    sitemap_schedule: str | None = None
    sitemap_urls: list | None = None

    def __post_init__(self):
        """Populate id field and perform validation"""
        self._validate_required_fields()
        self._validate_types()
        self._validate_fields()
        self.job_id = self.name.lower().replace(" ", "-").replace("---", "-")

    def _validate_types(self) -> None:
        """Check field types against class definition to ensure compatability"""

        for cls_field in fields(self):
            value = getattr(self, cls_field.name)
            if hasattr(cls_field.type, "__args__"):
                # for optional fields
                valid_types = cls_field.type.__args__
                if value is None and type(None) in valid_types:
                    continue

                for valid_type in (vt for vt in valid_types if vt is not type(None)):
                    if not isinstance(value, valid_type):
                        msg = (
                            f"Invalid type! Field {cls_field.name} with value "
                            f"{getattr(self, cls_field.name)} must be one of "
                            f"types {[vt.__name__ for vt in valid_types]}"
                        )
                        raise CrawlConfigValidationError(msg)
            elif not isinstance(value, cls_field.type):
                msg = (
                    f"Invalid type! Field {cls_field.name} with value"
                    f" {getattr(self, cls_field.name)} must be type {cls_field.type}"
                )
                raise CrawlConfigValidationError(msg)

    @staticmethod
    def _domain_name_is_valid(domain_name: str) -> bool:
        minimum_domain_length = 4

        return bool(
            all(char.isalnum() or char in [".", "-"] for char in domain_name)
            and "." in domain_name
            and len(domain_name) >= minimum_domain_length
        )

    @staticmethod
    def _starting_url_is_valid(starting_url: str) -> bool:
        minimum_starting_url_length = 12
        return bool(
            starting_url.startswith("https://")
            and "." in starting_url
            and len(starting_url) >= minimum_starting_url_length
        )

    def _validate_fields(self) -> None:  # noqa: C901
        """Validate Individual Fields"""

        # validate no duplicates in deny_paths or allow_paths
        for field_name, field_value in [(k, v) for k, v in asdict(self).items() if k in ("allow_paths", "deny_paths")]:
            if field_value is not None:
                unique_paths = set(field_value)
                if len(unique_paths) != len(field_value):
                    msg = f"Values in {field_name} must be unique! {self.name} has duplicates!"
                    raise CrawlConfigValidationError(msg)

        # validate output_target values
        if self.output_target not in ALLOWED_CONTENT_TYPE_OUTPUT_MAP:
            msg = (
                f"Invalid output_target value {self.output_target}! "
                f"Must be one of {list(ALLOWED_CONTENT_TYPE_OUTPUT_MAP.keys())}"
            )
            raise CrawlConfigValidationError(msg)

        # validate schedules
        for field_name in ("schedule", "sitemap_schedule"):
            if field_value := getattr(self, field_name):
                try:
                    CronTrigger.from_crontab(field_value)
                except ValueError as err:
                    msg = f"Invalid cron expression in {field_name} value: {field_value}"
                    raise CrawlConfigValidationError(msg) from err

        # validate schedules are not the same
        if self.schedule and self.sitemap_schedule and self.schedule == self.sitemap_schedule:
            msg = f"Values for schedule ({self.schedule}) and sitemap_schedule ({self.sitemap_schedule}) cannot match!"
            raise CrawlConfigValidationError(msg)

        # validate allowed_domains and sitemap_domains only contains letters and periods
        for field_name in ("allowed_domains", "sitemap_domains"):
            domains = getattr(self, field_name).split(",")
            for domain in domains:
                if not self._domain_name_is_valid(domain):
                    msg = f"Invalid {field_name} entry: {domain}. Not properly formatted!"
                    raise CrawlConfigValidationError(msg)

        if self.starting_urls:
            starting_urls = self.starting_urls.split(",")
            for starting_url in starting_urls:
                if not self._starting_url_is_valid(starting_url):
                    msg = f"Invalid starting_urls entry: {starting_url}. Not properly formatted!"
                    raise CrawlConfigValidationError(msg)

        if self.sitemap_urls:
            for sitemap_url in self.sitemap_urls:
                if not self._starting_url_is_valid(sitemap_url):
                    msg = f"Invalid sitemap_urls entry: {sitemap_url}. Not properly formatted!"
                    raise CrawlConfigValidationError(msg)

    def _validate_required_fields(self) -> None:
        """Ensure all required fields are present"""

        missing_field_names = []
        for cls_field in fields(self):
            if cls_field.name in {
                "schedule",
                "allow_paths",
                "deny_paths",
                "sitemap_urls",
                "job_id",
                "sitemap_schedule",
            }:
                pass
            elif getattr(self, cls_field.name) is None:
                missing_field_names.append(cls_field.name)

        if missing_field_names:
            msg = f"All CrawlConfig fields are required!  Add values for {','.join(missing_field_names)}"
            raise CrawlConfigValidationError(msg)

    def to_dict(self, *, exclude: tuple = ()) -> dict:
        """Helper method to return dataclass as dictionary.  Exclude fields listed in exclude arg."""
        crawl_config = asdict(self)
        for field_to_exclude in exclude:
            crawl_config.pop(field_to_exclude, None)

        return crawl_config


@dataclass
class CrawlConfigs:
    """Represents a list of crawl config records"""

    root: list[CrawlConfig]

    def __iter__(self):
        """Iterate directly from CrawlConfigs instance instead of calling root."""
        yield from self.root

    def __post_init__(self):
        """Perform validations on entire list"""
        unique_job_ids = set()
        unique_domains_by_target = set()
        unique_scheduled_sitemap_domains = set()

        for site in self:
            job_id = site.job_id
            if job_id in unique_job_ids:
                msg = f"Duplicate job_id found: {job_id} in site:\n{site}"
                raise CrawlConfigsValidationError(msg)

            unique_job_ids.add(job_id)

            if site.sitemap_schedule:
                sitemap_domains = site.sitemap_domains
                for sitemap_domain in sitemap_domains.split(","):
                    if sitemap_domain in unique_scheduled_sitemap_domains:
                        msg = f"Duplicate Scheduled Sitemap domain found: {sitemap_domain} in site:\n{site}"
                        raise CrawlConfigsValidationError(msg)

                    unique_scheduled_sitemap_domains.add(sitemap_domain)

            site_key = f"{site.output_target}::{site.allowed_domains}::{site.allow_paths}"
            if site_key in unique_domains_by_target:
                msg = (
                    "The combination of allowed_domains, allow_paths, and output_target must be unique in file. "
                    f"Duplicate site domain:\n{site}"
                )
                raise CrawlConfigsValidationError(msg)
            unique_domains_by_target.add(site_key)

    @classmethod
    def from_database(cls) -> Self:
        """Create CrawlConfigs instance from the searchgov database"""
        with get_database_connection() as connection:
            records = select_active_crawl_configs(connection)

        for record in records:
            record["allow_query_string"] = bool(record["allow_query_string"])
            record["handle_javascript"] = bool(record["handle_javascript"])
            record["output_target"] = (
                "opensearch" if record["output_target"] == "searchengine" else record["output_target"]
            )
            record["deny_paths"] = json.loads(record["deny_paths"]) if record["deny_paths"] else []
            record["sitemap_urls"] = json.loads(record["sitemap_urls"]) if record["sitemap_urls"] else []

            record["starting_urls"] = ",".join(json.loads(record["starting_urls"]) if record["starting_urls"] else [])
            record["allowed_domains"] = ",".join(
                json.loads(record["allowed_domains"]) if record["allowed_domains"] else [],
            )
            # these fields do not exist in the source table
            record["allow_paths"] = None
            record["allowed_domains_strict"] = False
            record["sitemap_domains"] = record["allowed_domains"]
            record["sitemap_schedule"] = None

        crawl_configs = []
        for record in records:
            try:
                crawl_config = CrawlConfig(**record)
                crawl_configs.append(crawl_config)
            except CrawlConfigValidationError:
                msg = f"Invalid CrawlConfig record with name: {record.get('name', 'missing')}.  Skipping creation."
                log.exception(msg)

        try:
            return cls(crawl_configs)
        except CrawlConfigsValidationError:
            msg = "Could not create CrawlConfigs instance due to errors! No scheduler jobs will be created."
            log.exception(msg)
            return cls([])

    @classmethod
    def from_file(cls, file: Path) -> Self:
        """Create CrawlConfigs instance from file path to json input file"""

        records = json.loads(file.read_text(encoding="UTF-8"))
        crawl_configs = [CrawlConfig(**record) for record in records]
        return cls(crawl_configs)

    def scheduled(self) -> Iterator[CrawlConfig]:
        """Yield only records that have a schedule"""
        yield from (crawl_config for crawl_config in self if crawl_config.schedule or crawl_config.sitemap_schedule)
