from scrapy.http import HtmlResponse

import search_gov_crawler.search_gov_spiders.helpers.domain_spider as helpers
from search_gov_crawler.search_gov_spiders.link_extractors import SearchGovLinkExtractor


def test_search_gov_link_extractor_filters_only_bare_relative_hrefs():
    response = HtmlResponse(
        url="https://example.com/section/",
        body=(
            b'<a href="about">bare</a><a href="blog/post">nested bare</a>'
            b'<a href="/about">root relative</a><a href="about.html?ref=top#section">file</a>'
            b'<a href="https://other.example/path">absolute</a><a href="//cdn.example/path">protocol relative</a>'
            b'<va-link href="articles/how-to-configure-robots.txt">robots text file</va-link>'
        ),
        encoding="utf-8",
    )

    links = SearchGovLinkExtractor(tags=helpers.LINK_TAGS).extract_links(response)

    assert len(links) == 5
    assert {link.url for link in links} == {
        "https://example.com/about",
        "https://example.com/section/about.html?ref=top#section",
        "https://other.example/path",
        "https://cdn.example/path",
        "https://example.com/section/articles/how-to-configure-robots.txt",
    }
