local DomainConfig = import '../../search_gov_crawler/domains/config/domain_config.libsonnet';

{
  // Name the test
  local testName = 'Domain Config Basic',

  // Call the CrawlSite function with the mock domain
  local result = DomainConfig(allowed_domains='www.example.gov',
                              starting_urls='https://www.example.gov/',
                              schedule='00 06 * * TUE',
                              output_target='opensearch'),

  // Assert the expected output
  assert result == {
    allowed_domains: 'www.example.gov',
    allowed_domains_strict: true,
    allow_query_string: false,
    starting_urls: 'https://www.example.gov/',
    schedule: '00 06 * * TUE',
    output_target: 'opensearch',
    handle_javascript: false,
    depth_limit: 8,
    allow_paths: null,
    deny_paths: null,
    sitemap_urls: null,
    check_sitemap_hours: null,
    lower_environments: [],
  } : 'Test: "' + testName + '" Failed! \nActual result: ' + std.manifestJsonEx(result, ''),
}
