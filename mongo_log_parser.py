import re
from collections import defaultdict

# ==========================================
# 共用的正規表示式 (Regex Patterns)
# ==========================================
LOG_PATTERN = re.compile(
    r'(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}.\d{3}\+\d{4}) I  COMMAND\s+\[(?P<conn>\w+)\] '
    r'.*?command (?P<db_coll>[\w\.]+)\.(?P<coll>\w+) command: (?P<cmd_type>\w+) '
    r'(?:.*?keysExamined:(?P<keys>\d+))?(?:.*?docsExamined:(?P<docs>\d+))?.*?nreturned:(?P<ret>\d+) '
    r'.*? (?P<ms>\d+)ms'
)

SORT_ERROR_PATTERN = re.compile(r'Sort operation used more than the maximum 33554432 bytes of RAM')
USER_PATTERN = re.compile(r'\$impersonatedUsers: \[ \{ user: "([^"]+)"')
APP_PATTERN = re.compile(r'appName: "([^"]+)"')
DRIVER_PATTERN = re.compile(r'driver: \{ name: "([^"]+)", version: "([^"]+)"')
PLATFORM_PATTERN = re.compile(r'platform: "([^"]+)"')
OS_PATTERN = re.compile(r'\$client: \{.*?os: \{ type: "([^"]+)", name: "([^"]*)"')
MONGOS_PATTERN = re.compile(r'mongos: \{ host: "([^"]+)", client: "([^"]+)"')
NO_CURSOR_TIMEOUT_PATTERN = re.compile(r'noCursorTimeout: (true|false)')
NUM_YIELDS_PATTERN = re.compile(r'numYields:(\d+)')
BYTES_READ_PATTERN = re.compile(r'bytesRead: (\d+)')
TIME_READING_PATTERN = re.compile(r'timeReadingMicros: (\d+)')
PLAN_SUMMARY_PATTERN = re.compile(r'planSummary: (IXSCAN|COLLSCAN|COUNT_SCAN)(?: \{([^}]+)\})?')
SORT_EXTRACT_PATTERN = re.compile(r'sort: \{([^}]+)\}')


# ==========================================
# 輔助函式
# ==========================================
def is_actually_gz(filepath):
    try:
        with open(filepath, 'rb') as f:
            return f.read(2) == b'\x1f\x8b'
    except:
        return False

def find_matching_brace(s, start_idx, open_char='{', close_char='}'):
    count = 0
    found_first = False
    for i in range(start_idx, len(s)):
        if s[i] == open_char:
            count += 1
            found_first = True
        elif s[i] == close_char:
            count -= 1
            if count == 0:
                return i
    return len(s) if found_first else -1

def simplify_pattern(text):
    if not text:
        return ""
    
    # 檢查是否有 regex
    has_regex = '$regex' in text or 'regex:' in text or ('/' in text and 'Timestamp' not in text and 'UUID' not in text and 'Date' not in text and 'ObjectId' not in text)
    
    def parse_query(t):
        t = t.strip()
        if not t: return "", {}
        
        res = []
        conditions_count = defaultdict(int)
        i = 0
        while i < len(t):
            m = re.search(r'(\$?\w+):', t[i:])
            if not m: break
            
            key = m.group(1)
            val_start = i + m.end()
            
            skip_keys = {'find', 'filter', 'projection', 'sort', 'getMore', 'collection', 'lsid', 'id', 'uid', 'clusterTime', 'signature', 'hash', 'keyId', 'runtimeConstants', 'localNow', 'shardVersion', 'db', 'appName', 'lsid', '$clusterTime', '$audit', '$client', '$configServerState', 'hint', 'limit', 'skip', 'batchSize', 'ntoreturn', 'collation'}
            
            next_char_match = re.search(r'\S', t[val_start:])
            val_end = -1
            if next_char_match:
                next_char = next_char_match.group(0)
                next_char_pos = val_start + next_char_match.start()
                
                if next_char == '[':
                    val_end = find_matching_brace(t, next_char_pos, '[', ']')
                    # 如果是 array，計算裡面有幾個元素 (簡單用逗號數量 + 1 來估算，前提是格式正確)
                    array_content = t[next_char_pos+1:val_end].strip()
                    if array_content and key not in skip_keys and not key.startswith('$'):
                        # 簡單的計算，如果裡面還有嵌套的括號可能會不準，但對於一般的 $in 陣列夠用了
                        items_count = array_content.count(',') + 1 if array_content else 0
                        conditions_count[key] += items_count
                elif next_char == '{':
                    val_end = find_matching_brace(t, next_char_pos, '{', '}')
                else:
                    comma_pos = t.find(',', next_char_pos)
                    val_end = comma_pos if comma_pos != -1 else len(t)
                    if key not in skip_keys and not key.startswith('$'):
                        conditions_count[key] += 1
            else:
                val_end = len(t)
                if key not in skip_keys and not key.startswith('$'):
                    conditions_count[key] += 1

            if key not in skip_keys:
                clean_key = key.replace('$', '').upper() if key.startswith('$') else key
                if key in ['$and', '$or', '$nor', '$not']:
                    inner = t[next_char_pos+1:val_end]
                    inner_res, inner_counts = parse_query(inner)
                    for k, v in inner_counts.items():
                        conditions_count[k] += v
                    if inner_res:
                        res.append(f"{clean_key}( {inner_res} )")
                elif not key.startswith('$'):
                    res.append(clean_key)
            
            i = val_end + 1

        unique_res = []
        for r in res:
            if r not in unique_res:
                unique_res.append(r)
        return ", ".join(unique_res), conditions_count

    result, conditions_count = parse_query(text)
    if not result:
        keys = re.findall(r'(\w+):', text)
        unique_keys = []
        skip_keys = {'find', 'filter', 'projection', 'sort', 'getMore', 'collection', 'lsid', 'id', 'uid', 'clusterTime', 'signature', 'hash', 'keyId', 'runtimeConstants', 'localNow', 'shardVersion', 'db', 'appName', 'lsid', 'hint', 'limit', 'skip', 'batchSize', 'ntoreturn', 'collation'}
        for k in keys:
            if k not in unique_keys and k not in skip_keys:
                unique_keys.append(k)
            if k not in skip_keys:
                conditions_count[k] += 1
        result = ", ".join(unique_keys)

    if has_regex:
        result += " [REGEX]"
    return result, dict(conditions_count)

