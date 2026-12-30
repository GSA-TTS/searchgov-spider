# This package will contain the spiders of your Scrapy project
#
# Please refer to the documentation for information on how to create and manage
# your spiders.
from enum import StrEnum
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from .domain_spider import DomainSpider
    from .domain_spider_js import DomainSpiderJs
    from .sitemap_spider import SearchgovSitemapSpider

SearchGovDomainSpider = TypeVar("SearchGovDomainSpider", "DomainSpider", "DomainSpiderJs", "SearchgovSitemapSpider")


class SpiderStartedBy(StrEnum):
    """
    Represents the types of runs allowed when kicking off spiders.  Used for analytis and tracking.
    """

    MANUAL = "manual_run"
    SCHEDULED = "scheduled_spider"
    SITEMAP_DELTA = "sitemap_delta_spider"

    def with_spider_name(self, name: str) -> str:
        """Add spider name to the end of the enum value"""
        return f"{self.value} - {name}"


# used for the sitemap spider, moved here for readabiliy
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
