// Function to creates crawl sites based on input domain
function(domain) {
  name: domain.name,
  allow_query_string: domain.config.allow_query_string,
  allowed_domains: domain.config.allowed_domains,
  allowed_domains_strict: domain.config.allowed_domains_strict,
  handle_javascript: domain.config.handle_javascript,
  schedule: domain.config.schedule,
  output_target: domain.config.output_target,
  starting_urls: domain.config.starting_urls,
  depth_limit: domain.config.depth_limit,
  allow_paths: domain.config.allow_paths,
  deny_paths: domain.config.deny_paths,
  sitemap_domains: domain.config.sitemap_domains,
  sitemap_schedule: domain.config.sitemap_schedule,
  sitemap_urls: domain.config.sitemap_urls,
}
