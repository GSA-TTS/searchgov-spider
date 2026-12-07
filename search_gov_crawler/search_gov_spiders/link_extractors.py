import re
from copy import deepcopy
from urllib.parse import urlparse

from scrapy.linkextractors import LinkExtractor
from scrapy.selector import Selector


def is_bare_relative_href(href: str) -> bool:
    """Return whether an href is a relative path with no file extension."""
    href = href.strip()
    parsed_href = urlparse(href)

    if href.startswith("/") or parsed_href.scheme or parsed_href.netloc:
        return False

    final_segment = parsed_href.path.rsplit("/", 1)[-1]
    return re.search(r"\.[^./]+$", final_segment) is None


class SearchGovLinkExtractor(LinkExtractor):
    """LinkExtractor that excludes bare relative hrefs without file extensions."""

    def _extract_links(self, selector, response_url, response_encoding, base_url=None):
        selector = Selector(root=deepcopy(selector.root), type=selector.type)
        for element, attribute, href in self.link_extractor._iter_links(selector.root):  # noqa: SLF001
            if attribute.lower() == "href" and is_bare_relative_href(href):
                del element.attrib[attribute]

        return super()._extract_links(selector, response_url, response_encoding, base_url)
