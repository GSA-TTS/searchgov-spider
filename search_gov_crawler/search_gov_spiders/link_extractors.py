from copy import deepcopy

from scrapy.linkextractors import LinkExtractor
from scrapy.selector import Selector

from search_gov_crawler.search_gov_spiders.helpers.domain_spider import is_bare_relative_href


class SearchGovLinkExtractor(LinkExtractor):
    """LinkExtractor that excludes bare relative hrefs without file extensions."""

    def _extract_links(self, selector, response_url, response_encoding, base_url=None):
        selector = Selector(root=deepcopy(selector.root), type=selector.type)
        for element, attribute, href in self.link_extractor._iter_links(selector.root):  # noqa: SLF001
            if attribute.lower() == "href" and is_bare_relative_href(href):
                del element.attrib[attribute]

        return super()._extract_links(selector, response_url, response_encoding, base_url)
