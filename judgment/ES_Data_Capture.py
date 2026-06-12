import os
import re
import json
import requests
import demjson3

# =========================
# CONFIG
# =========================

KIBANA_URL = "http://23.21.152.52:5601/app/dev_tools#/console"
USERNAME = "sukreet"
PASSWORD = "Sukreet@123#" # Read only access to ES, no access to Kibana UI
USER_JS_FILE = r"D:\ai-search-testing\testData\user.js"
OUTPUT_FILE = r"D:\ai-search-testing\output\updated_users.json"
SEARCH_URL = "http://23.21.152.52:9200/opps1/_search"

# =========================
# STEP 2: READ JS FILE
# =========================

def load_users_from_js():
    with open(USER_JS_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    content = re.sub(r"exports\.users\s*=\s*", "", content).strip()
    if content.endswith(";"): content = content[:-1]
    return demjson3.decode(content)

# =========================
# STEP 3: BUILD ES QUERY
# =========================

def build_query(keyword):
    return {"size": 20, "_source": ["im_doc_title"], "query": {"bool": {"must": [{"query_string": {"query": keyword, "default_field": "im_doc_title", "default_operator": "OR"}}], "filter": [{"term": {"im_doc_status": "ACTIVE"}}, {"terms": {"im_doc_type": ["Pre-Bid Notification", "Bid Notification"]}}]}}}

# =========================
# STEP 4: FETCH ES TITLES
# =========================

def fetch_titles(keyword):
    query = build_query(keyword)
    response = requests.post(SEARCH_URL, auth=(USERNAME, PASSWORD), json=query)
    if response.status_code != 200:
        print(f"ERROR for keyword: {keyword}")
        print(response.text)
        return []
    data = response.json()
    titles = []
    for hit in data.get("hits", {}).get("hits", []):
        title = hit.get("_source", {}).get("im_doc_title")
        if title: titles.append(title)
    return list(dict.fromkeys(titles))

# =========================
# STEP 5: UPDATE JSON
# =========================

def update_users(users):
    for segment in users.values():
        for group in segment.values():
            for user in group:
                keyword = user.get("keyword")
                print(f"Fetching: {keyword}")
                titles = fetch_titles(keyword)
                user["esTitles"] = titles
    return users

# =========================
# STEP 6: SAVE OUTPUT
# =========================

def save_output(data):
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

# =========================
# MAIN
# =========================

def main():
    print("Logging into Kibana...")
    print("Loading user.js...")
    users = load_users_from_js()
    print("Fetching ES titles...")
    updated_users = update_users(users)
    print("Saving output...")
    save_output(updated_users)
    print("DONE")

if __name__ == "__main__": main()