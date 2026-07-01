import os
import re
import json
import math
import time
from datetime import datetime

import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI

from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter


# =========================================================
# LOAD ENV
# =========================================================

load_dotenv()

ENVIRONMENT = os.getenv("TEST_ENV", "UAT").upper()
TESTER = os.getenv("TESTER", "Sukreet")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "gpt-4.1")

INPUT_RESULTS_JSON = os.getenv(
    "INPUT_RESULTS_JSON",
    r"D:\ai-search-testing\output\aProcureOutputFolder\aprocure_non_rag_actual_results.json"
)

EXPANDED_QUERY_JSON = os.getenv(
    "EXPANDED_QUERY_JSON",
    os.path.join(os.path.dirname(INPUT_RESULTS_JSON), "expanded_queries.json")
)

# EXPANDED_QUERY_JSON can point to either:
# 1. expanded_queries.json
# 2. All_logs_AgenticAI.log

OUTPUT_FOLDER = os.path.dirname(INPUT_RESULTS_JSON)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

FINAL_REPORT = os.path.join(
    OUTPUT_FOLDER,
    f"AProcure_Elastic_Search_Relevancy_NDCG10_Report_{timestamp}.xlsx"
)


# =========================================================
# CONFIG
# =========================================================

NDCG_PASS_THRESHOLD = 0.75
NDCG_HARD_STOP_THRESHOLD = 0.60
MRR_PASS_THRESHOLD = 0.70

SCORING_LIMIT = 10

MAX_DESCRIPTION_CHARS_FOR_LLM = 2500
MAX_RESULT_TEXT_CHARS_FOR_EXCEL = 2500
MAX_EXPANDED_QUERY_CHARS_FOR_EXCEL = 2500
MAX_OBSERVATION_CHARS_FOR_EXCEL = 7000


# =========================================================
# OPENAI CLIENT
# =========================================================

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not OPENAI_API_KEY:
    raise ValueError(
        "OPENAI_API_KEY is missing. Run: set OPENAI_API_KEY=your_api_key"
    )

client = OpenAI(api_key=OPENAI_API_KEY)


# =========================================================
# BASIC HELPERS
# =========================================================

