/*
Exports the domain config function used for all domain output targets. Expects the following input arguments:
  - allowed_domains (str)
    - A single or comma-separated list of domains that the crawler is allowed to access

  - allowed_domains_strict (bool, Optional) default: true
    - Instructs the crawler to perform exact matching on allowed_domains

  - starting_urls (str)
    - A single or comma-separated list of URLs to start crawling from

  - schedule
    - A cron schedule for when the domain is crawled by the domain spider

  - output_target (str, Optional) default: "opensearch"
    - The target output for spiders crawling the domains

  - options (list, Optional):
    - A list of options that can be passed to the domain config function.  Current options include:
      - allow_query_string: if set, the crawler will allow query strings in URLs
      - handle_javascript: if set, the crawler will handle javascript on the page

  - depth_limit (int, Optional) default: 8
    - Inidcates how far down you want the spider to crawl for thie domain.

  - allow_paths (list, Optional)
    - List of path fragments used to limit the spider

  - deny_paths (list, Optional)
    - List of path fragments used to limit the spider

  - sitemap_domains (str, Optional) default: allowed_domains
    - A single or comma separated list of domains that the sitemap spider uses to find sitemaps

  - sitemap_urls (list, Optional)
    - Additional sitemap URLs to parse for pages

  - sitemap_schedule (str, Optiona) default: schedule + 4d
    - A cron schedule for when the domain is crawled by the domain spider

  - lower_environments (list, Optional)
    - List of lower environments to crawl, used to build environment-specific files.
*/
local SetSitemapSchedule = import 'set_sitemap_schedule.libsonnet';

function(
  allowed_domains,
  allowed_domains_strict=true,
  starting_urls,
  schedule,
  output_target='opensearch',
  depth_limit=8,
  options=[],
  allow_paths=null,
  deny_paths=null,
  sitemap_domains=allowed_domains,
  sitemap_urls=null,
  sitemap_schedule=SetSitemapSchedule(schedule),
  check_sitemap_hours=null,
  lower_environments=[]
) {
  allowed_domains: allowed_domains,
  allowed_domains_strict: allowed_domains_strict,
  allow_query_string: if ['allow_query_string'] == [o for o in options if o == 'allow_query_string'] then true else false,
  starting_urls: starting_urls,
  schedule: schedule,
  output_target: output_target,
  handle_javascript: if ['handle_javascript'] == [o for o in options if o == 'handle_javascript'] then true else false,
  depth_limit: depth_limit,
  allow_paths: allow_paths,
  deny_paths: deny_paths,
  sitemap_domains: sitemap_domains,
  sitemap_scheudle: sitemap_schedule,
  sitemap_urls: sitemap_urls,
  check_sitemap_hours: check_sitemap_hours,
  lower_environments: lower_environments,
}
