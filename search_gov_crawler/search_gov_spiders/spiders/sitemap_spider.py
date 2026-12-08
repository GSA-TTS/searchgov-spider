from urllib.parse import urljoin, urlparse

from scrapy import Request
from scrapy.http import Response
from scrapy.settings import BaseSettings
from scrapy.spiders import SitemapSpider

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.search_gov_spiders.helpers.common import (
    OptionalStrOrSequence,
    StrOrSequence,
    split_optional_str_or_sequence,
)
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem
from search_gov_crawler.search_gov_spiders.spiders import SpiderStartedBy


class SearchgovSitemapSpider(SitemapSpider):
    """Sitemap Spider Used for Searchgov"""

    name: str = "sitemap"
    SITEMAP_LOCATIONS: tuple = (
        "sitemap.xml",
        "sitemap.xml.gz",
        "wp-sitemap.xml",
        "wp-sitemap.xml.gz",
        "page-sitemap.xml",
        "page-sitemap.xml.gz",
        "tag-sitemap.xml",
        "tag-sitemap.xml.gz",
        "category-sitemap.xml",
        "category-sitemap.xml.gz",
        "sitemap1.xml",
        "sitemap1.xml.gz",
        "post-sitemap.xml",
        "post-sitemap.xml.gz",
        "sitemapindex.xml",
        "sitemapindex.xml.gz",
        "sitemap_index.xml",
        "sitemap_index.xml.gz",
        "sitemap-index.xml",
        "sitemap-index.xml.gz",
        "sitemap/sitemap-index.xml",
        "sitemap/sitemap-index.xml.gz",
        "sitemap_news.xml",
        "sitemap_news.xml.gz",
        "sitemap-news.xml",
        "sitemap-news.xml.gz",
        "sitemap",
        "admin/config/search/xmlsitemap",
    )

    def __init__(
        self,
        *args,
        allowed_domains: StrOrSequence,
        start_urls: OptionalStrOrSequence = None,
        sitemap_urls: OptionalStrOrSequence = None,
        output_target: str = "opensearch",
        started_by: str = SpiderStartedBy.MANUAL.value,
        #    allow_query_string: bool = False, # noqa: ERA001
        #    allowed_domains_strict: bool = False,# noqa: ERA001
        #    allow_paths: OptionalStrOrSequence = None,# noqa: ERA001
        #    deny_paths: OptionalStrOrSequence = None,# noqa: ERA001
        **kwargs,
    ):
        # set sitemap_follow and sitemap_rules before calling super().__init__
        super().__init__(*args, **kwargs)

        self.allowed_domains = list(split_optional_str_or_sequence(allowed_domains))
        self.output_target = output_target
        self.started_by = started_by
        self.spider_id = helpers.generate_spider_id_from_args(self.name, self.sitemap_urls)
        self.sitemap_urls = self.generate_sitemap_urls(sitemap_urls, start_urls)
        self.domain_visits = helpers.get_domain_visits(self)

    def generate_sitemap_urls(self, sitemap_urls: OptionalStrOrSequence, start_urls: OptionalStrOrSequence) -> tuple:
        """Combine input sitemap urls with other common locations"""
        sitemaps = set()
        sitemaps.update(split_optional_str_or_sequence(sitemap_urls))

        for start_url in split_optional_str_or_sequence(start_urls):
            parsed_start_url = urlparse(start_url)
            sitemaps.add(urljoin(f"{parsed_start_url.scheme}://{parsed_start_url.netloc}", "robots.txt"))
            sitemaps.update(urljoin(start_url, sitemap_location) for sitemap_location in self.SITEMAP_LOCATIONS)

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
        if response.request:
            request.meta["source_url"] = response.request.url

        return request

    @classmethod
    def update_settings(cls, settings: BaseSettings) -> None:
        """
        Apply project-wider common settings as well as custom settings at the spider priority level
        for just this spider.
        """
        super().update_settings(settings)
        settings.setmodule(module="search_gov_crawler.search_gov_spiders.settings.domain_spider", priority="spider")
