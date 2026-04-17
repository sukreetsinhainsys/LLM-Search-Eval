import json
import time
import os
import re
import math
import allure
from deepeval.models import OllamaModel

# -------------------------------
# CONFIG
# -------------------------------
MODEL_NAME = "llama3"

BASE_DIR = os.path.dirname(__file__)

PROJECT_ROOT = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "..")
)

INPUT_FILE = os.path.join(PROJECT_ROOT, "results", "sheet_metal.json")
OUTPUT_FILE = os.path.join(PROJECT_ROOT, "evaluation", "output", "llama3_results.json")

TOP_K = 5
THRESHOLD = 7
LLM_RUNS = 2

# -------------------------------
# CLEAN TEXT
# -------------------------------
def clean_text(text):
    if not text:
        return ""
    text = str(text).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

# -------------------------------
# LLM CALL
# -------------------------------
def call_llm(model, prompt):
    return str(model.generate(prompt))

# -------------------------------
# PARSER
# -------------------------------
def parse_response(text):
    rating = 5
    relevancy = "Medium"
    reason = "No reason"

    rating_match = re.search(r"rating\s*[:\-]\s*(\d+)", text, re.IGNORECASE)
    relevancy_match = re.search(r"relevancy\s*[:\-]\s*(high|medium|low)", text, re.IGNORECASE)
    reason_match = re.search(r"reason\s*[:\-]\s*(.*)", text, re.IGNORECASE | re.DOTALL)

    if rating_match:
        rating = int(rating_match.group(1))

    if relevancy_match:
        relevancy = relevancy_match.group(1).capitalize()

    if reason_match:
        reason = reason_match.group(1).strip()
        reason = re.sub(r",\s*0$", "", reason)
        reason = reason.replace("nn", " ")

    return rating, relevancy, reason

# -------------------------------
# STABILITY
# -------------------------------
def get_stable_llm_output(model, prompt):
    ratings, relevancies, reasons = [], [], []

    for _ in range(LLM_RUNS):
        raw = call_llm(model, prompt)
        rating, relevancy, reason = parse_response(raw)

        ratings.append(rating)
        relevancies.append(relevancy)
        reasons.append(reason)

    final_rating = round(sum(ratings) / len(ratings))
    final_relevancy = max(set(relevancies), key=relevancies.count)
    final_reason = next((r for r in reasons if r), reasons[0])

    return final_rating, final_relevancy, final_reason

# -------------------------------
# RULE ENFORCEMENT
# -------------------------------
def enforce_rules(query, title, description, rating):
    q_words = set(query.split())
    desc_words = set(description.split())

    desc_match = len(q_words & desc_words) / len(q_words) if q_words else 0

    if desc_match == 0:
        return 3

    return rating

# -------------------------------
# GROUND TRUTH
# -------------------------------
def derive_ground_truth(item, query):
    text = clean_text(f"{item.get('title','')} {item.get('description','')}")
    words = query.split()

    match_count = sum(word in text for word in words)

    if match_count == len(words):
        return 1  # full match

    if match_count >= len(words) / 2:
        return 1  # partial but acceptable

    return 0
# -------------------------------
# METRICS
# -------------------------------
def compute_f1(y_true, y_pred):
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 0)

    precision = tp / (tp + fp) if (tp + fp) else 0
    recall = tp / (tp + fn) if (tp + fn) else 0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0

    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3)
    }

def dcg(scores):
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(scores))

def compute_ndcg(y_true, y_scores):
    sorted_pairs = sorted(zip(y_true, y_scores), key=lambda x: x[1], reverse=True)
    sorted_true = [x[0] for x in sorted_pairs]
    ideal = sorted(y_true, reverse=True)
    return round(dcg(sorted_true) / dcg(ideal), 3) if dcg(ideal) else 0

def precision_at_k(y_true, y_scores, k):
    sorted_pairs = sorted(zip(y_true, y_scores), key=lambda x: x[1], reverse=True)[:k]
    return round(sum(t for t, _ in sorted_pairs) / k, 3)

def recall_at_k(y_true, y_scores, k):
    sorted_pairs = sorted(zip(y_true, y_scores), key=lambda x: x[1], reverse=True)[:k]
    relevant = sum(t for t, _ in sorted_pairs)
    total = sum(y_true)
    return round(relevant / total, 3) if total else 0

