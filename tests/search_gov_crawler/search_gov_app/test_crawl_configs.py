import json
import re
from pathlib import Path

import pytest

from search_gov_crawler.search_gov_app.crawl_config import (
    CrawlConfig,
    CrawlConfigs,
    CrawlConfigsValidationError,
    CrawlConfigValidationError,
)


@pytest.fixture(name="base_crawl_config_args")
def fixture_base_crawl_config_args() -> dict:
    return {
        "name": "test",
        "allow_query_string": True,
        "allowed_domains": "example.com",
        "allowed_domains_strict": False,
        "handle_javascript": False,
        "output_target": "csv",
        "starting_urls": "https://www.example.com",
        "depth_limit": 3,
        "sitemap_domains": "example.com",
    }


def test_valid_crawl_config(base_crawl_config_args):
    assert isinstance(CrawlConfig(**base_crawl_config_args), CrawlConfig)


@pytest.mark.parametrize(
    "optional_args",
    [
        {"schedule": None},
        {"schedule": "* * * 1 1"},
        {"deny_paths": None},
        {"deny_paths": ["/path1/", "/path2/"]},
        {"allow_paths": None},
        {"allow_paths": ["/path1", "path2/"]},
        {"sitemap_schedule": None},
        {"sitemap_schedule": "* * * 1 1"},
        {"sitemap_urls": []},
        {"sitemap_urls": ["https://www.example.gov/sitemap.xml", "https://www.example.gov/sitemap2.xml"]},
    ],
)
def test_valid_crawl_config_optional_fields(base_crawl_config_args, optional_args):
    test_args = base_crawl_config_args | optional_args
    assert isinstance(CrawlConfig(**test_args), CrawlConfig)


@pytest.mark.parametrize("exclude", [(), ("name",)])
def test_crawl_config_to_dict(base_crawl_config_args, exclude):
    cs = CrawlConfig(**base_crawl_config_args)
    output = cs.to_dict(exclude=exclude)
    expected_output = base_crawl_config_args | {
        "schedule": None,
        "allow_paths": None,
        "deny_paths": None,
        "sitemap_urls": None,
        "job_id": cs.job_id,
        "sitemap_schedule": None,
    }

    for field in exclude:
        expected_output.pop(field)

    assert isinstance(output, dict)
    assert output == expected_output


@pytest.mark.parametrize(
    "fields",
    [
        ("name",),
        ("allow_query_string",),
        ("allowed_domains",),
        ("sitemap_domains",),
        ("handle_javascript", "starting_urls"),
    ],
)
def test_invalid_crawl_config_missing_field(fields, base_crawl_config_args):
    test_args = base_crawl_config_args | {"schedule": "* * * * *"}

    for field in fields:
        test_args[field] = None

    match = f"All CrawlConfig fields are required!  Add values for {','.join(fields)}"
    with pytest.raises(CrawlConfigValidationError, match=match):
        CrawlConfig(**test_args)


@pytest.mark.parametrize(
    ("field", "new_value", "log_text", "expected_type"),
    [
        ("name", 123, "type", str),
        ("allow_query_string", "string val", "type", bool),
        ("allowed_domains", True, "type", str),
        ("handle_javascript", 99.99, "type", bool),
        ("starting_urls", {"some": "dict"}, "type", str),
        ("schedule", True, "one of types", ["str", "NoneType"]),
        ("deny_paths", 10, "one of types", ["list", "NoneType"]),
        ("sitemap_domains", True, "type", str),
        ("sitemap_schedule", True, "one of types", ["str", "NoneType"]),
        ("sitemap_urls", {"some": "dict"}, "one of types", ["list", "NoneType"]),
    ],
)
def test_invalid_crawl_config_wrong_type(base_crawl_config_args, field, new_value, log_text, expected_type):
    test_args = base_crawl_config_args | {"schedule": "* * * * *"}
    test_args[field] = new_value

    match = f"Invalid type! Field {field} with value {new_value} must be {log_text} {expected_type}"
    with pytest.raises(CrawlConfigValidationError, match=re.escape(match)):
        CrawlConfig(**test_args)


