from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfdoc import PDFArray, PDFDictionary, PDFName, PDFString
from reportlab.pdfgen import canvas

from search_gov_crawler.search_gov_spiders.items import SearchGovSpidersItem


@pytest.fixture(name="simple_html_page")
def fixture_simple_html_page():
    return """
    <html lang="en">
        <head><title>Test article</title></head>
        <body><main><p>Test article content.</p></main></body>
    </html>
    """


@pytest.fixture(name="metadata_only_html")
def fixture_metadata_only_html():
    return """
    <html>
        <head>
            <meta name="description" content="Test description">
            <meta name="keywords" content="test, article">
            <meta property="og:title" content="Test title">
        </head>
    </html>
    """


@pytest.fixture(name="convert_html_valid_article")
def fixture_convert_html_valid_article():
    return """
    <html lang="en">
    <head>
        <title>Test Article Title</title>
        <meta name="description" content="Test article description.">
        <meta name="keywords" content="test, article, keywords">
        <meta property="og:image" content="https://example.com/image.jpg">
        <meta name="language" content="en">
    </head>
    <body>
        <h1>Test Article Title</h1>
        <p>This is the main content of the test article.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_no_content")
def fixture_convert_html_no_content():
    return """
    <html lang="en">
    <head>
        <title>Test Article Title</title>
    </head>
    <body>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_xpath_fallback")
def fixture_convert_html_xpath_fallback():
    return """
    <html lang="en">
    <head>
        <title>Test Article</title>
        <meta name="description" content="Test description.">
        <meta name="keywords" content="test, article">
    </head>
    <body>
        <header>
            <p>Header content must not be indexed.</p>
            <div><p>Nested header content must not be indexed either.</p></div>
        </header>
        <div class="page-usa-banner-wrapper">
            <p>Banner class content must not be indexed.</p>
            <div><p>Nested banner class content must not be indexed either.</p></div>
        </div>
        <h1>Test Article</h1>
        <p><a href="/linked">Linked paragraph text</a> continues here. Keep this sentence. ### Ignore this sentence.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_table")
def fixture_convert_html_table():
    return """
    <html lang="en">
    <head>
        <title>Budget overview</title>
        <meta name="description" content="A summary of agency funding.">
        <meta name="keywords" content="budget, funding">
    </head>
    <body>
        <article>
            <h1>Budget overview</h1>
            <div class="page-usa-banner-wrapper">
                <p>Banner class content that should not enter indexed content.</p>
                <div><p>Nested banner class content should not enter indexed content either.</p></div>
            </div>
            <p>This article explains how annual funding is allocated across government programs.</p>
            <p>The table below lists each program and its funding levels for the fiscal year.</p>
            <table>
                <thead><tr><th>Program</th><th>Funding</th></tr></thead>
                <tbody>
                    <tr><td>Research</td><td>$10 million</td></tr>
                    <tr><td>Public services</td><td>$20 million</td></tr>
                </tbody>
            </table>
            <p>These funding levels support services across the country.</p>
        </article>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_no_title_or_description")
def fixture_convert_html_no_title_or_description():
    return """
    <html lang="en">
    <head>
    </head>
    <body>
        <p>This is the main content of the test article.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_with_site_name")
def fixture_convert_html_with_site_name():
    return """
    <html lang="en">
    <head>
        <meta property="og:site_name" content="Example Site">
    </head>
    <body>
        <h1>Test Article Title</h1>
        <p>This is the main content.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_with_publish_date")