def compute_mrr(y_true, y_scores):
    sorted_pairs = sorted(zip(y_true, y_scores), key=lambda x: x[1], reverse=True)
    for i, (rel, _) in enumerate(sorted_pairs):
        if rel == 1:
            return round(1 / (i + 1), 3)
    return 0

# -------------------------------
# TEST
# -------------------------------
@allure.title("Llama3 Final (Gemma-Aligned)")
def test_llama3():

    print("\n🔥 LLAMA3 FINAL RUN\n")

    with open(INPUT_FILE, encoding="utf-8") as f:
        data = json.load(f)

    model = OllamaModel(model=MODEL_NAME, temperature=0.0)

    final_results = []

    for i, item in enumerate(data):

        query = clean_text(item.get("query"))
        title = clean_text(item.get("title"))
        description = clean_text(item.get("description"))
        item_type = clean_text(item.get("type"))
        agency = clean_text(item.get("agency"))
        organization = clean_text(item.get("organization"))

        prompt = f"""
You are an expert search relevance evaluator.

INPUT:
Query: {query}
Title: {title}
Description: {description}
Type: {item_type}
Agency: {agency}
Organization: {organization}

Context:
Procurement listings (RFQ, RFP, bids).

--------------------------------------------------
EVALUATION RULES
--------------------------------------------------

1. Intent & Semantic Evaluation:
- Determine the intent of the query and the result.
- Evaluate whether the result actually satisfies the query purpose.
- Do NOT rely only on keyword matching.

2. Strict Match Requirement:
- If the query is NOT clearly reflected in the title
  AND NOT meaningfully present in the description,

→ rating MUST be LOW (≤ 4)

- Do NOT assume or infer relevance without clear textual or semantic evidence.

3. Direct vs Indirect Relevance:
- Direct relevance (same subject, material, service, or domain) is required for high scores.
- Indirect or loosely related items must NOT receive high scores.

4. Procurement Context Handling:
- Procurement listings are relevant ONLY if they clearly involve the query subject.

5. Type & Intent Validation:
- If query intent and result type do not align → rating MUST be ≤ 5.

6. Conservative Scoring:
- Prefer underestimation over overestimation.

--------------------------------------------------
SCORING GUIDELINES
--------------------------------------------------

9–10 → Strong direct match
7–8 → Good match
4–6 → Partial relevance
1–3 → Weak

--------------------------------------------------
OUTPUT FORMAT
--------------------------------------------------

RATING: <1-10>
RELEVANCY: High|Medium|Low
REASON: <concise explanation>
"""

        rating, relevancy, reason = get_stable_llm_output(model, prompt)

        rating = enforce_rules(query, title, description, rating)
        if "strong" in reason.lower() and rating <= 4:
            rating = 5

        # ✅ Relevancy mapping fix
        if rating <= 3:
            relevancy = "Low"
        elif rating <= 6:
            relevancy = "Medium"
        else:
            relevancy = "High"

        predicted_binary = 1 if rating >= THRESHOLD else 0
        ground_truth = derive_ground_truth(item, query)

        final_results.append({
            "rank": i + 1,
            "query": query,
            "title": title,
            "rating": rating,
            "relevancy": relevancy,
            "predicted_binary": predicted_binary,
            "ground_truth": ground_truth,
            "reason": reason,
            "confidence": round(rating / 10, 2)
        })

        print(f"✅ {i+1} → Rating: {rating}")

    y_true = [r["ground_truth"] for r in final_results]
    y_scores = [r["rating"] for r in final_results]
    y_pred = [r["predicted_binary"] for r in final_results]

    summary = {
        "total_results": len(final_results),
        "f1": compute_f1(y_true, y_pred),
        "ndcg": compute_ndcg(y_true, y_scores),
        "precision@k": precision_at_k(y_true, y_scores, TOP_K),
        "recall@k": recall_at_k(y_true, y_scores, TOP_K),
        "mrr": compute_mrr(y_true, y_scores)
    }

    print("\n📊 FINAL METRICS:", summary)

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "results": final_results}, f, indent=4)

    assert len(final_results) > 0