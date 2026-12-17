local crawlSites = import '../../search_gov_crawler/domains/crawl-sites.jsonnet';

{
  // Create a mock domain
  local mockDomain = {
    name: 'Crawl Sites Test',
    config: {
      allow_query_string: true,
      allowed_domains: ['example.gov'],
      allowed_domains_strict: false,
      handle_javascript: true,
      schedule: 'daily',
      output_target: 'csv',
      starting_urls: ['https://example.gov'],
      depth_limit: 8,
      allow_paths: [],
      deny_paths: [],
      sitemap_urls: ['https://example.gov/sitemap.xml'],
      check_sitemap_hours: 24,
      lower_environments: ['production', 'staging', 'development'],
    },
  },

  // Call the CrawlSite function with the mock domain
  local result = crawlSites.CrawlSite(mockDomain),

  // Assert the expected output
  assert result == {
    name: 'Crawl Sites Test',
    allow_query_string: true,
    allowed_domains: ['example.gov'],
    allowed_domains_strict: false,
    handle_javascript: true,
    schedule: 'daily',
    output_target: 'csv',
    starting_urls: ['https://example.gov'],
    depth_limit: 8,
    allow_paths: [],
    deny_paths: [],
    sitemap_urls: ['https://example.gov/sitemap.xml'],
    check_sitemap_hours: 24,
  } : 'Test: "' + mockDomain.name + '" Failed!',
}