def normalize_text(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_key(value):
    value = normalize_text(value).lower()
    value = re.sub(r"\s+", " ", value)
    return value


def excel_safe_text(value, limit=2500):
    value = normalize_text(value)

    if len(value) <= limit:
        return value

    return value[:limit] + " ...[truncated for Excel]"


def load_json_file(file_path, required=True):
    if not file_path:
        if required:
            raise FileNotFoundError("File path is empty")
        return None

    if not os.path.exists(file_path):
        if required:
            raise FileNotFoundError(f"File not found: {file_path}")
        return None

    if os.path.getsize(file_path) == 0:
        if required:
            raise ValueError(f"File is empty: {file_path}")
        return None

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON file: {file_path}\n{error}")



def extract_json_objects_from_log_text(text):
    """
    Extract valid JSON objects from mixed application logs.

    This handles logs like:
    INFO...
    {
      "expandedQuery": [...]
    }
    INFO...
    {
      "keyword": "IT service",
      "location": [...]
    }
    """

    objects = []
    start = None
    depth = 0
    in_string = False
    escape = False

    for index, char in enumerate(text):
        if start is None:
            if char == "{":
                start = index
                depth = 1
                in_string = False
                escape = False
            continue

        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1

            if depth == 0:
                block = text[start:index + 1]
                start = None

                try:
                    parsed = json.loads(block)
                    if isinstance(parsed, dict):
                        objects.append(parsed)
                except Exception:
                    pass

    return objects


def load_json_or_log_objects(file_path, required=False):
    """
    Reads either:
    1. Normal JSON file
    2. Mixed .log file containing JSON blocks
    """

    if not file_path or not os.path.exists(file_path):
        if required:
            raise FileNotFoundError(f"File not found: {file_path}")
        return None

    if os.path.getsize(file_path) == 0:
        if required:
            raise ValueError(f"File is empty: {file_path}")
        return None

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    try:
        return json.loads(text)
    except Exception:
        objects = extract_json_objects_from_log_text(text)

        if objects:
            print(f"Parsed JSON blocks from log file: {len(objects)}")
            return objects

        if required:
            raise ValueError(f"File is neither valid JSON nor parseable log JSON: {file_path}")

        return None


def normalize_location(item):
    selected_location = normalize_text(item.get("selectedLocation"))
    input_location = normalize_text(item.get("inputLocation"))

    if selected_location:
        return selected_location

    if input_location:
        return input_location

    return "None"


def get_segment_name(test_case):
    test_case = normalize_text(test_case).upper()

    if test_case.startswith("S1"):
        return "S1 Cold Start"

    if test_case.startswith("S2"):
        return "S2 Single Persona"

    if test_case.startswith("S3"):
        return "S3 Multi-Persona"

    if test_case.startswith("S4"):
        return "S4 Rich Persona"

    if test_case.startswith("S5"):
        return "S5 Subscriber"

    return "Unknown"


def get_segment_key(test_case):
    test_case = normalize_text(test_case).upper()

    if test_case.startswith("S1"):
        return "S1"

    if test_case.startswith("S2"):
        return "S2"

    if test_case.startswith("S3"):
        return "S3"

    if test_case.startswith("S4"):
        return "S4"

    if test_case.startswith("S5"):
        return "S5"

    return "UNKNOWN"


# =========================================================
# EXPANDED QUERY HANDLING
# =========================================================

def normalize_expanded_query_item(item):
    # Format:
    # "cleaning services"
    if isinstance(item, str):
        return {
            "keyword": item.strip(),
            "relevance": None
        }

    # Format:
    # ["cleaning services", 0.90]
    if isinstance(item, list):
        return {
            "keyword": str(item[0]).strip() if len(item) > 0 else "",
            "relevance": item[1] if len(item) > 1 else None
        }

    # Format:
    # { "keyword": "cleaning services", "relevance": 0.90 }
    if isinstance(item, dict):
        return {
            "keyword": normalize_text(
                item.get("keyword") or
                item.get("query") or
                item.get("term") or
                item.get("value")
            ),
            "relevance": item.get("relevance")
        }

    return {
        "keyword": normalize_text(item),
        "relevance": None
    }


def load_expanded_query_map(file_path):
    """
    Supported expanded_queries.json formats:

    Recommended format:
    [
      {
        "keyword": "janitorial services",
        "expandedQuery": [
          { "keyword": "janitorial services", "relevance": 1.0 },
          { "keyword": "cleaning services", "relevance": 0.9 }
        ]
      }
    ]

    Short format:
    {
      "janitorial services": [
        ["janitorial services", 1.0],
        ["cleaning services", 0.9]
      ]
    }

    Duplicate original keywords are merged automatically.
    Duplicate expanded terms keep the highest relevance.
    """

    if not file_path or not os.path.exists(file_path):
        print(f"WARNING: Expanded query file not found: {file_path}")
        print("WARNING: LLM will judge using original keyword only.")
        return {}

    if os.path.getsize(file_path) == 0:
        print(f"WARNING: Expanded query file is empty: {file_path}")
        print("WARNING: LLM will judge using original keyword only.")
        return {}

    data = load_json_or_log_objects(file_path, required=False)

    if not data:
        print(f"WARNING: Expanded query file has no usable data: {file_path}")
        print("WARNING: LLM will judge using original keyword only.")
        return {}

    expanded_map = {}

    def add_expanded_terms(original_keyword, expanded_query):
        original_keyword_key = normalize_key(original_keyword)

        if not original_keyword_key:
            return

        if original_keyword_key not in expanded_map:
            expanded_map[original_keyword_key] = {}

        for item in expanded_query:
            normalized_item = normalize_expanded_query_item(item)

            display_keyword = normalize_text(normalized_item.get("keyword"))
            term_key = normalize_key(display_keyword)

            if not term_key:
                continue

            relevance = normalized_item.get("relevance")

            try:
                relevance = float(relevance)
            except Exception:
                relevance = None

            existing = expanded_map[original_keyword_key].get(term_key)

            if existing is None:
                expanded_map[original_keyword_key][term_key] = {
                    "keyword": display_keyword,
                    "relevance": relevance
                }
            else:
                existing_relevance = existing.get("relevance")

                if existing_relevance is None and relevance is not None:
                    expanded_map[original_keyword_key][term_key] = {
                        "keyword": display_keyword,
                        "relevance": relevance
                    }
                elif relevance is not None and existing_relevance is not None and relevance > existing_relevance:
                    expanded_map[original_keyword_key][term_key] = {
                        "keyword": display_keyword,
                        "relevance": relevance
                    }

    # If Dev wraps map under expandedQueryMap
    if isinstance(data, dict) and isinstance(data.get("expandedQueryMap"), dict):
        data = data["expandedQueryMap"]

    # Format 1:
    # normal array OR parsed log JSON blocks
    if isinstance(data, list):
        last_extracted_keyword = ""

        for row in data:
            if not isinstance(row, dict):
                continue

            expanded_query = (
                row.get("expandedQuery") or
                row.get("expanded_query") or
                row.get("terms") or
                row.get("expandedTerms") or
                []
            )

            # This is an /extract-keyword-location response from log
            if not expanded_query:
                possible_keyword = normalize_text(
                    row.get("keyword") or
                    row.get("query") or
                    row.get("inputKeyword") or
                    row.get("originalKeyword")
                )

                if possible_keyword:
                    last_extracted_keyword = possible_keyword

                continue

            # This is a /query/intelligence response from log or standard JSON row
            original_keyword = normalize_text(
                row.get("keyword") or
                row.get("query") or
                row.get("inputKeyword") or
                row.get("originalKeyword")
            )

            first_expanded_keyword = ""

            if isinstance(expanded_query, list) and expanded_query:
                first_item = normalize_expanded_query_item(expanded_query[0])
                first_expanded_keyword = normalize_text(first_item.get("keyword"))

            keys_to_add = []

            if original_keyword:
                keys_to_add.append(original_keyword)

            if last_extracted_keyword:
                keys_to_add.append(last_extracted_keyword)

            if first_expanded_keyword:
                keys_to_add.append(first_expanded_keyword)

            # Remove duplicate keys
            unique_keys = []
            seen_keys = set()

            for key in keys_to_add:
                key_norm = normalize_key(key)

                if key_norm and key_norm not in seen_keys:
                    unique_keys.append(key)
                    seen_keys.add(key_norm)

            for key in unique_keys:
                if isinstance(expanded_query, list):
                    add_expanded_terms(key, expanded_query)

            last_extracted_keyword = ""

    # Format 2:
    # direct object mapping keyword -> expanded terms
    elif isinstance(data, dict):
        for original_keyword, expanded_query in data.items():
            if isinstance(expanded_query, list):
                add_expanded_terms(original_keyword, expanded_query)

            elif isinstance(expanded_query, dict):
                nested_terms = (
                    expanded_query.get("expandedQuery") or
                    expanded_query.get("expanded_query") or
                    expanded_query.get("terms") or
                    []
                )

                if isinstance(nested_terms, list):
                    add_expanded_terms(original_keyword, nested_terms)

    final_map = {}

    for original_keyword_key, terms_dict in expanded_map.items():
        terms = list(terms_dict.values())

        terms = sorted(
            terms,
            key=lambda x: x.get("relevance") if x.get("relevance") is not None else 0,
            reverse=True
        )

        final_map[original_keyword_key] = terms

    print(f"Loaded expanded query keywords: {len(final_map)}")

    return final_map


def split_query_terms(query):
    """
    Splits OR/AND queries into individual searchable terms.
    Example:
    it services OR project management OR consulting
    """

    query = normalize_text(query)

    if not query:
        return []

    parts = re.split(r"\s+\bOR\b\s+|\s+\bAND\b\s+|[,;|]+", query, flags=re.IGNORECASE)

    clean_parts = []

    for part in parts:
        part = normalize_text(part)

        if part:
            clean_parts.append(part)

    return clean_parts


def merge_expanded_terms(term_groups):
    merged = {}

    for terms in term_groups:
        for item in terms:
            normalized_item = normalize_expanded_query_item(item)
            term_key = normalize_key(normalized_item.get("keyword"))

            if not term_key:
                continue

            relevance = normalized_item.get("relevance")

            try:
                relevance = float(relevance)
            except Exception:
                relevance = None

            existing = merged.get(term_key)

            if existing is None:
                merged[term_key] = {
                    "keyword": normalized_item.get("keyword"),
                    "relevance": relevance
                }
            else:
                existing_relevance = existing.get("relevance")

                if existing_relevance is None and relevance is not None:
                    merged[term_key] = {
                        "keyword": normalized_item.get("keyword"),
                        "relevance": relevance
                    }
                elif relevance is not None and existing_relevance is not None and relevance > existing_relevance:
                    merged[term_key] = {
                        "keyword": normalized_item.get("keyword"),
                        "relevance": relevance
                    }

    final_terms = list(merged.values())

    final_terms = sorted(
        final_terms,
        key=lambda x: x.get("relevance") if x.get("relevance") is not None else 0,
        reverse=True
    )

    return final_terms


def get_expanded_query_for_case(item, expanded_map):
    inline_expanded = item.get("expandedQuery") or item.get("expanded_query")

    if isinstance(inline_expanded, list):
        return [normalize_expanded_query_item(x) for x in inline_expanded]

    keyword = normalize_text(item.get("keyword"))
    query = normalize_text(item.get("query"))

    keyword_key = normalize_key(keyword)
    query_key = normalize_key(query)
    test_case_key = normalize_key(item.get("testCase"))

    # 1. Exact match by Playwright keyword
    if keyword_key in expanded_map:
        return expanded_map[keyword_key]

    # 2. Exact match by query field, if present
    if query_key in expanded_map:
        return expanded_map[query_key]

    # 3. OR/AND query support
    # Example keyword:
    # it services OR project management OR consulting OR web capturing OR web development
    term_groups = []

    for term in split_query_terms(keyword):
        term_key = normalize_key(term)

        if term_key in expanded_map:
            term_groups.append(expanded_map[term_key])

    if term_groups:
        return merge_expanded_terms(term_groups)

    # 4. Safe contains fallback.
    # Do not use this for generic words because "services" would match everything.
    generic_terms = {"service", "services", "work", "works", "project", "projects"}

    for map_key, terms in expanded_map.items():
        if not map_key or map_key in generic_terms:
            continue

        if len(map_key) < 4:
            continue

        if map_key in keyword_key:
            return terms

    for map_key, terms in expanded_map.items():
        if keyword_key in generic_terms:
            continue

        if len(keyword_key) < 4:
            continue

        if keyword_key and keyword_key in map_key:
            return terms

    # 5. Test case fallback, only if someone supplied TC keys
    if test_case_key in expanded_map:
        return expanded_map[test_case_key]

    print(f"WARNING: No expanded query found for keyword: {item.get('keyword')}")
    return []


# =========================================================
# RESULT EXTRACTION
# =========================================================

def get_top_results(item, limit=10):
    """
    Expected Playwright output:
    top10Results: [
      { "rank": 1, "title": "...", "description": "..." }
    ]
    """

    top_results = item.get("top10Results") or []
    clean_results = []

    for index, result in enumerate(top_results[:limit], start=1):
        if not isinstance(result, dict):
            continue

        title = normalize_text(result.get("title"))
        description = normalize_text(result.get("description"))

        if not title and not description:
            continue

        clean_results.append({
            "rank": result.get("rank") or index,
            "title": title,
            "description": description
        })

    return clean_results


def is_no_result_case(item, top_results):
    if item.get("noResultFound") is True:
        return True

    if normalize_text(item.get("status")).lower() == "failed":
        return True

    try:
        if int(item.get("resultCount", -1)) == 0:
            return True
    except Exception:
        pass

    if not top_results:
        return True

    return False


def build_result_text_for_excel(result):
    title = normalize_text(result.get("title"))
    description = normalize_text(result.get("description"))

    if description:
        return excel_safe_text(
            f"{title}\n\nDescription: {description}",
            limit=MAX_RESULT_TEXT_CHARS_FOR_EXCEL
        )

    return excel_safe_text(title, limit=MAX_RESULT_TEXT_CHARS_FOR_EXCEL)


def build_result_for_llm(result):
    title = normalize_text(result.get("title"))
    description = excel_safe_text(
        result.get("description"),
        limit=MAX_DESCRIPTION_CHARS_FOR_LLM
    )

    return {
        "rank": result.get("rank"),
        "title": title,
        "description": description
    }


# =========================================================
# METRICS
# =========================================================

def safe_score(value):
    try:
        score = int(value)
    except Exception:
        score = 0

    if score < 0:
        return 0

    if score > 3:
        return 3

    return score


def calculate_ndcg_at_10(scores, available_count=None):
    """
    NDCG@10 based on available results only.

    Example:
    If only 1 result is available and it scores 3,
    NDCG@10 should be 1.0, not HARD STOP.
    """

    if available_count is None:
        available_count = len(scores)

    try:
        available_count = int(available_count)
    except Exception:
        available_count = len(scores)

    available_count = min(max(available_count, 1), 10)

    evaluated_scores = list(scores[:available_count])

    while len(evaluated_scores) < available_count:
        evaluated_scores.append(0)

    dcg = 0

    for index, relevance in enumerate(evaluated_scores):
        dcg += relevance / math.log2(index + 2)

    ideal_scores = [3] * available_count

    idcg = 0

    for index, relevance in enumerate(ideal_scores):
        idcg += relevance / math.log2(index + 2)

    if idcg == 0:
        return 0

    return round(dcg / idcg, 4)


def calculate_mrr(scores):
    for index, score in enumerate(scores):
        if score >= 2:
            return round(1 / (index + 1), 4)

    return 0


def get_go_no_go(ndcg):
    if ndcg < NDCG_HARD_STOP_THRESHOLD:
        return "HARD STOP"

    if ndcg >= NDCG_PASS_THRESHOLD:
        return "PASS"

    return "REVIEW"


def dashboard_status_for_ndcg(value, pass_threshold=0.75):
    try:
        value = float(value)
    except Exception:
        value = 0

    if value >= pass_threshold:
        return "PASS"

    if value < NDCG_HARD_STOP_THRESHOLD:
        return "HARD STOP"

    return "REVIEW"


def dashboard_status_for_mrr(value):
    try:
        value = float(value)
    except Exception:
        value = 0

    if value >= MRR_PASS_THRESHOLD:
        return "PASS"

    if value < NDCG_HARD_STOP_THRESHOLD:
        return "HARD STOP"

    return "REVIEW"


# =========================================================
# LLM JUDGE
# =========================================================

def evaluate_case_with_llm(
    test_case,
    query,
    location,
    search_category,
    priority,
    expanded_query,
    top_results
):
    llm_results = [build_result_for_llm(x) for x in top_results[:SCORING_LIMIT]]

    prompt = f"""
You are an enterprise procurement search relevance judge.

You are judging AProcure Elastic search results.

Score each result independently from 0 to 3.

RELEVANCE SCALE:
0 = Not Relevant
Result is completely unrelated to the query and procurement intent.

1 = Marginally Relevant
Result is loosely related, but the user would likely not click, save, or act on it.

2 = Relevant
Result is clearly related to the query and matches the user's procurement intent.

3 = Highly Relevant
Excellent match. Result is directly about the requested product/service/work and the user would likely click, save, or act on it.

IMPORTANT JUDGING RULES:
1. Judge each result mainly against the original search keyword/search intent. Expanded query terms are also main context for judging relevance.
2. Use title + description + expanded query together. Give 3 only when the result clearly matches the query intent; give 2 for a clear but partial, broader, or narrower match; give 1 for weak/generic match; give 0 for unrelated result.
3. Return JSON only. No markdown.

TEST CASE:
{test_case}

SEARCH CATEGORY:
{search_category}

PRIORITY:
{priority}

ORIGINAL QUERY:
{query}

LOCATION:
{location}

EXPANDED QUERY:
{json.dumps(expanded_query, indent=2, ensure_ascii=False)}

RESULTS TO JUDGE:
{json.dumps(llm_results, indent=2, ensure_ascii=False)}

Return this strict JSON shape:

{{
  "scores": [
    {{
      "rank": 1,
      "score": 0,
      "observation": "Short reason"
    }},
    {{
      "rank": 2,
      "score": 0,
      "observation": "Short reason"
    }}
  ],
  "case_observation": "Overall short observation for this test case"
}}
"""

    for attempt in range(1, 4):
        try:
            response = client.chat.completions.create(
                model=JUDGE_MODEL,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            content = response.choices[0].message.content
            data = json.loads(content)

            if not isinstance(data, dict):
                raise ValueError("LLM response is not a JSON object")

            return data

        except Exception as error:
            print(f"LLM judge failed for {test_case}, attempt {attempt}: {error}")

            if attempt < 3:
                time.sleep(3)

    fallback_scores = []

    for result in top_results[:SCORING_LIMIT]:
        fallback_scores.append({
            "rank": result.get("rank"),
            "score": 0,
            "observation": "LLM evaluation failed"
        })

    return {
        "scores": fallback_scores,
        "case_observation": "LLM evaluation failed"
    }


def normalize_llm_scores(llm_result, top_results):
    score_by_rank = {}
    raw_scores = llm_result.get("scores") or []

    if isinstance(raw_scores, list):
        for score_item in raw_scores:
            if not isinstance(score_item, dict):
                continue

            rank = score_item.get("rank")
            score = safe_score(score_item.get("score"))
            observation = normalize_text(score_item.get("observation"))

            try:
                rank = int(rank)
            except Exception:
                continue

            score_by_rank[rank] = {
                "score": score,
                "observation": observation
            }

    final_scores = []
    final_observations = []

    for index, result in enumerate(top_results[:SCORING_LIMIT], start=1):
        rank = int(result.get("rank") or index)
        matched_score = score_by_rank.get(rank) or score_by_rank.get(index)

        if matched_score:
            final_scores.append(matched_score["score"])
            final_observations.append(f"R{index}: {matched_score['observation']}")
        else:
            final_scores.append(0)
            final_observations.append(f"R{index}: Missing LLM score")

    while len(final_scores) < SCORING_LIMIT:
        final_scores.append(0)

    return final_scores[:SCORING_LIMIT], final_observations


# =========================================================
# EXCEL STYLING
# =========================================================

def style_workbook(writer, report_df, summary_df):
    workbook = writer.book
    scoring_sheet = writer.sheets["Scoring Log"]
    dashboard_sheet = writer.sheets["Dashboard"]

    DARK_BLUE = PatternFill(start_color="17365D", end_color="17365D", fill_type="solid")
    LIGHT_BLUE = PatternFill(start_color="D9EAF7", end_color="D9EAF7", fill_type="solid")
    APROCURE_GREEN = PatternFill(start_color="274E13", end_color="274E13", fill_type="solid")
    THRESHOLD_BROWN = PatternFill(start_color="9C5700", end_color="9C5700", fill_type="solid")
    STATUS_RED = PatternFill(start_color="8B000F", end_color="8B000F", fill_type="solid")

    PASS_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    REVIEW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
    HARD_STOP_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

    WHITE_FONT = Font(color="FFFFFF", bold=True)
    TITLE_FONT = Font(color="FFFFFF", bold=True, size=14)

    THIN = Side(border_style="thin", color="C9C9C9")
    BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

    scoring_sheet.sheet_view.showGridLines = False
    dashboard_sheet.sheet_view.showGridLines = False

    # Scoring Log title
    scoring_sheet.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=scoring_sheet.max_column
    )

    scoring_sheet.cell(row=1, column=1).value = "Scoring Log — AProcure Elastic Result Entry & LLM Judging"
    scoring_sheet.cell(row=1, column=1).fill = DARK_BLUE
    scoring_sheet.cell(row=1, column=1).font = TITLE_FONT
    scoring_sheet.cell(row=1, column=1).alignment = Alignment(horizontal="center", vertical="center")

    scoring_sheet.merge_cells(
        start_row=2,
        start_column=1,
        end_row=2,
        end_column=scoring_sheet.max_column
    )

    scoring_sheet.cell(row=2, column=1).value = (
        "Relevance Scale: 0 Not Relevant | 1 Marginal | 2 Relevant | 3 Highly Relevant | "
        "NDCG@10 Target ≥ 0.75 | HARD STOP < 0.60"
    )
    scoring_sheet.cell(row=2, column=1).fill = LIGHT_BLUE
    scoring_sheet.cell(row=2, column=1).font = Font(color="003366", bold=False)

    # Dashboard title
    dashboard_sheet.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=dashboard_sheet.max_column
    )

    dashboard_sheet.cell(row=1, column=1).value = "Search Comparison Dashboard — Go / No-Go Decision"
    dashboard_sheet.cell(row=1, column=1).fill = DARK_BLUE
    dashboard_sheet.cell(row=1, column=1).font = Font(color="FFFFFF", bold=True, size=16)
    dashboard_sheet.cell(row=1, column=1).alignment = Alignment(horizontal="center", vertical="center")

    dashboard_sheet.merge_cells(
        start_row=2,
        start_column=1,
        end_row=2,
        end_column=dashboard_sheet.max_column
    )

    dashboard_sheet.cell(row=2, column=1).value = (
        "AProcure Elastic only | Target: NDCG@10 ≥ 0.75 | Hard Stop: < 0.60 | MRR ≥ 0.70"
    )
    dashboard_sheet.cell(row=2, column=1).fill = LIGHT_BLUE
    dashboard_sheet.cell(row=2, column=1).font = Font(color="003366", bold=False)

    # Header styling
    for cell in scoring_sheet[4]:
        cell.fill = DARK_BLUE
        cell.font = WHITE_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER

    for cell in dashboard_sheet[4]:
        header = normalize_text(cell.value)

        if header == "AProcure Elastic":
            cell.fill = APROCURE_GREEN
        elif header == "Threshold":
            cell.fill = THRESHOLD_BROWN
        elif header == "Status / Notes":
            cell.fill = STATUS_RED
        else:
            cell.fill = DARK_BLUE

        cell.font = WHITE_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER

    # Freeze panes and filters
    scoring_sheet.freeze_panes = "A5"
    dashboard_sheet.freeze_panes = "A5"

    scoring_sheet.auto_filter.ref = scoring_sheet.dimensions
    dashboard_sheet.auto_filter.ref = dashboard_sheet.dimensions

    # Widths
    for col_idx in range(1, scoring_sheet.max_column + 1):
        col_letter = get_column_letter(col_idx)
        header = normalize_text(scoring_sheet.cell(row=4, column=col_idx).value)

        if header in ["TC ID", "Date"]:
            width = 14
        elif header.startswith("Score "):
            width = 10
        elif header in ["Segment", "Search Category", "Location", "Winner", "Execution Status"]:
            width = 24
        elif header in ["AProcure Elastic NDCG@10", "AProcure Elastic MRR"]:
            width = 22
        elif header.startswith("AProcure Elastic R") and header.endswith("Title"):
            width = 38
        elif header.startswith("AProcure Elastic R") and header.endswith("Description"):
            width = 55
        elif header in ["Observations", "Expanded Query"]:
            width = 60
        elif header == "URL":
            width = 55
        elif header == "Query":
            width = 35
        else:
            width = 18

        scoring_sheet.column_dimensions[col_letter].width = width

    for col_idx in range(1, dashboard_sheet.max_column + 1):
        col_letter = get_column_letter(col_idx)
        header = normalize_text(dashboard_sheet.cell(row=4, column=col_idx).value)

        if header == "Metric":
            width = 34
        elif header == "Status / Notes":
            width = 28
        else:
            width = 20

        dashboard_sheet.column_dimensions[col_letter].width = width

    # Borders and alignment
    for row in scoring_sheet.iter_rows():
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    for row in dashboard_sheet.iter_rows():
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Conditional formatting
    scoring_headers = {}

    for col_idx in range(1, scoring_sheet.max_column + 1):
        scoring_headers[normalize_text(scoring_sheet.cell(row=4, column=col_idx).value)] = col_idx

    ndcg_col = scoring_headers.get("AProcure Elastic NDCG@10")
    winner_col = scoring_headers.get("Winner")

    for row_num in range(5, scoring_sheet.max_row + 1):
        if ndcg_col:
            cell = scoring_sheet.cell(row=row_num, column=ndcg_col)

            try:
                value = float(cell.value)

                if value >= NDCG_PASS_THRESHOLD:
                    cell.fill = PASS_FILL
                elif value >= NDCG_HARD_STOP_THRESHOLD:
                    cell.fill = REVIEW_FILL
                else:
                    cell.fill = HARD_STOP_FILL
            except Exception:
                pass

        if winner_col:
            cell = scoring_sheet.cell(row=row_num, column=winner_col)
            status = normalize_text(cell.value)

            if status == "AProcure Elastic":
                cell.fill = PASS_FILL
            elif status == "REVIEW":
                cell.fill = REVIEW_FILL
            elif status in ["HARD STOP", "NO RESULTS"]:
                cell.fill = HARD_STOP_FILL

    dashboard_headers = {}

    for col_idx in range(1, dashboard_sheet.max_column + 1):
        dashboard_headers[normalize_text(dashboard_sheet.cell(row=4, column=col_idx).value)] = col_idx

    dashboard_status_col = dashboard_headers.get("Status / Notes")

    for row_num in range(5, dashboard_sheet.max_row + 1):
        if dashboard_status_col:
            cell = dashboard_sheet.cell(row=row_num, column=dashboard_status_col)
            status = normalize_text(cell.value)

            if status == "PASS":
                cell.fill = PASS_FILL
            elif status == "REVIEW":
                cell.fill = REVIEW_FILL
            elif "HARD STOP" in status:
                cell.fill = HARD_STOP_FILL

    scoring_sheet.row_dimensions[1].height = 24
    scoring_sheet.row_dimensions[2].height = 20
    scoring_sheet.row_dimensions[4].height = 36

    dashboard_sheet.row_dimensions[1].height = 26
    dashboard_sheet.row_dimensions[2].height = 20
    dashboard_sheet.row_dimensions[4].height = 34


