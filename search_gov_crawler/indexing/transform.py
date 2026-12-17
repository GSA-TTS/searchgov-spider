import logging
from copy import deepcopy
from io import BytesIO

import trafilatura
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError
from trafilatura.settings import DEFAULT_CONFIG, Extractor

from search_gov_crawler.indexing import helpers
from search_gov_crawler.indexing.parse import convert_html_scrapy, get_pdf_links, get_pdf_meta, get_pdf_text
from search_gov_crawler.search_gov_spiders.helpers import content, encoding
from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem

log = logging.getLogger(__name__)

# Suppress overly verbose pypdf logging
logging.getLogger("pypdf._reader").setLevel(logging.ERROR)
logging.getLogger("pypdf._cmap").setLevel(logging.CRITICAL)


def get_trafilatura_configs() -> dict:
    """Build Trafilatura options and the XPath rule for excluding page chrome."""
    trafilatura_config = deepcopy(DEFAULT_CONFIG)
    # Date fields are read from HTML metadata below, so disable Trafilatura's extensive date search.
    trafilatura_config["DEFAULT"]["EXTENSIVE_DATE_SEARCH"] = "off"
    trafilatura_config["DEFAULT"]["MAX_TREE_SIZE"] = "50000"
    trafilatura_options = Extractor(
        config=trafilatura_config,
        output_format="txt",
        fast=True,
        comments=False,
        formatting=False,
        links=False,
        images=False,
        # Preserve table cell text; table delimiters are normalized after extraction.
        tables=True,
        tei_validation=False,
    )
    return {
        "options": trafilatura_options,
        # Sitewide USA banners are repeated page chrome, not article content.
        "prune_xpath": "//*[contains(@class, 'usa-banner')]",
    }


def set_metadata_fields(item: SearchGovSpidersItem) -> dict:
    """These fields are placeholders for fields populated at runtime"""
    return {
        "crawl_depth": item.get("crawl_depth", None),
        "creator": item.get("creator", None),
        "download_bytes": len(item.get("response_bytes", b"")),
        "download_milliseconds": item.get("download_milliseconds", None),
        "source_url": item.get("source_url", None),
    }


def _remove_markdown_table_pipes(text: str) -> str:
    """Keep table cell text while dropping Markdown table delimiters and separator rows."""
    lines = []
    for line in text.splitlines():
        stripped_line = line.strip()
        if not (stripped_line.startswith("|") and stripped_line.endswith("|")):
            lines.append(line)
            continue

        cells = stripped_line[1:-1].split("|")
        if all(cell.strip() and set(cell.strip()) <= {"-", ":"} and "-" in cell for cell in cells):
            continue

        lines.append(" ".join(cell.strip() for cell in cells))

    return "\n".join(lines)


def convert_html(item: SearchGovSpidersItem) -> dict:
    """Extracts and processes article content from HTML using Trafilatura with an XPath fallback."""
    html_content = encoding.decode_http_response(response_bytes=item.get("response_bytes", None))
    extracted_content = trafilatura.extract(
        html_content,
        url=item.get("url", None),
        **get_trafilatura_configs(),
    )
    if extracted_content:
        extracted_content = _remove_markdown_table_pipes(extracted_content)

    xpath_data = convert_html_scrapy(html_content=html_content, include_content=not extracted_content)
    main_content = extracted_content or xpath_data["content"]
    # Press releases use `###` to mark boilerplate; index only the content before it.
    main_content = main_content.split("###", maxsplit=1)[0].strip()

    if not main_content:
        return {}

    title = xpath_data["title"] or None
    description = xpath_data["description"] or xpath_data["summary"] or None
    tags = xpath_data["keywords"] or None

    time_now_str = helpers.current_utc_iso()
    path = item.get("url", None) or xpath_data["url"]

    basename, extension, _ = helpers.get_base_extension(item.get("url", None))
    sha_id = helpers.generate_url_sha256(path)

    language = xpath_data["language"] or item.get("response_language", None) or helpers.detect_lang(main_content)
    language = language[:2] if language else None
    valid_language = f"_{language}" if language in helpers.ALLOWED_LANGUAGE_CODE else ""

    # Only run summarize text if either tags or description is not populated
    if not (tags and description):
        summary, keywords = helpers.summarize_text(text=main_content, url=item.get("url", None), lang_code=language)
        tags = tags or keywords
        description = description or summary

    return {
        "audience": xpath_data["audience"],
        "changed": helpers.parse_dates_safely(xpath_data["changed"]),
        "click_count": None,
        "content_type": "article",
        "created_at": helpers.parse_dates_safely(xpath_data["created_at"]) or time_now_str,
        "created": None,
        "id": sha_id,
        "thumbnail_url": xpath_data["thumbnail_url"] or None,
        "language": language,
        "mime_type": "text/html",
        "path": path,
        "promote": None,
        "searchgov_custom1": None,
        "searchgov_custom2": None,
        "searchgov_custom3": None,
        "tags": tags,
        "updated_at": time_now_str,
        "updated": helpers.parse_dates_safely(xpath_data["created_at"]),
        f"title{valid_language}": title,
        f"description{valid_language}": content.sanitize_text(str(description)),
        f"content{valid_language}": content.sanitize_text(main_content),
        "basename": basename,
        "extension": extension or None,
        "url_path": helpers.get_url_path(item.get("url", None)),
        "domain_name": helpers.get_domain_name(item.get("url", None)),
        "dap_domain_visits_count": None,
        "metadata": set_metadata_fields(item),
    }


