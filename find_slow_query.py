import gzip
import os
import json
from collections import defaultdict
import argparse
from mongo_log_parser import parse_log_line, is_actually_gz, SORT_ERROR_PATTERN, SORT_ERROR_PATTERN

# 設定日誌資料夾路徑
SEARCH_DIRECTORIES = ['./data']

def analyze_logs():
    slow_queries = []
    sort_errors = defaultdict(int)
    
    log_files = []
    for d in SEARCH_DIRECTORIES:
        if os.path.exists(d):
            for f in os.listdir(d):
                if f.endswith('.gz') or f.endswith('.log'):
                    log_files.append(os.path.join(d, f))
    
    if not log_files:
        print("未找到任何日誌檔案。")
        return

    print(f"正在分析 {len(log_files)} 個日誌檔案...")

    for filepath in log_files:
        filename = os.path.basename(filepath)
        cache_filepath = filepath + '_done.json'
        
        if os.path.exists(cache_filepath):
            print(f"從快取讀取 {filename}...")
            try:
                with open(cache_filepath, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    slow_queries.extend(cache_data.get('slow_queries', []))
                    for coll, count in cache_data.get('sort_errors', {}).items():
                        sort_errors[coll] += count
                continue
            except Exception as e:
                print(f"讀取快取失敗 {cache_filepath}: {e}，重新解析...")

        file_slow_queries = []
        file_sort_errors = defaultdict(int)

        opener = gzip.open if filename.endswith('.gz') and is_actually_gz(filepath) else open
        
        with opener(filepath, 'rt', encoding='utf-8', errors='ignore') as f:
            total_lines = f.readlines()
            for i, line in enumerate(total_lines):
                if i % 100 == 0:
                    print(f"\r正在處理 {filename}: {i} / {len(total_lines)}", end='', flush=True)
                
                # 檢查是否有排序溢位
                if SORT_ERROR_PATTERN.search(line):
                    import re
                    db_match = re.search(r'command ([\w\.]+)\.([\w\.]+)', line)
                    coll_name = db_match.group(0) if db_match else "unknown"
                    sort_errors[coll_name] += 1
                    file_sort_errors[coll_name] += 1

                parsed_data = parse_log_line(line)
                if parsed_data and parsed_data['ms'] > 50:
                    slow_queries.append(parsed_data)
                    file_slow_queries.append(parsed_data)
                    
            print() # 換行避免進度條被覆蓋
            
        try:
            with open(cache_filepath, 'w', encoding='utf-8') as f:
                json.dump({
                    'slow_queries': file_slow_queries,
                    'sort_errors': dict(file_sort_errors)
                }, f, ensure_ascii=False)
        except Exception as e:
            print(f"寫入快取失敗 {cache_filepath}: {e}")
            
    display_results(slow_queries, sort_errors)

def display_results(slow_queries, sort_errors):
    print(" 🐢 前 50 名最慢查詢 (Top 50 Slowest Queries)")
    print("="*80)
    top_slow = sorted(slow_queries, key=lambda x: x['ms'], reverse=True)[:100]
    for i, q in enumerate(top_slow, 1):
        # if 'REGEX' in q.get('pattern', 'N/A'):
        #     continue
        app_info = f" [{q['app']}]" if q.get('app') else ""
        timeout_warning = " ⚠️ NO_TIMEOUT" if q.get('no_cursor_timeout') else ""
        bytes_gb = q.get('bytes_read', 0) / (1024**3)
        time_reading_sec = q.get('time_reading_micros', 0) / 1_000_000
        
        print(f"\n#{i} {q['ts']} | {q['ms']:>7}ms | {q['coll']}")
        print(f"   Pattern: {q.get('pattern', 'N/A')}")
        print(f"   Plan: {q.get('plan', 'N/A')}")
        print(f"   Sort: {q.get('sort_pattern', 'Unknown') if q.get('has_sort') else 'No Sort'}")
        print(f"   User: {q.get('user', 'unknown')}{app_info} | Driver: {q.get('driver', 'N/A')} | Platform: {q.get('platform', 'N/A')}")
        print(f"   Client: {q.get('client_ip', 'N/A')} -> {q.get('mongos_host', 'N/A')}")
        print(f"   Stats: keys={q['keys']:,} | docs={q['docs']:,} | ret={q['ret']:,} | ratio={q['ratio']:.1f}")
        print(f"   IO: bytesRead={bytes_gb:.2f}GB | timeReading={time_reading_sec:.2f}s | yields={q.get('num_yields', 0):,}{timeout_warning}")

    print("\n" + "="*80)
    # print have regex number / total number
    print(f"Have regex number: {len([q for q in top_slow if 'REGEX' in q.get('pattern', 'N/A')])} / Total number: {len(top_slow)}")
    print(f"Have sort number: {len([q for q in top_slow if q.get('has_sort')])} / Total number: {len(top_slow)}")
    print(f"consume time range: {top_slow[0]['ms']} to {top_slow[-1]['ms']}")
    print(f"all users: {(set([q.get('user', 'unknown') for q in top_slow]))}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dirs", nargs='+', default=SEARCH_DIRECTORIES)

    args = parser.parse_args()

    SEARCH_DIRECTORIES = args.dirs
    analyze_logs()

