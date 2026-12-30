"""Define here the models for your spider middleware

See documentation in:
https://docs.scrapy.org/en/latest/topics/spider-middleware.html
"""

import re
from collections.abc import Iterator
from typing import Any, Self
from urllib.parse import ParseResult, urlparse

from scrapy import signals
from scrapy.crawler import Crawler
from scrapy.downloadermiddlewares.offsite import OffsiteMiddleware
from scrapy.exceptions import IgnoreRequest
from scrapy.http import Request, Response
from scrapy.spidermiddlewares.base import BaseSpiderMiddleware
from scrapy.spiders import Spider

from search_gov_crawler.search_gov_spiders.helpers.domain_spider import configure_playwright_request
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem


class SearchgovMiddlewareBase(BaseSpiderMiddleware):
    """Base middleware class that spider middlewares extend"""

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> Self:
        """This method is used by Scrapy to create your spiders."""
        s = cls(crawler)
        s.crawler.signals.connect(s.spider_opened, signal=signals.spider_opened)
        return s

    def spider_opened(self, spider: Spider):
        """Placeholder method in Middleware.  Called when spider starts. Override in subclass if needed."""


class SearchGovSpidersSpiderMiddleware(SearchgovMiddlewareBase):
    """
    Custom search gov spider middleare.  Not all methods need to be defined. If a method is not defined,
    scrapy acts as if the spider middleware does not modify the passed objects.
    """

    def _unset_dont_filter(self, url: str | None) -> bool:
        """Private helper function to indicate reasons why we would unset a don't filter attr"""

        return bool(
            url in self.crawler.spider.start_urls and getattr(self.crawler.spider, "allowed_domains_strict", False)
        )

    def _filter_url_query_string(self, url: str | None) -> bool:
        """Private helper function to filter urls by existence of query string (if applicable)"""

        if getattr(self.crawler.spider, "allow_query_string", False):
            return False

        if urlparse(url).query:
            msg = f"Filtering URL with query string: {url}"
            self.crawler.spider.logger.debug(msg)
            return True

        return False

    def _remove_url_jsession_id(self, url: ParseResult) -> str:
        """Private helper function to filter urls by existence of JSESSIONID (if applicable)"""

        if "jsessionid" in url.params.lower():
            url = url._replace(params="")

        return url.geturl()

    def _remove_port_from_url(self, url: ParseResult) -> str:
        """Private helper function to remove port from url"""
        url_without_port = url._replace(netloc=url.hostname)
        return url_without_port.geturl()

    def process_spider_input(self, response: Response) -> None:  # noqa: ARG002
        """
        Called for each response that goes through the spider middleware and into the spider.

        Should return None or raise an exception.
        """
        return

    def process_spider_output(self, response: Response, result: Iterator[Any]):  # noqa: ARG002
        """Called with the results returned from the Spider, after it has processed the response.

        Must return an iterable of Request, or item objects.
        """
        yield from result

    def process_spider_exception(self, response: Response, exception) -> None:
        """Called when a spider or process_spider_input() method
        (from other spider middleware) raises an exception.

        Should return either None or an iterable of Request or item objects.
        """
        if response.request.meta.get("is_start_request", False):
            self.crawler.spider.logger.error(
                "Error occured while accessing start url: %s: response: %s",
                response.request.url,
                response,
                exc_info=exception,
            )

    def get_processed_request(self, request: Request, response: Response | None) -> Request | None:  # noqa: ARG002
        """Return a processed request from the spider output.

        This method is called with a single request from the start seeds or the
        spider output. It should return the same or a different request, or
        ``None`` to ignore it.

        :param request: the input request
        :type request: :class:`~scrapy.Request` object

        :param response: the response being processed
        :type response: :class:`~scrapy.http.Response` object or ``None`` for
            start seeds

        :return: the processed request or ``None``

        Pass the request through custom rules that change the filtering behavior or the request object
        """
        if request.dont_filter:
            if self._unset_dont_filter(url=request.url):
                request.dont_filter = False
            return request

        if self._filter_url_query_string(url=request.url):
            return None

        parsed_url = urlparse(request.url)
        if "jsessionid" in parsed_url.geturl().lower():
            request = request.replace(url=self._remove_url_jsession_id(url=parsed_url))

        if parsed_url.port:
            request = request.replace(url=self._remove_port_from_url(url=parsed_url))

        return request

    def get_processed_item(self, item: SearchGovSpidersItem, response: Response | None) -> Any:
        """Return a processed item from the spider output.

        This method is called with a single item from the start seeds or the
        spider output. It should return the same or a different item, or
        ``None`` to ignore it.

        :param item: the input item
        :type item: item object

        :param response: the response being processed
        :type response: :class:`~scrapy.http.Response` object or ``None`` for
            start seeds

        :return: the processed item or ``None``

        Here we also have to check for URLs with query strings because the spider middleware
        can return both items and requests.
        """
        if response and response.request.dont_filter:
            return item

        item_url = item.get("url", "")
        if self._filter_url_query_string(url=item_url):
            return None

        parsed_url = urlparse(item["url"])
        if "jsessionid" in parsed_url.geturl().lower():
            item["url"] = self._remove_url_jsession_id(url=parsed_url)

        if parsed_url.port:
            item["url"] = self._remove_port_from_url(url=parsed_url)

        return item


