import hashlib
import json
import re
from pathlib import Path
from typing import Any

from playwright.async_api import Request as PlaywrightRequest
from scrapy.http import Request as ScrapyRequest
from scrapy.http.response import Response
from scrapy.settings import BaseSettings
from scrapy_playwright.page import PageMethod

from search_gov_crawler.dap.datastore import get_avg_daily_visits_by_domain
from search_gov_crawler.dap.transform import normalize_domain_for_dap_lookup
from search_gov_crawler.scheduling.redis import init_redis_client
from search_gov_crawler.search_gov_spiders.helpers.common import OptionalStrOrSequence, split_optional_str_or_sequence
from search_gov_crawler.search_gov_spiders.spiders import SearchGovDomainSpider

# fmt: off
FILTER_EXTENSIONS = [
    # archives
    "7z", "7zip", "bz2", "rar", "tar", "tar.gz", "xz", "zip", "gz", "tgz", "sfx",
    # images
    "mng", "pct", "bmp", "gif", "jpg", "jpeg", "png", "pst", "psp", "image",
    "tif", "tiff", "ai", "drw", "dxf", "eps", "ps", "svg", "cdr", "ico",
    # audio
    "mp3", "wma", "ogg", "wav", "ra", "aac", "mid", "au", "aiff", "media",
    # video
    "3gp", "asf", "asx", "avi", "mov", "mp4", "mpg", "qt", "rm", "swf",
    "wmv", "m4a", "m4v", "flv", "webm", "vtt", "xhr",
    # office suites
    "ppt", "pptx", "pps", "odt", "ods", "odg", "odp", "odc", "odb", "odf",
    # executables / binaries / protocols
    "exe", "bin", "dmg", "iso", "apk", "msi", "dll", "deb", "rpm", "eventsource",
    "fetch", "websocket",
    # non-processed text
    "json", "md", "rtf", "csv", "yaml", "yml", "tsv", "log", "geojson", "manifest",
    "dtd", "ini", "toml",
    # code
    "c", "class", "cpp", "cs", "db", "dbf", "err", "h", "java", "font",
    "hdf", "lock", "md5", "pl", "py", "rev", "style", "sh", "swift", "vb",
    "css",  "rss",  "js", "xml", "stylesheet",
    # drawing
    "gxf", "spx", "sxd", "sxi", "sxm",
    # mapping
    "atx", "cpg", "e00", "gdbindexes", "gdbtable", "gdbtablx", "gdb", "gpkg",
    "kmz", "mxd", "sbx", "sbn", "shp", "shx", "tfw", "las", "laz",
    # math
    "cdf", "nb", "ps", "m", "tex",
    # other
    "ibooks", "ics", "nc", "nc4", "prj", "freelist", "met", "nit", "qix", "sgy",
    "segy", "pro",
]
# fmt: on

ALLOWED_CONTENT_TYPE = [
    "text/html",
    "text/plain",
    "application/msword",
    "application/pdf",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
]


OPENSEARCH_ALLOWED_CONTENT_TYPE = [
    "text/html",
    "text/plain",
    "application/pdf",
]

ALLOWED_CONTENT_TYPE_OUTPUT_MAP = {
    "csv": ALLOWED_CONTENT_TYPE,
    "opensearch": OPENSEARCH_ALLOWED_CONTENT_TYPE,
}

LINK_DENY_REGEX_STR: set[str] = set()  # place global deny regex strings here
LINK_TAGS = ("a", "area", "va-link")  # specified to account for custom link tags


def set_link_extractor_deny(deny_paths: str | None) -> set[str]:
    """Set the deny rules for the domain spiders to follow, union the global set with the input"""

    return LINK_DENY_REGEX_STR | set(deny_paths.split(",") if deny_paths else [])


def split_allowed_domains(allowed_domains: str) -> list[str]:
    """Remove path information from comma-seperated list of domains"""
    host_only_domains = []

    all_domains = allowed_domains.split(",")
    for domain in all_domains:
        if (slash_idx := domain.find("/")) > 0:
            host_only_domains.append(domain[:slash_idx])
        else:
            host_only_domains.append(domain)

    return host_only_domains


def get_response_header(response: Response, header_name: str, *, use_request: bool = False) -> str | None:
    """Check response or response's request for header value and return if found"""

    headers_location = (response.request.headers if response.request else {}) if use_request else response.headers

    header_value = headers_location.get(header_name)
    if not header_value:
        header_value = headers_location.get(header_name.lower())

    return header_value.decode() if header_value else None


def get_simple_content_type(response: Response, output_target: str) -> str | None:
    r"""Returns simple content time like: \"text/html\""""
    content_type = get_response_header(response=response, header_name="Content-Type")
    if not content_type:
        return None

    for type_regex in ALLOWED_CONTENT_TYPE_OUTPUT_MAP[output_target]:
        if re.search(type_regex, content_type):
            return type_regex

    return None


