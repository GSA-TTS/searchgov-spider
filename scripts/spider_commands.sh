#!/bin/bash

SPIDER_LOG=/var/log/scrapy_scheduler.log
VENV_PATH=venv/bin/activate
CACHE_TOOLS=scripts/cache_tools.py

function show_help {
    echo "Usage: spider [OPTIONS]"
    echo "Options:"
    echo "  --help                     Display this help message"
    echo "  home                       Source venv and move to spider home dir"
    echo "  id <domain>                Display the spider_id value for the given domain"
    echo "  job [rm|show] <spider_id>  Show or remove job state from redis"
    echo "  running                    Display the currently running spiders"
    echo "  schedule [pending|all]     Dislpay scheduled jobs"
    echo "  status                     Display the status of the spiders"
    echo "  stop <PID>                 Politely stop a spider process by pid"
    echo "  urls <spider_id>           Show URLs to be processed in spider's queue by spider_id"
}

function spider {
    # Check if no arguments are provided
    if [ "$#" -eq 0 ]; then
        show_help
        return 1
    fi

    while [[ "$1" != "" ]]; do
        case $1 in
            --help )
                show_help
                return
                ;;
            status )
                spider_status
                return
                ;;
            running )
                spider_running
                return
                ;;
            stop )
                shift
                spider_stop $@
                return
                ;;
            home )
                spider_home
                return
               ;;
            benchmark )
                shift
                spider_benchmark $@
                return
                ;;
            id )
                shift
                spider_id $@
                return
                ;;
            job )
                shift
                case $1 in
                    rm )
                        shift
                        spider_job_rm $@
                        return
                        ;;
                    show )
                        shift
                        spider_job_show $@
                        return
                        ;;
                    * )
                        echo "Invalid option: $1"
                        show_help
                        return 1
                esac
                ;;
            schedule )
                shift
                case $1 in
                    pending )
                             shift
                             spider_schedule_pending
                             return
                             ;;
                    all )
                            shift
                            spider_schedule_all
                            return
                            ;;
                    * )
                            echo "Invalid option: $1"
                            show_help
                            return 1
                esac
                ;;
            schedule_next )
                shift
                spider_schedule_next $@
                return
                ;;
            urls )
                shift
                spider_queued_urls $@
                return
                ;;
            * )
                echo "Invalid option: $1"
                show_help
                return 1
        esac
        shift
    done
}

function _get_time {
    pid=$1
    etime=`ps -p $pid -o etime | tail -1 | tr -d ' '`
    if [ `echo $etime | grep -o : | wc -l` -lt 2 ]; then
        etime=`echo "00:${etime}"`
    fi
    printf "%10s" $etime
}

function _spider_pids {
    scrapy_pids=`pgrep -f "scrapy crawl"`
    echo -e $scrapy_pids
}

function _scheduler_running {
    program=$1
    if [ `pgrep -f $program | wc -l` -gt 0 ]; then
        echo "Yes"
    else
        echo "No"
    fi
}

function _spider_memory {
        pid=$1
        kbytes=`cat /proc/$pid/statm | cut -d" " -f1`
        echo "scale=2; $kbytes / 1024" | bc -l
}
function _has_args {
    if [ "$#" -eq 0 ]; then
        show_help
        return 1
    fi
}

function _pythonpath_is_set {
   if [ -z $PYTHONPATH ]; then
        echo "PYTHONPATH is not set"
        return 1
   fi
}

function _source_venv {
   if [ -z $VIRTUAL_ENV ]; then
       echo "Sourcing current venv..."
       source $PYTHONPATH/$VENV_PATH
   fi
}

function _seconds_to_time {
    seconds=$1
    if [ -z $seconds ]; then
        printf "UNK"
    elif [ $seconds -lt 60 ]; then
        printf "00:00:%02d" $seconds
    elif [ $seconds -lt 3600 ]; then
        printf "00:%02d:%02d" $((seconds / 60)) $((seconds % 60))
    elif [ $seconds -lt 86400 ]; then
        printf "%02d:%02d:%02d" $((seconds / 3600)) $(((seconds % 3600) / 60)) $((seconds % 60))
    else
        printf "%d-%02d:%02d:%02d" $((seconds / 86400)) $(((seconds % 86400) / 3600)) $(((seconds % 3600) / 60)) $((seconds % 60))
    fi
}
function spider_status {
    echo "-------------"
    echo "Spider Status"
    echo "-------------"
    echo "Scheduler Running:         `_scheduler_running 'scrapy_scheduler'`"
    echo "Sitemap Running:           `_scheduler_running 'run_sitemap_monitor'`"
    echo "DAP Extractor Running:     `_scheduler_running 'dap_extractor'`"
    echo "Benchmark Running:         `_scheduler_running 'benchmark'`"
    echo "Number of Spiders Running: $(expr `_spider_pids | grep -o ' ' | wc -l` + 1)"
    echo "Memory In Use:             `free -h | grep Mem | awk '{print $3,"of",$2}'`"

}