class SearchGovSpidersDownloaderMiddleware:
    """
    Custom search gov spider downloader middleare.  Placeholder for now.
    See https://docs.scrapy.org/en/latest/topics/downloader-middleware.html#downloader-middleware for
    usage instructions.

    Not all methods need to be defined. If a method is not defined, scrapy acts as if the downloader
    middleware does not modify the passed objects.
    """

    @staticmethod
    def _has_repeating_path_segments(path: str) -> bool:
        """Return whether path segments contain a repeated consecutive sequence."""
        segments = [segment for segment in path.split("/") if segment]

        for start in range(len(segments)):
            for width in range(1, (len(segments) - start) // 2 + 1):
                first = segments[start : start + width]
                second = segments[start + width : start + 2 * width]
                if first == second and not (
                    width == 1 and len(first[0]) == 2 and first[0].isdigit()  # noqa: PLR2004
                ):
                    return True

        return False

    def process_request(self, request: Request) -> None:
        """
        Called for each request that goes through the downloader middleware.  Ignore
        requests whose paths contain repeating consecutive directory segments.

        Must either:
          - return None: continue processing this request
          - or return a Response object
          - or return a Request object
          - or raise IgnoreRequest: process_exception() methods of installed
            downloader middleware will be called
        """
        if self._has_repeating_path_segments(urlparse(request.url).path):
            msg = f"URL contains repeating path segments: {request.url}"
            raise IgnoreRequest(msg)

    def process_response(self, request: Request, response: Response) -> Response:  # noqa: ARG002
        """
        Called with the response returned from the downloader.

        Must either;
          - return a Response object
          - return a Request object
          - or raise IgnoreRequest
        """
        return response

    def process_exception(self, request: Request, exception):  # noqa: ARG002
        """
        Called when a download handler or a process_request() (from other downloader middleware)
        raises an exception.

        Must either:
          - return None: continue processing this exception
          - return a Response object: stops process_exception() chain
          - return a Request object: stops process_exception() chain
        """
        return


class SearchGovSpidersOffsiteMiddleware(OffsiteMiddleware):
    """
    Extend OffsiteMiddleware to enable strict offsite behavior and to raise errors
    when a start url cannot be accessed.
    """

    def get_host_regex(self, spider: Spider):
        """Overrriden method to enforce strict limits on allowed_domains"""

        regex = super().get_host_regex(spider)
        if not getattr(spider, "allowed_domains_strict", False):
            return regex

        # Remove optional .* (any subdomains) from regex
        # Assumes superclass sets regex = rf"^(.*\.)?({'|'.join(domains)})$"
        regex = regex.pattern.replace(r"(.*\.)?", "", 1)
        return re.compile(regex)

    def process_request(self, request: Request) -> None:
        """
        If the superclass process_request() raises an IgnoreRequest and the request is
        from one of the starting urls, log the error, otherwise raise as usual
        """
        try:
            super().process_request(request)
        except IgnoreRequest:
            if request.url in self.crawler.spider.start_urls:
                self.crawler.spider.logger.exception(
                    "IgnoreRequest raised for starting URL due to Offsite request: %s, allowed_domains: %s",
                    request.url,
                    self.crawler.spider.allowed_domains,
                )
            raise


class FreshnessSpiderDownloaderMiddleware(BaseSpiderMiddleware):
    """
    Downloader middleware for freshness spider.  Handle exceptions and errors for HEAD requests to URLs,
    creating items for each so that the results of freshness checks can be loaded into opensearch.
    """

    def process_exception(self, request: Request, exception) -> Response:
        """
        Called when a download handler or a process_request() (from other downloader middleware)
        raises an exception.  If there is an exception here, create a response with the exception information
        so it can be handled by process_response and loaded into opensearch.
        """
        self.crawler.spider.logger.error("Error occured while accessing URL: %s: %s", request.url, str(exception))
        response = Response(
            url=request.url,
            status=0,
            request=request,
        )
        response.meta["exception"] = exception
        return response


class SearchGovSitemapRequestMiddleware(BaseSpiderMiddleware):
    """
    Use this to set meta values for sitemap spider until scrapy is upgraded to
    version 2.20 when we can use the `sitemap_request` function.
    """

    def process_request(self, request: Request) -> None:
        """Set meta to enable javascript"""
        spider = self.crawler.spider
        is_sitemap_request = getattr(request.callback, "__name__", None) == "_parse_sitemap"
        if spider.handle_javascript and not is_sitemap_request:
            # Keep sitemap XML raw; Chromium turns it into XML-viewer HTML.
            configure_playwright_request(request, self.crawler.settings)
        """Set request metadata for sitemap downloads and optional javascript rendering."""
        # SitemapSpider marks requests that fetch sitemap documents with its parser
        # callback. Apply larger size and timeout limits to those only; requests for
        # pages listed inside a sitemap keep the common download settings.
        if getattr(request.callback, "__name__", None) == "_parse_sitemap":
            request.meta["download_maxsize"] = self.crawler.settings["SITEMAP_DOWNLOAD_MAXSIZE"]
            request.meta["download_timeout"] = self.crawler.settings["SITEMAP_DOWNLOAD_TIMEOUT"]

        if self.crawler.spider.handle_javascript:
            request.meta["playwright"] = True