def get_download_milliseconds(response: Response) -> int | None:
    """
    Retrieve download latency from responce meta and convert to closest millisecond
    """
    download_latency = response.meta.get("download_latency")
    return round(download_latency * 1000) if download_latency else None


def get_crawl_sites(crawl_file_path: str | None = None) -> list[dict]:
    """Read in list of crawl sites from json file"""
    if not crawl_file_path:
        crawl_file = Path(__file__).parent.parent.parent / "domains" / "crawl-sites-production.json"
    else:
        crawl_file = Path(crawl_file_path)

    return json.loads(crawl_file.resolve().read_text(encoding="utf-8"))


def default_starting_urls(*, handle_javascript: bool) -> list[str]:
    """Created default list of starting urls filtered by ability to handle javascript"""

    crawl_sites_records = get_crawl_sites()
    return [
        record["starting_urls"] for record in crawl_sites_records if record["handle_javascript"] is handle_javascript
    ]


def default_allowed_domains(*, handle_javascript: bool, remove_paths: bool = True) -> list[str]:
    """Created default list of domains filtered by ability to handle javascript"""

    allowed_domains = []

    crawl_sites_records = get_crawl_sites()
    for record in crawl_sites_records:
        if record["handle_javascript"] is handle_javascript:
            domains = record["allowed_domains"]
            if remove_paths:
                allowed_domains.extend(split_allowed_domains(domains))
            else:
                allowed_domains.extend(domains.split(","))

    return allowed_domains


def validate_spider_arguments(
    allowed_domains: OptionalStrOrSequence,
    start_urls: OptionalStrOrSequence,
    sitemap_url: OptionalStrOrSequence,
    output_target: str,
) -> None:
    """Common logic used to validate spider arguements and raise errors"""

    url_fields = (field for field in (allowed_domains, start_urls, sitemap_url) if field)

    for url_field in url_fields:
        field_values = split_optional_str_or_sequence(url_field)
        for field_value in field_values:
            if len(str(field_value)) < 2 or "." not in str(field_value):  # noqa: PLR2004
                msg = f"Invalid argument! '{url_field}' must be a valid list of URLs or domain names."
                raise ValueError(msg)

    if output_target not in ALLOWED_CONTENT_TYPE_OUTPUT_MAP:
        msg = (
            "Invalid arguments: output_target must be one of the following: "
            f"{list(ALLOWED_CONTENT_TYPE_OUTPUT_MAP.keys())}"
        )
        raise ValueError(msg)


def get_response_language_code(response: Response) -> str | None:
    """
    Retrieves the two-letter language code from Content-Language header of a response.

    Args:
        response (Response): Scrapy's response object

    Returns:
        str: The two-letter language code, or None if not found or invalid.
    """
    content_language = get_response_header(response=response, header_name="Content-Language")
    return content_language[:2] if content_language else None


def generate_spider_id_from_args(*args) -> str:
    """
    Use arguments from spider to generate an ID value that can be used to identify it.
    Chose shake_256 for its short hexdigest output.
    """
    if not args:
        msg = "One or more arguments must be passed to generate a spider_id."
        raise ValueError(msg)

    spider_id_input = "".join(str(arg) for arg in args)
    return hashlib.shake_256(spider_id_input.encode()).hexdigest(5)


def force_bool(value: Any) -> bool:
    """
    Converts a string to a boolean value.  Helps with parsing command line arguments.

    Args:
        value (Any): The value to convert.

    Returns:
        bool: True if the string repr is "true", False otherwise.
    """

    return str(value).lower() == "true"


def get_domain_visits(spider: SearchGovDomainSpider, domain_attr: str = "allowed_domains") -> dict:
    """
    For all spider domains, query redis and aggregate results for later use.  Allow modification of
    spider domain attribute for ease of reuse.
    Normalize domains by lowercasing and removing "www." prefix to match how they are stored in redis.
    """

    domain_visits = {}
    redis = init_redis_client(db=2)

    for domain in getattr(spider, domain_attr):
        if normalized_domain := normalize_domain_for_dap_lookup(domain):
            domain_visits.update(get_avg_daily_visits_by_domain(redis=redis, domain=normalized_domain, days_back=7))

    spider.logger.info("Retrieved %d DAP daily visit domain records for spider", len(domain_visits))
    return domain_visits


def should_abort_playwright_request(request: PlaywrightRequest):
    """Helper function to tell playwright if it should process requests based on resource type"""

    return request.resource_type in FILTER_EXTENSIONS


def configure_playwright_request(request: ScrapyRequest, settings: BaseSettings) -> None:
    """Enable Playwright and configure the JavaScript render wait for a request."""

    request.meta["playwright"] = True
    request.meta["playwright_page_methods"] = [
        PageMethod("wait_for_timeout", settings.getint("JS_RENDER_WAIT_MILLISECONDS")),
    ]
