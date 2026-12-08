from collections.abc import Iterable
from typing import Any
from urllib.parse import urljoin, urlparse

from scrapy import Request
from scrapy.crawler import Crawler
from scrapy.http import Response
from scrapy.linkextractors import LinkExtractor
from scrapy.settings import BaseSettings
from scrapy.spiders import SitemapSpider
from scrapy.utils.url import url_has_any_extension

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.config.settings import SearchgovSettings
from search_gov_crawler.search_gov_spiders.helpers.common import (
    OptionalStrOrSequence,
    StrOrSequence,
    split_optional_str_or_sequence,
)
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem
from search_gov_crawler.search_gov_spiders.spiders import SITEMAP_LOCATIONS, SpiderStartedBy


class SearchgovSitemapSpider(SitemapSpider):
    """Sitemap Spider Used for Searchgov"""

    name: str = "sitemap_spider"

    def __init__(
        self,
        *args,
        allow_query_string: bool = False,
        allowed_domains: StrOrSequence,
        allowed_domains_strict: bool = False,
        allow_paths: OptionalStrOrSequence = None,
        start_urls: OptionalStrOrSequence = None,
        output_target: str = "opensearch",
        deny_paths: OptionalStrOrSequence = None,
        sitemap_urls: OptionalStrOrSequence = None,
        started_by: str = SpiderStartedBy.MANUAL.value,
        handle_javascript: bool = False,
        **kwargs,
    ):
        # set sitemap_follow and sitemap_rules before calling super().__init__
        super().__init__(*args, **kwargs)

        self.link_extrator = LinkExtractor(
            allow=split_optional_str_or_sequence(input_argument=allow_paths),
            deny=(
                *helpers.LINK_DENY_REGEX_STR,
                *split_optional_str_or_sequence(input_argument=deny_paths),
            ),
            deny_extensions=helpers.FILTER_EXTENSIONS,
        )
        self.allow_query_string = helpers.force_bool(allow_query_string)
        self.allowed_domains = list(split_optional_str_or_sequence(allowed_domains))
        self.allowed_domains_strict = helpers.force_bool(allowed_domains_strict)
        self.output_target = output_target
        self.sitemap_urls = self.generate_sitemap_urls(sitemap_urls, start_urls)
        self.handle_javascript = helpers.force_bool(handle_javascript)
        self.started_by = started_by

        # store input args as private attributes for use in logging
        self._allow_paths = allow_paths
        self._deny_paths = deny_paths

        # gather domain visits for domain and subdomains
        self.domain_visits = helpers.get_domain_visits(self)

        # create unique id to help with job state queues and elsewhere
        self.spider_id = helpers.generate_spider_id_from_args(
            self.name,
            self.allowed_domains,
            self.sitemap_urls,
        )
        self.searchgov_settings = SearchgovSettings()

    def generate_sitemap_urls(self, sitemap_urls: OptionalStrOrSequence, start_urls: OptionalStrOrSequence) -> tuple:
        """Combine input sitemap urls with other common locations"""
        sitemaps = set()
        sitemaps.update(split_optional_str_or_sequence(sitemap_urls))

        for start_url in split_optional_str_or_sequence(start_urls):
            parsed_start_url = urlparse(start_url)
            sitemaps.add(urljoin(f"{parsed_start_url.scheme}://{parsed_start_url.netloc}", "robots.txt"))
            sitemaps.update(urljoin(start_url, sitemap_location) for sitemap_location in SITEMAP_LOCATIONS)

        return tuple(sitemaps)

    def sitemap_filter(self, entries: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
        """
        Apply filtering rules on entries gathered from sitemaps.  Use the link extractor to
        more closely mimic scrapy behavior even though we are not extracting links.
        """

        for entry in entries:
            loc = entry["loc"]

            if self.link_extrator.allow_res and not any(r.search(loc) for r in self.link_extrator.allow_res):
                continue

            if self.link_extrator.deny_res and any(r.search(loc) for r in self.link_extrator.deny_res):
                continue

            if self.link_extrator.deny_extensions and url_has_any_extension(
                urlparse(loc), self.link_extrator.deny_extensions
            ):
                continue

            yield entry

    def parse(self, response: Response, /, *args, **kwargs):
        """Convert URLs retrieved from sitemaps into items and pass to pipeline"""

        if content_type := helpers.get_simple_content_type(response=response, output_target=self.output_target):
            yield SearchGovSpidersItem(
                content_type=content_type,
                creator=self.started_by,
                crawl_depth=1,
                download_milliseconds=helpers.get_download_milliseconds(response=response),
                output_target=self.output_target,
                response_bytes=response.body,
                response_language=helpers.get_response_language_code(response=response),
                source_url=response.request.meta.get("source_url") if response.request else None,
                url=response.url,
            )

    def update_request_meta(self, request: Request, response: Response):
        """Add the source url to the request meta field for inclusion in the item"""
        if self.handle_javascript:
            request.meta["playwright"] = True

        if response.request:
            request.meta["source_url"] = response.request.url

        return request

    @classmethod
    def from_crawler(cls, crawler: Crawler, *args, **kwargs) -> "SearchgovSitemapSpider":
        """Check the input args and update spider settings to enable javascript crawls"""

        spider = super().from_crawler(crawler, *args, **kwargs)
        if spider.handle_javascript:
            spider.settings.set("PLAYWRIGHT_ABORT_REQUEST", helpers.should_abort_playwright_request, priority="spider")
            spider.settings.set("PLAYWRIGHT_BROWSER_TYPE", "chromium", priority="spider")
            spider.settings.set("PLAYWRIGHT_LAUNCH_OPTIONS", {"headless": True}, priority="spider")
            spider.settings.set(
                "DOWNLOAD_HANDLERS",
                {
                    "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
                    "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
                },
                priority="spider",
            )
        return spider

    @classmethod
    def update_settings(cls, settings: BaseSettings) -> None:
        """
        Apply project-wide common settings as well as custom settings at the spider priority level
        for just this spider.
        """
        super().update_settings(settings)
        settings.setmodule(module="search_gov_crawler.search_gov_spiders.settings.sitemap_spider", priority="spider")