@pytest.mark.parametrize(
    ("field", "new_value", "expected_type"),
    [
        ("output_target", "index", ["csv", "opensearch"]),
    ],
)
def test_invalid_crawl_config_output_target(base_crawl_config_args, field, new_value, expected_type):
    test_args = base_crawl_config_args | {field: new_value}

    match = f"Invalid output_target value {new_value}! Must be one of {expected_type}"
    with pytest.raises(CrawlConfigValidationError, match=re.escape(match)):
        CrawlConfig(**test_args)


@pytest.mark.parametrize(("path_field"), ["deny_paths", "allow_paths"])
def test_invalid_crawl_config_duplicate_path_field(base_crawl_config_args, path_field):
    test_args = base_crawl_config_args | {path_field: ["/duplicate_path/", "/duplicate_path/"]}
    match = f"Values in {path_field} must be unique! {base_crawl_config_args['name']} has duplicates!"
    with pytest.raises(CrawlConfigValidationError, match=match):
        CrawlConfig(**test_args)


@pytest.mark.parametrize(
    ("invalid_field", "invalid_domain"),
    [
        ("allowed_domains", "c.o"),
        ("sitemap_domains", "c.o"),
        ("allowed_domains", "exampledotgov"),
        ("sitemap_domains", "exampledotgov"),
        ("allowed_domains", "hi!there.gov/"),
        ("sitemap_domains", "hi!there.gov/"),
    ],
)
def test_invalid_crawl_config_invalid_allowed_domain(base_crawl_config_args, invalid_field, invalid_domain):
    base_crawl_config_args[invalid_field] = invalid_domain
    match = f"Invalid {invalid_field} entry: {invalid_domain}. Not properly formatted!"
    with pytest.raises(CrawlConfigValidationError, match=match):
        CrawlConfig(**base_crawl_config_args)


@pytest.mark.parametrize(
    ("invalid_field", "invalid_url", "message"),
    [
        ("starting_urls", "www.example.gov", "Invalid {} entry: {}. Not properly formatted!"),
        (
            "sitemap_urls",
            "www.example.gov",
            "Invalid type! Field {} with value {} must be one of types ['list', 'NoneType']",
        ),
        ("starting_urls", "http://www.example.gov", "Invalid {} entry: {}. Not properly formatted!"),
        (
            "sitemap_urls",
            "http://www.example.gov",
            "Invalid type! Field {} with value {} must be one of types ['list', 'NoneType']",
        ),
        ("starting_urls", "https://c.o", "Invalid {} entry: {}. Not properly formatted!"),
        (
            "sitemap_urls",
            "https://c.o",
            "Invalid type! Field {} with value {} must be one of types ['list', 'NoneType']",
        ),
        ("sitemap_urls", ["https://c.o"], "Invalid {} entry: {}. Not properly formatted!"),
    ],
)
def test_invalid_crawl_config_invalid_starting_url(base_crawl_config_args, invalid_field, invalid_url, message):
    base_crawl_config_args[invalid_field] = invalid_url
    match = re.escape(message.format(invalid_field, invalid_url[0] if isinstance(invalid_url, list) else invalid_url))
    with pytest.raises(CrawlConfigValidationError, match=match):
        CrawlConfig(**base_crawl_config_args)


def test_valid_crawl_configs(base_crawl_config_args):
    cs = CrawlConfigs([CrawlConfig(**base_crawl_config_args)])

    assert isinstance(cs.root, list)
    assert isinstance(cs.root[0], CrawlConfig)
    assert list(cs.root) == list(cs)


def test_valid_crawl_configs_from_file(crawl_sites_test_file):
    cs = CrawlConfigs.from_file(file=crawl_sites_test_file)

    assert len(list(cs)) == len(json.loads(crawl_sites_test_file.read_text(encoding="UTF-8")))


