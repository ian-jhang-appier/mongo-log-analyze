import os
import gzip
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta
import argparse

from mongo_log_parser import parse_log_line, is_actually_gz

# 要搜尋的目錄
SEARCH_DIRECTORIES = ['./data']
# 要搜尋的關鍵字列表
KEYWORDS = ["unsubscriptions"]

def format_parsed_data(q):
    """將解析後的資料格式化為易讀的字串"""
    app_info = f" [{q['app']}]" if q.get('app') else ""
    timeout_warning = " ⚠️ NO_TIMEOUT" if q.get('no_cursor_timeout') else ""
    bytes_gb = q.get('bytes_read', 0) / (1024**3)
    time_reading_sec = q.get('time_reading_micros', 0) / 1_000_000
    
    output = []
    output.append(f"Time: {q['ts']} | Duration: {q['ms']:>7}ms | Cmd: {q['cmd_type']} | Coll: {q['coll']}")
    output.append(f"Pattern: {q.get('pattern', 'N/A')}")
    output.append(f"Plan: {q.get('plan', 'N/A')}")
    if q.get('has_sort'):
        output.append(f"Sort: {q.get('sort_pattern', 'Unknown')}")
    output.append(f"User: {q.get('user', 'unknown')}{app_info} | Driver: {q.get('driver', 'N/A')}")
    output.append(f"Client: {q.get('client_ip', 'N/A')} -> {q.get('mongos_host', 'N/A')}")
    output.append(f"Stats: keys={q['keys']:,} | docs={q['docs']:,} | ret={q['ret']:,} | ratio={q['ratio']:.1f}")
    output.append(f"IO: bytesRead={bytes_gb:.2f}GB | timeReading={time_reading_sec:.2f}s | yields={q.get('num_yields', 0):,}{timeout_warning}")
    return "\n".join(output)



def check_keywords(text):
    """檢查文字中是否包含所有關鍵字"""
    return all(k in text for k in KEYWORDS)

def process_file(filepath):
    """讀取並處理單一檔案，具備自動偵測壓縮格式的功能"""
    matches = []
    is_gz = is_actually_gz(filepath)
    
    # 根據偵測結果決定開啟方式
    if is_gz:
        open_func = gzip.open
        mode = 'rt'
    else:
        open_func = open
        mode = 'r'
    
    try:
        with open_func(filepath, mode, encoding='utf-8', errors='ignore') as f:
            for line_num, line in enumerate(f, 1):
                if check_keywords(line):
                    parsed_data = parse_log_line(line)
                    if parsed_data:
                        matches.append(parsed_data)

    except Exception as e:
        print(f"Error reading {filepath}: {e}")
    return matches

def analyze_time_distribution(matches, interval_minutes=30):
    """分析結果的時間分佈並印出簡單的圖表"""
    if not matches:
        return

    # 解析時間戳並排序
    times = []
    for m in matches:
        try:
            # 格式: 2026-01-26T09:22:10.137+0000
            # 我們取前 23 字元 (到毫秒) 並手動處理時區或直接解析
            ts_str = m['ts'][:23]
            dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%f")
            times.append(dt)
        except Exception as e:
            print(f"Error parsing timestamp {m['ts']}: {e}")
            continue
    
    if not times:
        return
        
    times.sort()
    start_time = times[0]
    end_time = times[-1]
    
    # 將開始時間對齊到 interval
    base_time = start_time.replace(minute=(start_time.minute // interval_minutes) * interval_minutes, second=0, microsecond=0)
    
    buckets = defaultdict(int)
    for dt in times:
        delta = dt - base_time
        bucket_idx = int(delta.total_seconds() // (interval_minutes * 60))
        buckets[bucket_idx] += 1
    
    print(f"\n{'='*50}")
    print(f"Time Distribution Analysis (Interval: {interval_minutes} min)")
    print(f"Keywords: {KEYWORDS}")
    print(f"{'-'*50}")
    
    max_idx = int((end_time - base_time).total_seconds() // (interval_minutes * 60))
    max_count = max(buckets.values()) if buckets else 0
    
    for i in range(max_idx + 1):
        bucket_time = base_time + timedelta(minutes=i * interval_minutes)
        time_str = bucket_time.strftime("%Y-%m-%d %H:%M")
        count = buckets[i]
        bar = "*" * count
        print(f"{time_str} | {count:>3} | {bar}")
    
    print(f"{'-'*50}")
    print(f"Total Matches: {len(matches)}")
    print(f"Time Range: {start_time} to {end_time}")

def main():
    all_matches = []
    # 遍歷所有指定的目錄
    for root_dir in SEARCH_DIRECTORIES:
        if not os.path.exists(root_dir):
            print(f"Directory not found: {root_dir}")
            continue
            
        # print(f"Searching in {root_dir}...")
        for root, dirs, files in os.walk(root_dir):
            for file in files:
                # 處理所有可能包含日誌的檔案
                if file.endswith(('.log', '.log.gz')):
                    path = os.path.join(root, file)
                    all_matches.extend(process_file(path))

    

    print(f"\nSearch complete. Total matches found: {len(all_matches)}")
    all_matches.sort(key=lambda x: x['ms'])
    for i, m in enumerate(all_matches):
        print(f"\n{'='*50}")
        print(format_parsed_data(m))
    print([m['ms'] for m in all_matches])
    
    if all_matches:
        analyze_time_distribution(all_matches, 30)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dirs", nargs='+', default=SEARCH_DIRECTORIES)
    args = parser.parse_args()
    SEARCH_DIRECTORIES = args.dirs
    main()