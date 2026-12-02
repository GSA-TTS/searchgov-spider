# Utility Scripts

This folder contains miscellaneous scripts that help us perform reoccurring but sporadic tasks in a controlled and repeatable manner.

## Contents
* `cache_tools.py`        - Allows for insight and action on the redis cache.
* `delete_by_domain.py`   - Deletes all records in the spider index based on the name of the domain given.
* `load_crawl_configs.py` - Helper to load crawl site JSON files to crawl config table.
* `query_tester.py`       - Used to help acceptance test changes to the search query
* `sitemaps_sandbox/`     - Included scripts to help in testing of sitemap functionality.
* `spider_commands.sh`    - Bash script currently being used in

## Spider_commands.sh Help
A comprehensive utility script to manage, monitor, and interact with various aspects of the spider crawling process.

Usage:
  Source the spider commands into your environment by running `source spider_commands.sh`.  You can then access all the
  commands by running:
  ```bash
  spider [OPTIONS]
  ```

Options Include:
  * `--help`: Display this help message
  * `home`: Source venv and move to spider home dir
  * `id <domain>`: Display the spider_id value for the given domain
  * `job [rm|show] <spider_id>`: Show or remove job state from redis
  * `running`: Display the currently running spiders
  * `schedule [pending|all]`: Display scheduled jobs
  * `status`: Display the status of the spiders
  * `stop <PID>`: Politely stop a spider process by pid
  * `urls <spider_id>`: Show URLs to be processed in spider's queue by spider_id


### Spider_commands.sh Examples:
* Show help message
  ```bash
  spider --help
  ```

* Move to the spider's working directory and activate the virtual environment.  Helpful if you want to easily run a crawl command.
  ```bash
  spider home
  ```

* Display the spider_id for a given domain, these are easily visible in the output of `spider running` as well.
  ```bash
  spider id example.com
  ```

* Show job state in Redis for a specific spider_id, this lists the number of queued URLs
  ```bash
  spider job show <spider_id>
  ```

* Remove job state from Redis for a specific spider_id.  This removes the queued requests and the duplicate tracking.  Use `--apply` when you want to actualy perform the delete
  ```bash
  spider job rm <spider_id>
  ```

* Display the status of various monitoring components
  ```bash
  spider status
  ```

* Display the currently running spider processes
  ```bash
  spider running
  ```

* Display pending scheduled jobs
  ```bash
  spider schedule pending
  ```

* Display all scheduled jobs (pending and completed/etc.)
  ```bash
  spider schedule all
  ```

* Stop a running spider process gracefully using its PID which is most easily obtained from `spider running`.  After running this wait a few seconds and check to make sure the process has stopped.  You may have to run this again if not.
  ```bash
  spider stop <PID>
  ```

* Show URLs queued for a spider
  ```bash
  spider urls <spider_id>
  ```