# =========================================================
# MAIN
# =========================================================

def main():
    print("INPUT_RESULTS_JSON:", INPUT_RESULTS_JSON)
    print("EXPANDED_QUERY_JSON:", EXPANDED_QUERY_JSON)
    print("FINAL_REPORT:", FINAL_REPORT)
    print("JUDGE_MODEL:", JUDGE_MODEL)
    print("SCORING_LIMIT:", SCORING_LIMIT)

    input_data = load_json_file(INPUT_RESULTS_JSON, required=True)

    if not isinstance(input_data, list):
        raise ValueError("Input results JSON must be a list of test case objects.")

    expanded_query_map = load_expanded_query_map(EXPANDED_QUERY_JSON)

    all_rows = []

    segment_scores = {
        "S1": [],
        "S2": [],
        "S3": [],
        "S4": [],
        "S5": []
    }

    processed_count = 0
    failed_execution_count = 0
    expanded_query_matched_count = 0
    p1_scores = []

    for item in input_data:
        test_case = normalize_text(item.get("testCase"))
        search_category = normalize_text(item.get("searchCategory"))
        priority = normalize_text(item.get("priority"))
        query = normalize_text(item.get("keyword"))
        location = normalize_location(item)
        url = normalize_text(item.get("url"))
        captured_at = normalize_text(item.get("capturedAt"))
        execution_status = normalize_text(item.get("status"))
        result_count = item.get("resultCount", "")

        segment = get_segment_name(test_case)
        segment_key = get_segment_key(test_case)

        expanded_query = get_expanded_query_for_case(item, expanded_query_map)

        if expanded_query:
            expanded_query_matched_count += 1

        top_results = get_top_results(item, limit=SCORING_LIMIT)

        print(f"\nProcessing {test_case} | Query: {query}")

        processed_count += 1

        if execution_status.lower() == "failed":
            failed_execution_count += 1

        row = {
            "TC ID": test_case,
            "Segment": segment,
            "Query": query,
            "Search Category": search_category,
            "Location": location,
            "Expanded Query": excel_safe_text(
                json.dumps(expanded_query, ensure_ascii=False),
                limit=MAX_EXPANDED_QUERY_CHARS_FOR_EXCEL
            )
        }

        for i in range(1, SCORING_LIMIT + 1):
            row[f"AProcure Elastic R{i} Title"] = ""
            row[f"AProcure Elastic R{i} Description"] = ""
            row[f"Score {i}"] = ""

        row["AProcure Elastic NDCG@10"] = ""
        row["AProcure Elastic MRR"] = ""
        row["Winner"] = ""
        row["Observations"] = ""
        row["Date"] = datetime.now().strftime("%Y-%m-%d")
        row["URL"] = url
        row["Result Count"] = result_count
        row["Execution Status"] = execution_status

        if is_no_result_case(item, top_results):
            for i in range(1, SCORING_LIMIT + 1):
                row[f"AProcure Elastic R{i} Title"] = "NO_RESULTS_FOUND" if i == 1 else ""
                row[f"AProcure Elastic R{i} Description"] = ""
                row[f"Score {i}"] = 0

            row["AProcure Elastic NDCG@10"] = 0
            row["AProcure Elastic MRR"] = 0
            row["Winner"] = "NO RESULTS"
            row["Observations"] = normalize_text(item.get("error")) or "No results returned / execution failed"

            if segment_key in segment_scores:
                segment_scores[segment_key].append(0)

            if priority.upper() == "P1":
                p1_scores.append(0)

            all_rows.append(row)
            continue

        llm_result = evaluate_case_with_llm(
            test_case=test_case,
            query=query,
            location=location,
            search_category=search_category,
            priority=priority,
            expanded_query=expanded_query,
            top_results=top_results
        )

        relevance_scores, observations = normalize_llm_scores(llm_result, top_results)

        ndcg_10 = calculate_ndcg_at_10(relevance_scores, available_count=len(top_results))
        mrr = calculate_mrr(relevance_scores)
        go_no_go = get_go_no_go(ndcg_10)

        for index in range(1, SCORING_LIMIT + 1):
            result = top_results[index - 1] if len(top_results) >= index else None

            if result:
                row[f"AProcure Elastic R{index} Title"] = excel_safe_text(
                    result.get("title"),
                    limit=500
                )
                row[f"AProcure Elastic R{index} Description"] = excel_safe_text(
                    result.get("description"),
                    limit=MAX_RESULT_TEXT_CHARS_FOR_EXCEL
                )
            else:
                row[f"AProcure Elastic R{index} Title"] = ""
                row[f"AProcure Elastic R{index} Description"] = ""

            row[f"Score {index}"] = relevance_scores[index - 1] if len(relevance_scores) >= index else 0

        row["AProcure Elastic NDCG@10"] = ndcg_10
        row["AProcure Elastic MRR"] = mrr
        row["Winner"] = "AProcure Elastic" if go_no_go == "PASS" else go_no_go

        case_observation = normalize_text(llm_result.get("case_observation"))
        observation_text = " | ".join(observations)

        if case_observation:
            row["Observations"] = excel_safe_text(
                case_observation + " | " + observation_text,
                limit=MAX_OBSERVATION_CHARS_FOR_EXCEL
            )
        else:
            row["Observations"] = excel_safe_text(
                observation_text,
                limit=MAX_OBSERVATION_CHARS_FOR_EXCEL
            )

        if segment_key in segment_scores:
            segment_scores[segment_key].append(ndcg_10)

        if priority.upper() == "P1":
            p1_scores.append(ndcg_10)

        all_rows.append(row)

    report_df = pd.DataFrame(all_rows)

    if report_df.empty:
        raise ValueError("No rows were created. Check input results JSON.")

    report_df["AProcure Elastic NDCG@10"] = pd.to_numeric(
        report_df["AProcure Elastic NDCG@10"],
        errors="coerce"
    ).fillna(0)

    report_df["AProcure Elastic MRR"] = pd.to_numeric(
        report_df["AProcure Elastic MRR"],
        errors="coerce"
    ).fillna(0)

    overall_ndcg = round(report_df["AProcure Elastic NDCG@10"].mean(), 4)
    overall_mrr = round(report_df["AProcure Elastic MRR"].mean(), 4)

    if p1_scores:
        p1_ndcg = round(sum(p1_scores) / len(p1_scores), 4)
    else:
        p1_ndcg = 0

    s1_ndcg = round(sum(segment_scores["S1"]) / max(len(segment_scores["S1"]), 1), 4)

    open_p1_defects = len([
        score for score in p1_scores
        if score < NDCG_HARD_STOP_THRESHOLD
    ])

    completion_percentage = round(
        ((processed_count - failed_execution_count) / max(processed_count, 1)) * 100,
        2
    )

    expanded_query_coverage = round(
        (expanded_query_matched_count / max(processed_count, 1)) * 100,
        2
    )

    summary_rows = [
        {
            "Metric": f"Overall NDCG@10 (all {processed_count} cases)",
            "AProcure Elastic": overall_ndcg,
            "Threshold": "≥ 0.75",
            "Status / Notes": dashboard_status_for_ndcg(overall_ndcg)
        },
        {
            "Metric": "Overall MRR",
            "AProcure Elastic": overall_mrr,
            "Threshold": "≥ 0.70",
            "Status / Notes": dashboard_status_for_mrr(overall_mrr)
        },
        {
            "Metric": "P1-Priority NDCG@10",
            "AProcure Elastic": p1_ndcg,
            "Threshold": "≥ 0.75",
            "Status / Notes": dashboard_status_for_ndcg(p1_ndcg)
        },
        {
            "Metric": "S1 Cold-Start NDCG@10",
            "AProcure Elastic": s1_ndcg,
            "Threshold": "≥ 0.75",
            "Status / Notes": dashboard_status_for_ndcg(s1_ndcg)
        },
        {
            "Metric": "Open P1 Defects",
            "AProcure Elastic": open_p1_defects,
            "Threshold": "0",
            "Status / Notes": "HARD STOP" if open_p1_defects > 0 else "PASS"
        },
        {
            "Metric": "Test Completion %",
            "AProcure Elastic": f"{completion_percentage}%",
            "Threshold": "100%",
            "Status / Notes": "PASS" if completion_percentage == 100 else "REVIEW"
        },
        {
            "Metric": "Expanded Query Coverage %",
            "AProcure Elastic": f"{expanded_query_coverage}%",
            "Threshold": "100%",
            "Status / Notes": "PASS" if expanded_query_coverage == 100 else "REVIEW"
        }
    ]

    summary_df = pd.DataFrame(summary_rows)

    with pd.ExcelWriter(FINAL_REPORT, engine="openpyxl") as writer:
        report_df.to_excel(
            writer,
            sheet_name="Scoring Log",
            startrow=3,
            index=False
        )

        summary_df.to_excel(
            writer,
            sheet_name="Dashboard",
            startrow=3,
            index=False
        )

        style_workbook(writer, report_df, summary_df)

    print("\n====================================")
    print("REPORT CREATED SUCCESSFULLY")
    print("====================================")
    print(FINAL_REPORT)
    print("====================================")
    print(f"Processed cases: {processed_count}")
    print(f"Expanded query matched cases: {expanded_query_matched_count}")
    print(f"Expanded query coverage: {expanded_query_coverage}%")
    print("====================================")


if __name__ == "__main__":
    main()
