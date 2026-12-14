from urllib.parse import urljoin, urlparse, urlunparse

from scrapy import Request
from scrapy.crawler import Crawler
from scrapy.http import Response
from scrapy.settings import BaseSettings
from scrapy.spiders import SitemapSpider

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
    """
    Sitemap Spider Used for getting URLs from sitemaps.  Based on the `sitemap_domains` argument it will
    attempt to discover sitemaps from a list of common locations but also accepts one or more
    sitemap URLs that it will read from.  The goal of this spider is to grab all data within a sitemap
    regardless of things that filter URLs from other spiders such as the presence of query strings,
    being from another domain, etc...

    Playwright javascript handling is built in and can be enabled by setting the `handle_javascript` flag.

    To use the CLI for crawling a sitemap, follow the pattern below.  The desired domains and urls can
    be either single values or comma separated lists.

    `scrapy crawl domain_spider -a sitemap_domains=<desired_domains> -a sitemap_urls=<desired_urls>`

    Examples:
    Class Arguments
    - `sitemap_domains="test-1.example.com,test-2.example.com"`
    - `sitemap_urls="http://test-1.example.com/sitemap.xml,https://test-2.example.com/sitemap.xml"`
    - `output_target="csv"`

    - `sitemap_domains="test-3.example.com"`
    - `sitemap_urls="http://test-3.example.com/sitemap.xml"`
    - `output_target="opensearch"`

    CLI Usage
    - ```scrapy crawl sitemap_spider -a sitemap_domains=www.example.com```
    - ```scrapy crawl sitemap_spider \
             -a sitemap_domains=test-1.example.com,test-2.example.com \
             -a sitemap_urls=http://test-1.example.com/,https://test-2.example.com/ \
             -a output_target=csv```
    """

    name: str = "sitemap_spider"

    def __init__(
        self,
        *args,
        sitemap_domains: StrOrSequence,
        output_target: str = "opensearch",
        handle_javascript: bool = False,
        sitemap_urls: OptionalStrOrSequence = None,
        started_by: str = SpiderStartedBy.MANUAL.value,
        **kwargs,
    ):

        super().__init__(*args, **kwargs)
        self.sitemap_domains = list(split_optional_str_or_sequence(sitemap_domains))
        self.output_target = output_target
        self.sitemap_urls = self.generate_sitemap_urls(sitemap_urls, sitemap_domains)
        self.handle_javascript = helpers.force_bool(handle_javascript)
        self.started_by = started_by

        # gather domain visits for domain and subdomains
        self.domain_visits = helpers.get_domain_visits(self, domain_attr="sitemap_domains")

        # create unique id to help with job state queues and elsewhere
        self.spider_id = helpers.generate_spider_id_from_args(
            self.name,
            self.sitemap_domains,
            self.sitemap_urls,
        )
        self.searchgov_settings = SearchgovSettings()

    def generate_sitemap_urls(self, sitemap_urls: OptionalStrOrSequence, sitemap_domains: StrOrSequence) -> tuple:
        """Combine input sitemap urls with other common locations"""
        sitemaps = set()

        # add sitemap urls verbatim
        sitemaps.update(split_optional_str_or_sequence(sitemap_urls))

        for sitemap_domain in split_optional_str_or_sequence(sitemap_domains):
            homepage_url = urlunparse(urlparse(f"//{sitemap_domain}")._replace(scheme="https"))
            sitemaps.add(urljoin(homepage_url, "robots.txt"))
            sitemaps.update(urljoin(homepage_url, sitemap_location) for sitemap_location in SITEMAP_LOCATIONS)

        return tuple(sitemaps)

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
