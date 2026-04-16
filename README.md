# MongoDB Log Analysis Tools

This repository contains a set of Python scripts designed to parse, analyze, and extract insights from MongoDB log files. It supports both raw text (`.log`) and gzip-compressed (`.log.gz` / `.gz`) log files automatically.

## Scripts Overview

### 1. `find_slow_query.py`
This script scans MongoDB logs to identify and analyze slow queries (queries taking more than 50ms) and memory-limit sorting errors. To optimize performance on multiple runs, it caches its parsing results into local JSON files (`*_done.json`).

**Features:**
- Identifies the top 100 slowest queries.
- Detects operations that exceeded the maximum RAM limit for sorting.
- Displays detailed statistics including execution time, collection name, query pattern, execution plan, I/O usage, and client/driver information.

**Usage:**
By default, the script searches for log files in the `./data` directory. You can specify custom directories using the `--dirs` argument.

```bash
# Run with the default directory (./data)
python find_slow_query.py

# Run with custom log directories
python find_slow_query.py --dirs /path/to/logs /another/log/dir
```

### 2. `find_complex_logs.py`
This script searches for specific keywords (by default, `"unsubscriptions"`) across all log files in the targeted directories. It extracts matching log entries, formats them into a readable output, and generates a time-distribution analysis graph right in the terminal.

**Features:**
- Filters log entries based on specific keywords.
- Prints detailed formatted information for every matched query.
- Generates a text-based histogram showing the distribution of matches over time (grouped in 30-minute intervals).

**Usage:**
Like the slow query script, it defaults to the `./data` directory and accepts the `--dirs` argument.

```bash
# Run with the default directory (./data)
python find_complex_logs.py

# Run with custom log directories
python find_complex_logs.py --dirs /path/to/logs
```

*Note: To change the search keywords, you currently need to modify the `KEYWORDS` variable directly inside the `find_complex_logs.py` source code.*

### 3. `mongo_log_parser.py`
This is the core parsing library utilized by the other scripts. It contains shared regular expressions and the primary logic required to extract meaningful fields (e.g., timestamps, execution times, query patterns, namespaces, yields, etc.) from raw MongoDB log lines.

**Usage:**
You do not need to execute this script directly. It acts as a dependency and is automatically imported by `find_slow_query.py` and `find_complex_logs.py`.