def fixture_convert_html_with_publish_date():
    return """
    <html lang="en">
    <head>
        <meta name="date" content="2024-03-15">
    </head>
    <body>
        <h1>Test Article Title</h1>
        <p>This is the main content.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_without_publish_date")
def fixture_convert_html_without_publish_date():
    return """
    <html lang="en">
    <head>
        <meta name="date">
    </head>
    <body>
        <h1>Test Article Title</h1>
        <p>This is the main content.</p>
    </body>
    </html>
    """


@pytest.fixture(name="convert_html_languages")
def fixture_convert_html_languages():
    return """
        <html>
            <head>
                <title>Some Title</title>
                <meta name="description" content="这是一个测试描述">
                <meta name="language" content="zh">
            </head>
            <body>
                <div>
                    <p>
                        労化合測断秒化任面件気子人球分向無圧。了作果批入選教済球主運私信成笑論情禁。首着場研打表阪東日善能最囲値名陣必。想必愛交備見事新演内高青録断狙。詳期斉幕善確込対危継属会提円和動会分子。中常特処秘局創企真刊葉戸獲人師。前場明持二本聞通調写何観。薫大本設紋証済球取縮不園。辺案惑報湖買含応給奥専申琴真集情月続。
                    </p>
                </div>
            </body>
        </html>
    """


@pytest.fixture(name="linked_paragraph_html")
def fixture_linked_paragraph_html():
    return """
    <html>
        <body>
            <p>
                <a href="/article">Linked text</a> continues the paragraph.
            </p>
            <p>Text before <a href="/other">linked text</a> text after.</p>
            <a href="/outside">excluded outside link</a>
        </body>
    </html>
    """


@pytest.fixture(name="main_content_html")
def fixture_main_content_html():
    return """
    <html>
        <body>
            <nav>Site navigation</nav>
            <main>
                <h1>Article title</h1>
                <p><a href="/article">Linked article text</a> continues here.</p>
                <footer>Article footer</footer>
            </main>
            <div role="navigation">More navigation</div>
            <footer>Site footer</footer>
        </body>
    </html>
    """


@pytest.fixture(name="body_content_html")
def fixture_body_content_html():
    return """
    <html>
        <body>
            <header>Site header</header>
            <nav>Site navigation</nav>
            <p>Body article text.</p>
            <p><a href="/article">Linked article text</a> continues here.</p>
            <footer>Article footer</footer>
        </body>
    </html>
    """


@pytest.fixture(scope="session")
def temp_pdf_dir(tmp_path_factory):
    return Path(tmp_path_factory.mktemp("pdf_testing"))


@pytest.fixture
def create_test_pdf(temp_pdf_dir):  # noqa: C901
    def _write_page(canvas: canvas.Canvas, page: dict) -> canvas.Canvas:
        text_obj = canvas.beginText(100, 750)
        text_obj.setFont("Helvetica", 12)

        text_obj.textOut(page["text"])
        canvas.drawText(text_obj)
        for idx, (link, is_indirect) in enumerate(page["links"], start=1):
            if is_indirect:
                action = PDFDictionary(
                    {
                        "Type": PDFName("Action"),
                        "S": PDFName("URI"),
                        "URI": canvas._doc.Reference(PDFString(link)),
                    }
                )
                canvas._addAnnotation(
                    PDFDictionary(
                        {
                            "Type": PDFName("Annot"),
                            "Subtype": PDFName("Link"),
                            "Rect": PDFArray([100, 10, 10, 10]),
                            "Border": PDFArray([0, 0, 0]),
                            "A": canvas._doc.Reference(action),
                        }
                    )
                )
            else:
                canvas.linkURL(link, rect=(0, 0 + idx, *letter))
        canvas.showPage()

        return canvas

    def _pdf_generator(
        filename: str,
        pages: list[dict],
        metadata: dict,
        encrpyted: bool = False,  # noqa: FBT001,FBT002
        scrub_metadata: bool = False,  # noqa: FBT001,FBT002
    ) -> tuple[Path, bytes]:
        pdf_path = temp_pdf_dir / filename
        canvas_kwargs = {
            "filename": str(pdf_path),
            "encrypt": "user_password123" if encrpyted else None,
        }
        c = canvas.Canvas(**canvas_kwargs, pagesize=letter)

        built_in_metadata_fields = {
            "Title": c.setTitle,
            "Author": c.setAuthor,
            "Subject": c.setSubject,
            "Keywords": c.setKeywords,
            "Creator": c.setCreator,
        }
        for field_name, setter in built_in_metadata_fields.items():
            field = metadata.pop(field_name, None)
            if field:
                setter(field)

        for page in pages:
            _write_page(canvas=c, page=page)

        c.save()

        if metadata or scrub_metadata:
            reader = PdfReader(pdf_path)
            writer = PdfWriter()
            existing_metadata = reader.metadata
            if scrub_metadata:
                writer.metadata = None
            else:
                if existing_metadata:
                    writer.add_metadata(existing_metadata)

                new_metadata = {}
                for k, v in metadata.items():
                    new_metadata_key = f"/{k}" if not k.startswith("/") else k
                    if new_metadata_key.startswith("/Indirect"):
                        raw_indirect = reader.metadata.raw_get(new_metadata_key.replace("Indirect", ""))
                        resolved_value = raw_indirect.get_object()
                        new_metadata_value = resolved_value
                    else:
                        new_metadata_value = v

                    new_metadata[new_metadata_key] = new_metadata_value

                writer.add_metadata(new_metadata)

            writer.write(pdf_path)
        return pdf_path, pdf_path.read_bytes()

    return _pdf_generator


@pytest.fixture
def create_test_pdf_item(create_test_pdf):
    def _create_test_pdf_item(*args, **kwargs):
        pdf_path, pdf_bytes = create_test_pdf(*args, **kwargs)
        return SearchGovSpidersItem(
            crawl_depth=5,
            creator="test",
            download_milliseconds=100,
            source_url="http://example.com/fake-page",
            response_bytes=pdf_bytes,
            url=f"http://example.com/{pdf_path.name}",
            response_language="en",
            output_target="opensearch",
        )

    return _create_test_pdf_item