function spider_running {
    spider_count=0
    output="PID SPIDER SPIDER_ID ALLOWED_DOMAINS START_URLS ALW_QRY_STR OUTPUT_TARGET DEPTH MB_USED RUN_TIME QUEUED_REQS ETC\n"
    output+="--- ------ --------- --------------- ---------- ----------- ------------- ----- ------- -------- ----------- ---\n"

    for pid in `_spider_pids`; do
        ((++spider_count))
        cmd=( `ps -p $pid -o args | tail -1 | cut -d" " -f5,7,9,11,13,15` )
        spider=${cmd[0]}
        allow_query_string=`echo ${cmd[1]} | cut -d= -f2`
        allowed_domains=`echo ${cmd[2]} | cut -d= -f2`
        start_urls=`echo ${cmd[3]} | cut -d= -f2`
        output_target=`echo ${cmd[4]} | cut -d= -f2`
        depth_limit=`echo  ${cmd[5]} | cut -d= -f2`
        memory=`_spider_memory $pid`
        time=`_get_time $pid`
        spider_id=$(spider id $allowed_domains)
        requests=`echo $(echo "$(spider_job_show $spider_id)" | grep $spider_id) | cut -d" " -f2`
        etc=`_seconds_to_time $requests`
        output+="$pid $spider $spider_id $allowed_domains $start_urls $allow_query_string $output_target $depth_limit $memory $time $requests $etc\n"
    done

    echo "------------------------------"
    echo "Currently Running Spiders: $spider_count"
    echo "------------------------------"
    echo -e "$output" | column -t
}

function spider_home {
    (_pythonpath_is_set) || return 1

    echo "Moving to current PYTHONPATH and sourcing venv..."
    cd $PYTHONPATH
    source $VENV_PATH

}

function spider_benchmark {
    (_has_args $@) || return 1

    spider_home
    echo "run benchmark"
}

function spider_stop {
    (_has_args $@) || return 1

    echo "Politely stopping process with pid $1"
    kill -SIGINT $1
}

function spider_job_rm {
    (_has_args $@) || return 1
    (_pythonpath_is_set) || return 1
    _source_venv

    args="--spider_id $@"
    echo "$args"

    python $PYTHONPATH/$CACHE_TOOLS delete-job-state-keys $args
}

function spider_job_show {
    (_pythonpath_is_set) || return 1
    _source_venv

    spider_id=$1

    job_state_keys=$(python $PYTHONPATH/$CACHE_TOOLS show-job-state-keys --type requests)
    header=$(echo "$job_state_keys" | head -6 | tail -3)

    if [ ! -z $spider_id ]; then
       data=$(echo "$job_state_keys" | grep $spider_id)
    else
       data=$(echo "$job_state_keys" | tail -n +7)
    fi

    if [ -z "$data" ]; then
       data="$spider_id 0"
    fi
    echo "$header"
    echo "$data"
}

function spider_id {
    (_has_args $@) || return 1

    escaped_domain="$(printf '%s' "$1" | sed 's/[.[\(*^$+?{|]/\\&/g')"
    grep_text="Starting spider [a-z_]* \(spider_id [a-z0-9]{10}\) with following args: allowed_domains=$escaped_domain.+\"start_urls\": \[.+\]"
    alt_grep_text="Crawled [0-9]* pages.*, \"spider_id\": \"[a-z0-9]{10}\",.*\"allowed_domains\": \[\"$escaped_domain\"\]"

    spider_id=$(grep -Eo "$grep_text" $SPIDER_LOG | tail -1 | cut -d" " -f5 | tr -d ")")
    if [ ! -z $spider_id ]; then
        echo $spider_id
        return
    else
        spider_id=$(grep -Eo "$alt_grep_text" $SPIDER_LOG | tail -1 | cut -d":" -f4 | cut -d"," -f1 | tr -d " \"")
        if [ ! -z $spider_id ]; then
            echo $spider_id
            return
        else
            for log_archive in $(ls -1t $SPIDER_LOG.*.gz); do
                spider_id=$(zgrep -Eo "$grep_text" $log_archive |  tail -1 | cut -d" " -f5 | tr -d ")")
                if [ ! -z $spider_id ]; then
                    echo $spider_id
                    return
                fi
            done
            echo "Unknown"
            return 1
        fi
    fi
}

function spider_queued_urls {
    (_has_args $@) || return 1
    _source_venv

    spider_id=$1

    python $PYTHONPATH/$CACHE_TOOLS show-queued-urls -id $spider_id
}

function spider_schedule_pending {
    _source_venv

    python $PYTHONPATH/$CACHE_TOOLS show-jobs --pending
}

function spider_schedule_all {
    _source_venv

    python $PYTHONPATH/$CACHE_TOOLS show-jobs --all
}

function spider_schedule_next {
    (_has_args $@) || return 1
    echo "This command is not implemented yet."
}
