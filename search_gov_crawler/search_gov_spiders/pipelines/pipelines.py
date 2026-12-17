"""Define your item pipelines here
Don't forget to add your pipeline to the ITEM_PIPELINES setting
See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html
"""

import contextlib
import os
from pathlib import Path
from typing import Self

from scrapy.crawler import Crawler
from scrapy.exceptions import DropItem

from search_gov_crawler.indexing.helpers import update_dap_visits_to_document
from search_gov_crawler.indexing.opensearch import SearchGovOpensearch
from search_gov_crawler.indexing.transform import convert_html, convert_pdf, convert_txt
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem


class SearchGovSpidersPipeline:
    """Pipeline that processes items output from searchgov spiders."""

    MAX_OUTPUT_FILE_SIZE = 100 * 1024  # 100KB in bytes
    PIPELINE_PID = os.getpid()

    def __init__(self, *, crawler: Crawler) -> None:
        self.file_number = 1
        self.output_path = Path(__file__).parent.parent.parent / "output"
        self._opensearch = None
        self.crawler = crawler
        self.spider_logger = crawler.spider.logger

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> Self:
        """Supports initialization with Crawler to access spider data."""
        return cls(crawler=crawler)

    @staticmethod
    def _safe_del(item: SearchGovSpidersItem, *keys: str):
        """
        This method prevents any exception errors if item does not have the key or is null.
        This is just in case, since the item should always have the keys we delete
        """

        with contextlib.suppress(Exception):
            for key in keys:
                del item[key]

    def process_item(self, item: SearchGovSpidersItem) -> SearchGovSpidersItem:
        """Handle each item by routing to the correct method for the specified target."""

        url = item.get("url", None)
        output_target = item.get("output_target", None)

        if output_target not in ("opensearch", "csv"):
            msg = f"Not a valid output_target: {output_target}"
            raise DropItem(msg)

        if not url:
            msg = "Missing URL in item"
            raise DropItem(msg)

        if output_target == "opensearch":
            self._process_opensearch_item(item)
        else:  # csv
            self._process_file_item(url)

        self._safe_del(item, "output_target", "response_bytes", "response_language", "content_type")

        return item

    @property
    def opensearch(self) -> SearchGovOpensearch:
        """Lazily initialize the OpenSearch client when first accessed."""

        if not self._opensearch:
            self._opensearch = SearchGovOpensearch(
                searchgov_settings=self.crawler.spider.searchgov_settings,
                logger=self.spider_logger,
            )
        return self._opensearch

    def _process_opensearch_item(self, item: SearchGovSpidersItem) -> None:
        doc = {}

        if not item.get("response_bytes"):
            err = f"Missing 'response_bytes' for item: {item}"
            self.spider_logger.error(err)
            raise DropItem(err)

        try:
            match item.get("content_type", None):
                case "text/html":
                    doc = convert_html(item=item)
                case "text/plain":
                    doc = convert_txt(item=item)
                case "application/pdf":
                    doc = convert_pdf(item=item)
                case _:
                    self.spider_logger.warning("Unsupported content type for item %s", item)
        except Exception:
            self.spider_logger.exception("Failed to convert item %s", item)

        if not doc:
            self.spider_logger.warning("No document generated for item %s", item)
            return

        try:
            doc = update_dap_visits_to_document(doc, self.crawler.spider)
        except Exception:
            self.spider_logger.exception("Failed to update DAP visits for document %s", doc[id])
            # still continue to include the doc without DAP data

        try:
            self.opensearch.add_to_batch(doc=doc)
        except Exception as exc:
            msg = "Failed to add item to Opensearch batch"
            self.spider_logger.exception(msg)
            raise DropItem(msg) from exc

    def _process_file_item(self, url: str) -> None:
        """Write URL to file and rotate the file if size exceeds the limit."""

        self.output_path.mkdir(parents=True, exist_ok=True)
        output_file = Path(self.output_path / f"all-links-p{self.PIPELINE_PID}-{self.file_number:03}.csv")
        with output_file.open("a", encoding="utf-8") as f:
            f.write(f"{url}\n")
            f.flush()

        if self._file_size(output_file) >= self.MAX_OUTPUT_FILE_SIZE:
            # increase file_number to rotate output_file
            self.file_number += 1

    @staticmethod
    def _file_size(output_file: Path) -> int:
        """Get the current file size."""
        return output_file.stat().st_size

    def close_spider(self) -> None:
        """Finalize operations: Send contents of last batch to opensearch"""
        try:
            if self._opensearch:
                self.opensearch.batch_upload()
        except Exception:
            msg = "Failed to upload Opensearch batch"
            self.spider_logger.exception(msg)


class DeDeuplicatorPipeline:
    """Class for pipeline that removes duplicate items"""

    def __init__(self, *, crawler: Crawler) -> None:
        self.urls_seen = set()
        self.crawler = crawler

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> Self:
        """Supports initialization with Crawler to access spider data."""
        return cls(crawler=crawler)

    def process_item(self, item):
        """
        If item has already been seen, drop it otherwise add to
        """
        if item["url"] in self.urls_seen:
            msg = "Item already seen!"
            raise DropItem(msg)

        self.urls_seen.add(item["url"])
        return item
