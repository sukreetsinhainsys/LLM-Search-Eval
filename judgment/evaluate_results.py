import os
import json
import math
import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI
load_dotenv()
ENVIRONMENT = os.getenv("TEST_ENV", "UAT").upper()
from datetime import datetime
from openpyxl.styles import (
    PatternFill,
    Font,
    Alignment,
    Border,
    Side
)

from openpyxl.utils import get_column_letter

# =========================================
# LOAD ENV
# =========================================

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)

# =========================================
# CONFIG
# =========================================

OUTPUT_FOLDER = "../output"

timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

FINAL_REPORT = (
    f"IM_Search_Comparison_Report_{timestamp}.xlsx"
)

# =========================================
# EVALUATION RULES
# =========================================

RELEVANCE_RULES = """
RELEVANCE SCALE (0–3)

0 = Not Relevant
Result completely unrelated to query and persona

1 = Marginally Relevant
Loosely related; user would not act on this result

2 = Relevant
Clearly related to query; matches user intent

3 = Highly Relevant
Excellent match; user would save or click through
"""

PERSONA_RULES = """
PERSONA MATCH SCALE (1–5)

1 = No personalization
Generic result ignoring all user context

2 = Weak
Slight persona awareness; mostly keyword match only

3 = Moderate
Persona acknowledged but not optimized

4 = Good
Result clearly tuned to user's business domain

5 = Excellent
Result feels hand-picked for this user's specific context
"""

# =========================================
# GPT EVALUATION
# =========================================