def get_query_pattern(line):
    orig_match = re.search(r'originatingCommand: \{', line)
    cmd_match = re.search(r'command: \w+ \{', line)
    
    target_start = -1
    if orig_match:
        target_start = orig_match.start() + len('originatingCommand: ') - 1
    elif cmd_match:
        target_start = line.find('{', cmd_match.start())
        
    if target_start == -1:
        return "N/A", {}
        
    full_command = line[target_start:]
    end_pos = find_matching_brace(full_command, 0)
    if end_pos != -1:
        cmd_text = full_command[1:end_pos]
    else:
        cmd_text = full_command[1:]

    filter_match = re.search(r'filter: \s*\{', cmd_text)
    if filter_match:
        f_start = filter_match.start() + len('filter: ') - 1
        f_text = cmd_text[f_start:]
        f_end = find_matching_brace(f_text, 0)
        if f_end != -1:
            return simplify_pattern(f_text[1:f_end])
        else:
            return simplify_pattern(f_text[1:])
    
    return simplify_pattern(cmd_text)

# ==========================================
# 核心解析邏輯
# ==========================================
def parse_log_line(line):
    """解析單行 MongoDB 日誌，並回傳字典型態的解析結果"""
    match = LOG_PATTERN.search(line)
    if not match:
        return None
        
    data = match.groupdict()
    
    # 提取額外資訊
    user_match = USER_PATTERN.search(line)
    app_match = APP_PATTERN.search(line)
    driver_match = DRIVER_PATTERN.search(line)
    platform_match = PLATFORM_PATTERN.search(line)
    os_match = OS_PATTERN.search(line)
    mongos_match = MONGOS_PATTERN.search(line)
    no_timeout_match = NO_CURSOR_TIMEOUT_PATTERN.search(line)
    yields_match = NUM_YIELDS_PATTERN.search(line)
    bytes_match = BYTES_READ_PATTERN.search(line)
    time_reading_match = TIME_READING_PATTERN.search(line)
    plan_match = PLAN_SUMMARY_PATTERN.search(line)
    sort_match = SORT_EXTRACT_PATTERN.search(line)

    if plan_match:
        plan_type = plan_match.group(1)
        plan_index = plan_match.group(2).strip() if plan_match.group(2) else ""
        plan_summary = f"{plan_type} {plan_index}" if plan_index else plan_type
    else:
        plan_summary = "N/A"

    docs_examined = int(data['docs']) if data.get('docs') else 0
    nreturned = int(data['ret'])

    res = {
        'ts': data['ts'],
        'conn': data['conn'],
        'coll': f"{data['db_coll']}.{data['coll']}",
        'cmd_type': data['cmd_type'],
        'ms': int(data['ms']),
        'keys': int(data['keys']) if data.get('keys') else 0,
        'docs': docs_examined,
        'ret': nreturned,
        'ratio': docs_examined / (nreturned if nreturned > 0 else 1),
        'user': user_match.group(1) if user_match else "unknown",
        'app': app_match.group(1) if app_match else "",
        'driver': f"{driver_match.group(1)} {driver_match.group(2)}" if driver_match else "",
        'platform': platform_match.group(1) if platform_match else "",
        'os': f"{os_match.group(1)} {os_match.group(2)}" if os_match else "",
        'mongos_host': mongos_match.group(1) if mongos_match else "",
        'client_ip': mongos_match.group(2) if mongos_match else "",
        'no_cursor_timeout': no_timeout_match.group(1) == "true" if no_timeout_match else False,
        'num_yields': int(yields_match.group(1)) if yields_match else 0,
        'bytes_read': int(bytes_match.group(1)) if bytes_match else 0,
        'time_reading_micros': int(time_reading_match.group(1)) if time_reading_match else 0,
        'plan': plan_summary,
        'has_sort': bool(sort_match),
        'sort_pattern': sort_match.group(1).strip() if sort_match else ""
    }

    res['pattern'], res['conditions_count'] = get_query_pattern(line)

    return res