def test_valid_crawl_configs_scheduled(base_crawl_config_args):
    different_crawl_config_args = base_crawl_config_args | {
        "name": "another test",
        "allowed_domains": "another.example.com",
        "schedule": "* * * * *",
        "starting_urls": "https://another.example.com",
        "depth_limit": 3,
    }

    sitemap_scheduled_crawl_config_args = base_crawl_config_args | {
        "name": "sitemap crawl",
        "allowed_domains": "sitemap.example.com",
        "sitemap_schedule": "* * * * *",
    }
    test_input = [
        CrawlConfig(**base_crawl_config_args),
        CrawlConfig(**different_crawl_config_args),
        CrawlConfig(**sitemap_scheduled_crawl_config_args),
    ]

    cs = CrawlConfigs(test_input)
    assert len(list(cs.scheduled())) == 2


def test_invalid_crawl_configs_duplicate_job_id(base_crawl_config_args):
    duplicate_job_id_args = base_crawl_config_args | {
        "allowed_domains": "test.example.com",
    }

    with pytest.raises(CrawlConfigsValidationError, match=r".*Duplicate job_id found.*"):
        CrawlConfigs([CrawlConfig(**base_crawl_config_args), CrawlConfig(**duplicate_job_id_args)])


def test_invalid_crawl_configs_duplicate_domain_in_target(base_crawl_config_args):
    duplicate_job_id_args = base_crawl_config_args | {"name": "test 2"}
    with pytest.raises(
        CrawlConfigsValidationError,
        match=r".*allowed_domains, allow_paths, and output_target must be unique.*",
    ):
        CrawlConfigs([CrawlConfig(**base_crawl_config_args), CrawlConfig(**duplicate_job_id_args)])


def test_invalid_crawl_configs_duplicate_sitemap_domains_scheduled(base_crawl_config_args):
    sitemap_scheduled_config_args = base_crawl_config_args | {"sitemap_schedule": "1 1 * * MON"}
    duplicated_sitemap_schedule_config_args = base_crawl_config_args | {
        "sitemap_schedule": "1 1 * * MON",
        "name": "test 2",
    }

    with pytest.raises(
        CrawlConfigsValidationError,
        match=r"Duplicate Scheduled Sitemap domain found.*",
    ):
        CrawlConfigs(
            [CrawlConfig(**sitemap_scheduled_config_args), CrawlConfig(**duplicated_sitemap_schedule_config_args)]
        )


def test_invalid_crawl_sites_cron_expression(base_crawl_config_args):
    invalid_schedule_crawl_config_args = {"schedule": "I AM NOT A CRON EXPRESSION"} | base_crawl_config_args

    with pytest.raises(
        CrawlConfigValidationError,
        match="Invalid cron expression in schedule value: I AM NOT A CRON EXPRESSION",
    ):
        CrawlConfig(**invalid_schedule_crawl_config_args)


def test_matching_crawl_sites_schedules(base_crawl_config_args):
    matching_schedules_crawl_config_args = {
        "schedule": "12 12 * * MON",
        "sitemap_schedule": "12 12 * * MON",
    } | base_crawl_config_args

    with pytest.raises(
        CrawlConfigValidationError,
        match=re.escape("Values for schedule (12 12 * * MON) and sitemap_schedule (12 12 * * MON) cannot match!"),
    ):
        CrawlConfig(**matching_schedules_crawl_config_args)


@pytest.mark.parametrize(
    "filename",
    [
        "crawl-sites-development.json",
        "crawl-sites-staging.json",
        "crawl-sites-production.json",
    ],
)
def test_crawl_configs_file_is_valid(filename):
    """
    Read in the actual crawl sites files and instantiate as a CrawlConfigs class.  This will run all built-in
    validations and hopefully let you know if the file is invalid prior to attempting to run it in the scheduler.
    Additionally, we are assuming that there is at least one scheduled job in the file.
    """

    crawl_sites_file = Path(__file__).parent.parent.parent.parent / "search_gov_crawler" / "domains" / filename

    cs = CrawlConfigs.from_file(file=crawl_sites_file)
    assert len(list(cs.scheduled())) > 0