def evaluate_result(

    query,
    persona,
    expected_persona_context,
    location,
    es_titles,
    rag_title

):

    prompt = f"""
You are an Enterprise Search Evaluator.

Evaluate the search result using the scoring rubric below.

================================
QUERY
================================

{query}

================================
PERSONA
================================

{persona}

================================
EXPECTED PERSONA CONTEXT
================================

{expected_persona_context}

================================
LOCATION
================================

{location}

================================
ELASTICSEARCH BASELINE RESULTS
================================

{json.dumps(es_titles, indent=2)}

================================
SEARCH RESULT UNDER EVALUATION
================================

{rag_title}

================================
RELEVANCE SCALE (0–3)
================================

0 = Not Relevant
Result completely unrelated to query and persona

1 = Marginally Relevant
Loosely related; user would not act on this result

2 = Relevant
Clearly related to query; matches user intent

3 = Highly Relevant
Excellent match; user would save or click through

================================
PERSONA MATCH SCALE (1–5)
================================

1 = No personalization
Generic result ignoring all user context

2 = Weak
Slight persona awareness; mostly keyword match only

3 = Moderate
Persona acknowledged but not optimized

4 = Good
Result clearly tuned to user's business domain

5 = Excellent
Result feels hand-picked for this user's specific context

================================
RETURN STRICT JSON ONLY
================================

{{
    "relevance_score": 0,
    "persona_match_score": 1,
    "baseline_alignment": "LOW",
    "observation": "Short explanation"
}}
"""

    response = client.chat.completions.create(

        model="gpt-4.1",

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

    try:
        return json.loads(content)

    except Exception as e:

        print("GPT JSON ERROR:", e)

    return {
        "relevance_score": 0,
        "persona_match_score": 1,
        "baseline_alignment": "LOW",
        "observation": "GPT evaluation failed"
    }

# =========================================
# NDCG
# =========================================

def calculate_ndcg(scores):

    dcg = 0

    for i, rel in enumerate(scores):

        dcg += rel / math.log2(i + 2)

    ideal = sorted(scores, reverse=True)

    idcg = 0

    for i, rel in enumerate(ideal):

        idcg += rel / math.log2(i + 2)

    if idcg == 0:
        return 0

    return round(dcg / idcg, 4)

# =========================================
# MRR
# =========================================

def calculate_mrr(scores):

    for i, score in enumerate(scores):

        if score >= 2:

            return round(1 / (i + 1), 4)

    return 0

# =========================================
# SEGMENT MAP
# =========================================

def get_segment_name(test_case):

    if test_case.startswith("S1"):
        return "S1 Cold Start"

    elif test_case.startswith("S2"):
        return "S2 Single Persona"

    elif test_case.startswith("S3"):
        return "S3 Multi-Persona"

    elif test_case.startswith("S4"):
        return "S4 Rich Persona"

    elif test_case.startswith("S5"):
        return "S5 Subscriber"

    return "Unknown"

# =========================================
# STORAGE
# =========================================

all_results = []

segment_scores = {
    "S1": [],
    "S2": [],
    "S3": [],
    "S4": [],
    "S5": []
}

# =========================================
# PROCESS FILES
# =========================================

for file_name in os.listdir(OUTPUT_FOLDER):

    if not file_name.endswith(".json"):
        continue

    file_path = os.path.join(
        OUTPUT_FOLDER,
        file_name
    )

    with open(
        file_path,
        "r",
        encoding="utf-8"
    ) as f:

        data = json.load(f)

    print(f"\n================================")
    print(f"PROCESSING: {file_name}")
    print("================================")

    query = data["keyword"]

    persona = data.get(
        "personaDescription",
        "No Persona"
    )

    expected_persona_context = data.get(
        "expectedPersonaContext",
        "None"
    )

    location = data.get(
        "location",
        "None"
    )

    test_case = data["testCase"]

    segment = get_segment_name(
        test_case
    )

    ##priority = data["priority"]

   ## search_category = data[
     ##   "searchCategory"
    ##]

    ##persona_type = data[
     ##   "personaType"
    ##]

    rag_titles = data["titles"]

    es_titles = data.get(
        "esTitles",
        []
    )

    # =========================================
    # NO RESULTS
    # =========================================

    if rag_titles == ["NO_RESULTS_FOUND"]:

        all_results.append({

            "TC ID": test_case,

            "Segment": segment,

            "Query": query,

            f"{ENVIRONMENT} RAG — Result 1":
                "NO_RESULTS_FOUND",

            "Score 1": "",

            f"{ENVIRONMENT} RAG — Result 2": "",

            "Score 2": "",

            f"{ENVIRONMENT} RAG — Result 3": "",

            "Score 3": "",

            f"{ENVIRONMENT} RAG — Result 4": "",

            "Score 4": "",

            f"{ENVIRONMENT} RAG — Result 5": "",

            "Score 5": "",

            "RAG NDCG@5": 0,

            "RAG Persona Match 1-5": 0,

            "MRR": 0,

            "GO / NO-GO": "NO RESULTS",

            "Observations":
                "No results returned"
        })

        continue

    relevance_scores = []

    persona_scores = []

    observations = []

    # =========================================
    # EVALUATE TOP 5
    # =========================================

    top_5 = rag_titles[:5]

    for rank, title in enumerate(
        top_5,
        start=1
    ):

        print(
            f"Evaluating Rank {rank}: {title}"
        )

        evaluation = evaluate_result(

            query=query,

            persona=persona,

            expected_persona_context=(
                expected_persona_context
            ),

            location=location,

            es_titles=es_titles,

            rag_title=title
        )

        relevance_score = evaluation[
            "relevance_score"
        ]

        persona_score = evaluation[
            "persona_match_score"
        ]

        observation = evaluation[
            "observation"
        ]

        relevance_scores.append(
            relevance_score
        )

        persona_scores.append(
            persona_score
        )

        observations.append(
            observation
        )

    # =========================================
    # METRICS
    # =========================================

    ndcg = calculate_ndcg(
        relevance_scores
    )

    mrr = calculate_mrr(
        relevance_scores
    )

    persona_avg = round(
        sum(persona_scores) /
        len(persona_scores),
        2
    )

    # =========================================
    # SEGMENT TRACKING
    # =========================================

    segment_key = test_case[:2]

    if segment_key in segment_scores:

        segment_scores[
            segment_key
        ].append(ndcg)

    # =========================================
    # GO / NO-GO
    # =========================================

    if ndcg < 0.60:

        go_no_go = "HARD STOP"

    elif ndcg >= 0.75:

        go_no_go = "PASS"

    else:

        go_no_go = "REVIEW"

    # =========================================
    # FINAL RECORD
    # =========================================

    row = {

        "TC ID": test_case,

        "Segment": segment,

        "Query": query
    }

    # =========================================
    # RESULTS + SCORES
    # =========================================

    for i in range(5):

        result_col = (
            f"{ENVIRONMENT} RAG — Result {i+1}"
        )

        score_col = (
            f"Score {i+1}"
        )

        row[result_col] = (

            top_5[i]
            if len(top_5) > i
            else ""
        )

        row[score_col] = (

            relevance_scores[i]
            if len(relevance_scores) > i
            else ""
        )

    row["RAG NDCG@5"] = ndcg

    row["RAG Persona Match 1-5"] = (
        persona_avg
    )

    row["MRR"] = mrr

    row["GO / NO-GO"] = go_no_go

    row["Observations"] = (
        " | ".join(observations)
    )

    all_results.append(row)

# =========================================
# DATAFRAME
# =========================================

report_df = pd.DataFrame(
    all_results
)

# =========================================
# OVERALL METRICS
# =========================================
valid_df = report_df[
    report_df["GO / NO-GO"] != "NO RESULTS"
]

overall_ndcg = round(

    valid_df["RAG NDCG@5"].mean(),

    4
)

overall_mrr = round(

    valid_df["MRR"].mean(),

    4
)

overall_persona = round(

    valid_df[
        "RAG Persona Match 1-5"
    ].mean(),

    4
)

# =========================================
# P1 METRICS
# =========================================

p1_df = report_df[
    report_df["TC ID"].str.contains(
        "P1",
        na=False
    )
]

# =========================================
# P1 NDCG
# =========================================

p1_ndcg = 0

p1_scores = []

for file_name in os.listdir(OUTPUT_FOLDER):

    if not file_name.endswith(".json"):
        continue

    file_path = os.path.join(
        OUTPUT_FOLDER,
        file_name
    )

    with open(
        file_path,
        "r",
        encoding="utf-8"
    ) as f:

        data = json.load(f)

    priority = data.get(
        "priority",
        ""
    )

    if priority == "P1":

        tc_id = data["testCase"]

        matching_rows = report_df[
            report_df["TC ID"] == tc_id
        ]

        if not matching_rows.empty:

            score = matching_rows.iloc[0][
                "RAG NDCG@5"
            ]

            p1_scores.append(score)

if len(p1_scores) > 0:

    p1_ndcg = round(

        sum(p1_scores) /
        len(p1_scores),

        4
    )

for index, row in report_df.iterrows():

    tc = row["TC ID"]

    # fetch original json again impossible here
    # using GO/NO-GO table instead

# =========================================
# SEGMENT METRICS
# =========================================

s1_ndcg = round(
    sum(segment_scores["S1"]) /
    max(len(segment_scores["S1"]), 1),
    4
)

s2_ndcg = round(
    sum(segment_scores["S2"]) /
    max(len(segment_scores["S2"]), 1),
    4
)

s3_ndcg = round(
    sum(segment_scores["S3"]) /
    max(len(segment_scores["S3"]), 1),
    4
)

s4_ndcg = round(
    sum(segment_scores["S4"]) /
    max(len(segment_scores["S4"]), 1),
    4
)

s5_ndcg = round(
    sum(segment_scores["S5"]) /
    max(len(segment_scores["S5"]), 1),
    4
)

# =========================================
# SUMMARY
# =========================================

summary_rows = [

    {
        "Metric":
            "Overall NDCG@5 (all cases)",

        "Prod Elastic": "",

        f"{ENVIRONMENT} Elastic": "",

        f"{ENVIRONMENT} RAG": overall_ndcg,

        "AProcure Elastic": "",

        "AProcure AI": "",

        "Threshold": "≥ 0.75",

        "Status / Notes":
            (
                "PASS"
                if overall_ndcg >= 0.75
                else (
                 "HARD STOP"
                    if overall_ndcg < 0.60
                    else "REVIEW"
                )
            )
    },

    {
        "Metric":
            "Overall MRR",

        "Prod Elastic": "",

        f"{ENVIRONMENT} Elastic": "",

        f"{ENVIRONMENT} RAG": overall_mrr,

        "AProcure Elastic": "",

        "AProcure AI": "",

        "Threshold": "≥ 0.70",

        "Status / Notes":
            (
                "PASS"
                if overall_mrr >= 0.70
                else (
    "HARD STOP"
    if overall_mrr < 0.60
    else "REVIEW"
)
            )
    },

    {
    "Metric":
        "Persona Match Average (all)",

    "Prod Elastic": "",

    f"{ENVIRONMENT} Elastic": "",

    f"{ENVIRONMENT} RAG": overall_persona,

    "AProcure Elastic": "",

    "AProcure AI": "",

    "Threshold": "≥ 3.5",

    "Status / Notes":
        (
            "PASS"
            if overall_persona >= 3.5
            else "REVIEW"
        )
},
{
    "Metric":
        "P1-Priority NDCG@5",

    "Prod Elastic": "",

    f"{ENVIRONMENT} Elastic": "",

    f"{ENVIRONMENT} RAG": p1_ndcg,

    "AProcure Elastic": "",

    "AProcure AI": "",

    "Threshold": "≥ 0.75",

    "Status / Notes":
        (
            "PASS"
            if p1_ndcg >= 0.75
            else (
                "HARD STOP"
                if p1_ndcg < 0.60
                else "REVIEW"
            )
        )
},

   {
    "Metric":
        "S1 Cold-Start NDCG@5",

    "Prod Elastic": "",

    f"{ENVIRONMENT} Elastic": "",

    f"{ENVIRONMENT} RAG": s1_ndcg,

    "AProcure Elastic": "",

    "AProcure AI": "",

    "Threshold": "≥ Elastic baseline",

    "Status / Notes":
        (
            "PASS"
            if s1_ndcg >= 0.75
            else "HARD STOP if RAG worse"
        )
},

    {
        "Metric":
            "S2 Single Persona NDCG@5",

        "Prod Elastic": "",

        f"{ENVIRONMENT} Elastic": "",

        f"{ENVIRONMENT} RAG": s2_ndcg,

        "AProcure Elastic": "",

        "AProcure AI": "",

        "Threshold": "≥ 0.75",

        "Status / Notes":
            (
                "PASS"
                if s2_ndcg >= 0.75
                else (
                 "HARD STOP"
                    if s2_ndcg < 0.60
                    else "REVIEW"
                )
            )
    },

    {
        "Metric":
            "S3 Multi-Persona NDCG@5",

        "Prod Elastic": "",

        f"{ENVIRONMENT} Elastic": "",

        f"{ENVIRONMENT} RAG": s3_ndcg,

        "AProcure Elastic": "",

        "AProcure AI": "",

        "Threshold": "≥ 0.70",

        "Status / Notes":
            (
                "PASS"
                if s3_ndcg >= 0.70
                else (
                 "HARD STOP"
                    if s3_ndcg < 0.60
                    else "REVIEW"
                )
            )
    },

    
       {
    "Metric":
        "S4 Rich Persona NDCG@5",

    "Prod Elastic": "",

    f"{ENVIRONMENT} Elastic": "",

    f"{ENVIRONMENT} RAG": s4_ndcg,

    "AProcure Elastic": "",

    "AProcure AI": "",

    "Threshold": "≥ 0.70",

    "Status / Notes":
        (
            "PASS"
            if s4_ndcg >= 0.70
            else (
                 "HARD STOP"
                    if s4_ndcg < 0.60
                    else "REVIEW"
                )
        )
},

   {
    "Metric":
        "S5 Subscriber NDCG@5",

    "Prod Elastic": "",

    f"{ENVIRONMENT} Elastic": "",

    f"{ENVIRONMENT} RAG": s5_ndcg,

    "AProcure Elastic": "",

    "AProcure AI": "",

    "Threshold": "≥ 0.75",

    "Status / Notes":
        (
            "PASS"
            if s5_ndcg >= 0.75
            else (
                 "HARD STOP"
                    if s5_ndcg < 0.60
                    else "REVIEW"
                )
        )
},
]

summary_df = pd.DataFrame(
    summary_rows
)

# =========================================
# WRITE EXCEL
# =========================================

with pd.ExcelWriter(

    FINAL_REPORT,

    engine="openpyxl"

) as writer:

    # =========================================
    # SHEETS
    # =========================================


    report_df_display = report_df.drop(columns=["MRR"])

    report_df_display.to_excel(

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

    workbook = writer.book

    scoring_sheet = writer.sheets[
        "Scoring Log"
]

    dashboard_sheet = writer.sheets[
    "Dashboard"
]

    # =========================================
    # COLORS
    # =========================================

    BLUE = PatternFill(
        start_color="16365C",
        end_color="16365C",
        fill_type="solid"
    )

    TEAL = PatternFill(
        start_color="0F766E",
        end_color="0F766E",
        fill_type="solid"
    )

    GREEN = PatternFill(
        start_color="C6EFCE",
        end_color="C6EFCE",
        fill_type="solid"
    )

    RED = PatternFill(
        start_color="FFC7CE",
        end_color="FFC7CE",
        fill_type="solid"
    )

    YELLOW = PatternFill(
        start_color="FFEB9C",
        end_color="FFEB9C",
        fill_type="solid"
    )

    WHITE_FONT = Font(
        color="FFFFFF",
        bold=True
    )

    THIN = Side(
        border_style="thin",
        color="D9D9D9"
    )

    BORDER = Border(
        left=THIN,
        right=THIN,
        top=THIN,
        bottom=THIN
    )

    # =========================================
    # SCORING LOG TITLE
    # =========================================

    scoring_sheet.merge_cells("N1:Q1")

    scoring_sheet["N1"] = (
    "Scoring Log — Raw Result Entry & Scoring"
    )

    scoring_sheet["N1"].fill = TEAL

    scoring_sheet["N1"].font = Font(
    color="FFFFFF",
    bold=True,
    size=14
)

    scoring_sheet["N1"].alignment = Alignment(
    horizontal="center"
)

    # =========================================
    # DASHBOARD TITLE
    # =========================================

    dashboard_sheet.merge_cells(
        "B1:I1"
    )

    dashboard_sheet["B1"] = (
        "Search Comparison Dashboard — Go / No-Go Decision"
    )

    dashboard_sheet["B1"].fill = BLUE

    dashboard_sheet["B1"].font = Font(
        color="FFFFFF",
        bold=True,
        size=16
    )

    dashboard_sheet["B1"].alignment = Alignment(
        horizontal="center"
    )

    # =========================================
    # HEADER STYLES
    # =========================================

    for cell in scoring_sheet[4]:

        cell.fill = BLUE

        cell.font = WHITE_FONT

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )

        cell.border = BORDER

    for cell in dashboard_sheet[4]:

        cell.fill = BLUE

        cell.font = WHITE_FONT

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )

        cell.border = BORDER

    # =========================================
    # COLUMN WIDTHS
    # =========================================

    widths = {

        "A": 12,
        "B": 22,
        "C": 40,
        "D": 40,
        "E": 10,
        "F": 40,
        "G": 10,
        "H": 40,
        "I": 10,
        "J": 40,
        "K": 10,
        "L": 40,
        "M": 10,
        "N": 15,
        "O": 20,
        "P": 18,
        "Q": 55
       # "R": 55
    }

    for col, width in widths.items():

        scoring_sheet.column_dimensions[
            col
        ].width = width

    # =========================================
    # WRAP + BORDER
    # =========================================

    for row in scoring_sheet.iter_rows():

        for cell in row:

            cell.alignment = Alignment(
                wrap_text=True,
                vertical="top"
            )

            cell.border = BORDER

    for row in dashboard_sheet.iter_rows():

        for cell in row:

            cell.alignment = Alignment(
                wrap_text=True,
                vertical="top"
            )

            cell.border = BORDER

      # =========================================
    # CONDITIONAL FORMATTING
    # =========================================

    # -----------------------------
    # SCORING LOG SHEET
    # -----------------------------

    for row in range(
        5,
        scoring_sheet.max_row + 1
    ):

        ndcg_cell = scoring_sheet[
            f"N{row}"
        ]

        persona_cell = scoring_sheet[
            f"O{row}"
        ]

        status_cell = scoring_sheet[
            f"P{row}"
        ]

        # =====================================
        # NDCG COLOR
        # =====================================

        try:

            value = float(
                ndcg_cell.value
            )

            if value >= 0.75:

                ndcg_cell.fill = GREEN

            elif value >= 0.60:

                ndcg_cell.fill = YELLOW

            else:

                ndcg_cell.fill = RED

        except:
            pass

        # =====================================
        # PERSONA COLOR
        # =====================================

        try:

            value = float(
                persona_cell.value
            )

            if value >= 3.5:

                persona_cell.fill = GREEN

            elif value >= 2.5:

                persona_cell.fill = YELLOW

            else:

                persona_cell.fill = RED

        except:
            pass

        # =====================================
        # GO / NO-GO COLOR
        # =====================================

        status = str(
            status_cell.value
        ).strip()

        if status == "PASS":

            status_cell.fill = GREEN

        elif status == "REVIEW":

            status_cell.fill = YELLOW

        elif status == "HARD STOP":

            status_cell.fill = RED

    # -----------------------------
    # DASHBOARD SHEET
    # -----------------------------

    for row in range(
        5,
        dashboard_sheet.max_row + 1
    ):

        status_cell = dashboard_sheet[
            f"H{row}"
        ]

        status = str(
            status_cell.value
        ).strip()

        if status == "PASS":

            status_cell.fill = GREEN

        elif status == "REVIEW":

            status_cell.fill = YELLOW

        elif status == "HARD STOP":

            status_cell.fill = RED
# =========================================
# FINAL
# =========================================

print("\n====================================")
print("REPORT CREATED SUCCESSFULLY")
print("====================================")
print(FINAL_REPORT)
print("====================================")