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

# settings for broad crawling
SCHEDULER_PRIORITY_QUEUE = "scrapy.pqueues.DownloaderAwarePriorityQueue"

# Close spider if no URLs found in period
CLOSESPIDER_TIMEOUT_NO_ITEM = 60 * 60 * 24  # 24 hours in seconds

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
    "search_gov_spiders.middlewares.SearchGovSpidersSpiderMiddleware": 543,
}

# Enable or disable downloader middlewares
# See https://docs.scrapy.org/en/latest/topics/downloader-middleware.html
DOWNLOADER_MIDDLEWARES = {
    "search_gov_spiders.middlewares.SearchGovSpidersOffsiteMiddleware": 100,
    "search_gov_spiders.middlewares.SearchGovSpidersDownloaderMiddleware": 543,
}

# Enable or disable extensions
# See https://docs.scrapy.org/en/latest/topics/extensions.html
EXTENSIONS = {
    "search_gov_spiders.extensions.json_logging.JsonLogging": -1,
    "search_gov_spiders.extensions.scheduler_queue.RedisSchedulerQueue": 500,
    "spidermon.contrib.scrapy.extensions.Spidermon": 600,
}

# Configure item pipelines
# See https://docs.scrapy.org/en/latest/topics/item-pipeline.html
ITEM_PIPELINES = {
    "search_gov_spiders.pipelines.pipelines.DeDeuplicatorPipeline": 100,
    "search_gov_spiders.pipelines.pipelines.SearchGovSpidersPipeline": 200,
}
