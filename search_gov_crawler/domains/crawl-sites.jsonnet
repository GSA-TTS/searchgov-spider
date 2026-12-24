// This file is used to generate json files.  The -m option must be used to generated multiple files.

// Import libsonnet files
local CrawlSite = import './crawl_sites/crawl_site.libsonnet';
local all_domains = import './crawl_sites/domains.libsonnet';

{
  'crawl-sites-production.json': [CrawlSite(domain) for domain in all_domains],
  'crawl-sites-staging.json': [CrawlSite(domain) for domain in all_domains if std.member(domain.config.lower_environments, 'staging')],
  'crawl-sites-development.json': [CrawlSite(domain) for domain in all_domains if std.member(domain.config.lower_environments, 'development')],
}
