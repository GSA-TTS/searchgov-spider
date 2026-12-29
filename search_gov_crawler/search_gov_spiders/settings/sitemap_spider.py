# These settings are for `sitemap_spider` only and should not apply to other
# current or future spiders.  Any variations from the `common` settings file or
# from scrapy defaults should be specified here.

from search_gov_crawler.scheduling.redis import get_redis_connection_args_for_settings

# Obey robots.txt rules
ROBOTSTXT_OBEY = True

# Enforce slow crawling
CONCURRENT_REQUESTS = 1
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 1

# Allow larger and slower sitemap downloads than the common settings.
SITEMAP_DOWNLOAD_MAXSIZE = 30 * 1024 * 1024
SITEMAP_DOWNLOAD_TIMEOUT = 30

# settings for broad crawling
SCHEDULER_PRIORITY_QUEUE = "scrapy.pqueues.DownloaderAwarePriorityQueue"

# Enable requests scheduler and dupefilter in redis using scrapy-redis
# See https://github.com/rmax/scrapy-redis/wiki/Usage
REDIS_HOST, REDIS_PORT, REDIS_DB, REDIS_PARAMS = get_redis_connection_args_for_settings()

SCHEDULER = "search_gov_spiders.job_state.scheduler.SearchGovSpiderRedisScheduler"
DUPEFILTER_CLASS = "search_gov_spiders.job_state.dupefilter.SearchGovSpiderRedisDupeFilter"

SCHEDULER_PERSIST = True
SCHEDULER_QUEUE_KEY = "spider.%(spider)s.requests"
SCHEDULER_QUEUE_CLASS = "search_gov_spiders.job_state.queue.SearchGovSpiderFifoQueue"
SCHEDULER_DUPEFILTER_KEY = "spider.%(spider)s.dupefilter"
SCHEDULER_KEY_ORPHAN_AGE = 604800  # one week in seconds

# Enable or disable spider middlewares
# See https://docs.scrapy.org/en/latest/topics/spider-middleware.html
SPIDER_MIDDLEWARES = {
    "scrapy.spidermiddlewares.start.StartSpiderMiddleware": 0,
}

# Enable or disable downloader middlewares
# See https://docs.scrapy.org/en/latest/topics/downloader-middleware.html
DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.offsite.OffsiteMiddleware": None,
    "search_gov_spiders.middlewares.SearchGovSitemapRequestMiddleware": 100,
}

# Enable or disable extensions
# See https://docs.scrapy.org/en/latest/topics/extensions.html
EXTENSIONS = {
    "search_gov_spiders.extensions.json_logging.JsonLogging": -1,
    "search_gov_spiders.extensions.scheduler_queue.RedisSchedulerQueue": 500,
}

# Configure item pipelines
# See https://docs.scrapy.org/en/latest/topics/item-pipeline.html
ITEM_PIPELINES = {
    "search_gov_spiders.pipelines.pipelines.DeDeuplicatorPipeline": 100,
    "search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline": 200,
}