@pytest.fixture(name="mock_database_connection")
def fixture_mock_database_connection(monkeypatch):
    def mock_get_database_connection(*_args, **_kwargs):
        class MockConnection:
            def __enter__(self):
                return True

            def __exit__(self, *args):
                return False

        return MockConnection()

    monkeypatch.setattr(
        "search_gov_crawler.search_gov_app.crawl_config.get_database_connection",
        mock_get_database_connection,
    )


@pytest.fixture(name="valid_crawl_config")
def fixture_valid_crawl_config():
    return {
        "name": "test from db",
        "allow_query_string": 1,
        "allowed_domains": '["example.gov"]',
        "handle_javascript": 0,
        "output_target": "searchengine",
        "starting_urls": '["https://www.example.gov", "https://subdomain.example.gov"]',
        "depth_limit": 3,
        "schedule": "0 0 * * *",
        "allow_paths": '["/path3/]',
        "deny_paths": '["path1/", "path2/"]',
        "sitemap_urls": '["https://www.example.gov/sitemap.xml"]',
    }


@pytest.mark.usefixtures("mock_database_connection")
def test_crawl_configs_from_database(monkeypatch, valid_crawl_config):
    def mock_select_active_crawl_configs(*_args, **_kwargs):
        return [
            valid_crawl_config,
        ]

    monkeypatch.setattr(
        "search_gov_crawler.search_gov_app.crawl_config.select_active_crawl_configs",
        mock_select_active_crawl_configs,
    )

    cs = CrawlConfigs.from_database()
    assert next(iter(cs)).to_dict() == {
        "name": "test from db",
        "allow_query_string": True,
        "allowed_domains": "example.gov",
        "allowed_domains_strict": False,
        "handle_javascript": False,
        "output_target": "opensearch",
        "starting_urls": "https://www.example.gov,https://subdomain.example.gov",
        "depth_limit": 3,
        "schedule": "0 0 * * *",
        "allow_paths": None,
        "deny_paths": ["path1/", "path2/"],
        "sitemap_domains": "example.gov",
        "sitemap_schedule": None,
        "sitemap_urls": ["https://www.example.gov/sitemap.xml"],
        "job_id": "test-from-db",
    }


@pytest.mark.usefixtures("mock_database_connection")
def test_crawl_configs_from_database_partially_valid(monkeypatch, valid_crawl_config, caplog):
    def mock_select_active_crawl_configs(*_args, **_kwargs):
        invalid_crawl_config = valid_crawl_config | {"schedule": "I AM NOT A CRON EXPRESSION"}
        return [invalid_crawl_config, valid_crawl_config]

    monkeypatch.setattr(
        "search_gov_crawler.search_gov_app.crawl_config.select_active_crawl_configs",
        mock_select_active_crawl_configs,
    )

    with caplog.at_level("ERROR"):
        cs = CrawlConfigs.from_database()
        assert len(list(cs)) == 1
        assert "Invalid CrawlConfig record with name: test from db.  Skipping creation." in caplog.messages


@pytest.mark.usefixtures("mock_database_connection")
def test_crawl_configs_from_database_invalid(monkeypatch, valid_crawl_config, caplog):
    def mock_select_active_crawl_configs(*_args, **_kwargs):
        duplicate_name_crawl_config = valid_crawl_config | {"schedule": "1 1 * * *"}
        return [valid_crawl_config, duplicate_name_crawl_config]

    monkeypatch.setattr(
        "search_gov_crawler.search_gov_app.crawl_config.select_active_crawl_configs",
        mock_select_active_crawl_configs,
    )

    with caplog.at_level("ERROR"):
        cs = CrawlConfigs.from_database()
        assert len(list(cs)) == 0
        assert (
            "Could not create CrawlConfigs instance due to errors! No scheduler jobs will be created."
            in caplog.messages
        )