def add_title_and_filename(original_value: str, title: str, filename: str) -> str:
    """
    Adds PDF's title and file name to the provided value. Used mainly to improve index and relevance.

    Args:
        original_value: str The value to use to apply the change, eg "content"
        title: str The title to add to the original value
        filename: str the filename to add to the original value

    Returns:
        the new value
    """

    return f"{title} {filename} {original_value}"


def convert_pdf(item: SearchGovSpidersItem) -> dict:
    """Extracts and processes PDF content using pypdf."""
    log.debug("Processing PDF content from item %s", item)
    pdf_stream = BytesIO(item.get("response_bytes", None))
    try:
        reader = PdfReader(pdf_stream)
    except PdfReadError as err:
        log.warning("Could not download PDF file for item %s: %s", item, err)
        return {}

    try:
        meta_values = get_pdf_meta(reader)
        main_content, pages = get_pdf_text(reader)
    except FileNotDecryptedError as err:
        log.warning("Could not decrypt PDF file for item %s: %s", item, err)
        return {}

    time_now_str = helpers.current_utc_iso()
    basename, extension, filename = helpers.get_base_extension(item.get("url", None))

    title = meta_values.get("Title") or helpers.get_title_from_filename(filename)
    title_separated = meta_values.get("Title") or helpers.separate_filename(filename)
    main_content = main_content or title_separated
    language = meta_values.get("Lang") or item.get("response_language", None) or helpers.detect_lang(main_content)
    language = language[:2] if language else None

    description, keywords = helpers.summarize_text(text=main_content, url=item.get("url", None), lang_code=language)

    # name and populate language-aware fields
    valid_language = f"_{language}" if language in helpers.ALLOWED_LANGUAGE_CODE else ""
    title_key = f"title{valid_language}"

    content_key = f"content{valid_language}"
    content_value = add_title_and_filename(
        original_value=f"{content.sanitize_text(main_content)} {' '.join(get_pdf_links(pages))}",
        title=title_separated,
        filename=filename,
    )

    description_key = f"description{valid_language}"
    description_value = add_title_and_filename(
        original_value=str(content.sanitize_text(str(description))),
        title=title_separated,
        filename=filename,
    )

    return {
        "audience": None,
        "changed": helpers.parse_dates_safely(meta_values.get("ModDate"), meta_values.get("SourceModified")),
        "click_count": None,
        "content_type": None,
        "created_at": helpers.parse_dates_safely(meta_values.get("CreationDate")) or time_now_str,
        "created": None,
        "id": helpers.generate_url_sha256(item.get("url", None)),
        "thumbnail_url": None,
        "language": language,
        "mime_type": "application/pdf",
        "path": item.get("url", None),
        "promote": None,
        "searchgov_custom1": None,
        "searchgov_custom2": None,
        "searchgov_custom3": None,
        "tags": keywords,
        "updated_at": time_now_str,
        "updated": helpers.parse_dates_safely(meta_values.get("CreationDate")),
        title_key: title,
        description_key: description_value,
        content_key: content_value,
        "basename": basename,
        "extension": extension or None,
        "url_path": helpers.get_url_path(item.get("url", None)),
        "domain_name": helpers.get_domain_name(item.get("url", None)),
        # fields populated at runtime, placeholders here
        "dap_domain_visits_count": None,
        "metadata": set_metadata_fields(item=item),
    }
