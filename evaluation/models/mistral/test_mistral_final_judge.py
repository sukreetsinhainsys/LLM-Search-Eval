import json
import time
import os
import re
import pytest
import allure
from deepeval.models import OllamaModel

# -------------------------------
# CONFIG
# -------------------------------
MODEL_NAME = "mistral:7b"

BASE_DIR = os.path.dirname(__file__)

GEMMA_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "output", "gemma3_results.json")
)

LLAMA_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "output", "llama3_results.json")
)

OUTPUT_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "output", "mistral_final_results.json")
)

# -------------------------------
# HELPERS
# -------------------------------
def get_text(response):
    return response[0] if isinstance(response, tuple) else str(response)

def safe_json_parse(text):
    try:
        return json.loads(text)
    except:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except:
                pass
    return None

# -------------------------------
# TEST
# -------------------------------
@allure.title("🔥 Mistral Final Judge - Multi-LLM Evaluation")
def test_mistral_final():

    print("\n🔥 STARTING MISTRAL FINAL JUDGE\n")

    with open(GEMMA_FILE, encoding="utf-8") as f:
        gemma_json = json.load(f)
        gemma_data = gemma_json.get("results", [])

    with open(LLAMA_FILE, encoding="utf-8") as f:
        llama_json = json.load(f)
        llama_data = llama_json.get("results", [])

    print(f"✅ Loaded Gemma: {len(gemma_data)} | Llama3: {len(llama_data)}")

    llama_map = {item["rank"]: item for item in llama_data}

    model = OllamaModel(model=MODEL_NAME, temperature=0.0)

    final_results = []

    gemma_wins = 0
    llama_wins = 0
    corrected = 0

    for g in gemma_data:

        result_number = g.get("rank")
        query = g.get("query", "")
        title = g.get("title", "")

        l = llama_map.get(result_number, {})

        # -------------------------------
        # YOUR PROMPT (UNCHANGED)
        # -------------------------------
        prompt = f"""
You are a FINAL COMPARISON JUDGE.

Your task is NOT to correct or re-evaluate from scratch.
Your job is to compare two model outputs and choose the better one.

--------------------------------------------------
INPUT
--------------------------------------------------
Query: "{query}"
Result Title: "{title}"

Gemma:
- Relevancy: {g.get("relevancy")}
- Rating: {g.get("rating")}
- Reason: {g.get("reason")}

Llama3:
- Relevancy: {l.get("relevancy")}
- Rating: {l.get("rating")}
- Reason: {l.get("reason")}

--------------------------------------------------
INSTRUCTIONS
--------------------------------------------------

1. Compare both outputs strictly based on how well they reflect the actual relevance between the query and the result.

2. Treat the rating as the primary signal of relevance quality.
   - A more accurate rating is more important than better wording or explanation.

3. Use the reason only to validate whether the rating is logically supported.
   - Do not prefer longer, more detailed, or more fluent explanations.

4. If one model better captures the intent match between query and title, select that model.

5. If both models provide similar relevance quality, prefer the one with more consistent alignment between rating and reasoning.

6. Do NOT generate new reasoning or re-evaluate the result independently.
   Only compare what is already provided.

7. Choose "Neutral" only when:
   - both models are clearly weak, OR
   - both are equally good with no clear advantage.

--------------------------------------------------
DECISION RULE
--------------------------------------------------

- If Gemma is better → choose Gemma
- If Llama is better → choose Llama3
- If both are poor → choose "Neutral"

--------------------------------------------------
OUTPUT FORMAT (STRICT JSON)
--------------------------------------------------

{{
  "result_number": {result_number},
  "winner": "Gemma|Llama3|Neutral",
  "final_relevancy": "<take from chosen model>",
  "final_rating": <take from chosen model>,
  "confidence": <0.0-1.0>,
  "final_reason": "<concise comparison explaining why one is better>"
}}
"""

        start = time.time()

        try:
            raw = model.generate(prompt)
            text = get_text(raw)

            parsed = safe_json_parse(text)
            if not parsed:
                raise Exception("Invalid JSON")

        except Exception:
            parsed = {
                "result_number": result_number,
                "final_relevancy": "Low",
                "final_rating": 3,
                "winner": "Neutral",
                "confidence": 0.3,
                "final_reason": "Fallback due to parsing error"
            }

        eval_time = round(time.time() - start, 2)

        reason = parsed.get("final_reason", "")
        winner = parsed.get("winner", "Neutral")
        confidence = parsed.get("confidence", 0.5)

        # -------------------------------
        # 🔥 TRUTH OVERRIDE (UNCHANGED)
        # -------------------------------
        g_correct = (g.get("predicted_binary") == g.get("ground_truth"))
        l_correct = (l.get("predicted_binary") == l.get("ground_truth"))

        if g_correct and not l_correct:
            winner = "Gemma"
        elif l_correct and not g_correct:
            winner = "Llama3"

        # -------------------------------
        # YOUR LOGIC (UNCHANGED)
        # -------------------------------
        if winner == "Gemma":
            rating = g.get("rating", 3)
            relevancy = g.get("relevancy", "Low")
            gemma_wins += 1

        elif winner == "Llama3":
            rating = l.get("rating", 3)
            relevancy = l.get("relevancy", "Low")
            llama_wins += 1

        else:
            rating = parsed.get("final_rating", 3)
            relevancy = parsed.get("final_relevancy", "Low")
            corrected += 1

        result_obj = {
            "result_number": result_number,
            "query": query,
            "title": title,
            "gemma": g,
            "llama3": l,
            "final_rating": rating,
            "final_relevancy": relevancy,
            "winner": winner,
            "confidence": confidence,
            "final_reason": reason,
            "evaluation_time_sec": eval_time
        }

        final_results.append(result_obj)

        # -------------------------------
        # ALLURE (UNCHANGED)
        # -------------------------------
        with allure.step(f"Result {result_number} Evaluation"):
            allure.attach(
                json.dumps(result_obj, indent=2),
                name=f"Result {result_number}",
                attachment_type=allure.attachment_type.JSON
            )

    # -------------------------------
    # 🔥 METRICS (ONLY CHANGE: MOVED OUTSIDE LOOP)
    # -------------------------------
    correct = 0
    tp = fp = fn = 0
    total = len(final_results)

    for r in final_results:
        g = r["gemma"]
        l = r["llama3"]
        winner = r["winner"]

        g_correct = (g.get("predicted_binary") == g.get("ground_truth"))
        l_correct = (l.get("predicted_binary") == l.get("ground_truth"))

        if (winner == "Gemma" and g_correct) or (winner == "Llama3" and l_correct):
            correct += 1
            tp += 1
        else:
            fp += 1

        if (winner == "Gemma" and l_correct) or (winner == "Llama3" and g_correct):
            fn += 1

    accuracy = correct / total if total else 0
    precision = tp / (tp + fp) if (tp + fp) else 0
    recall = tp / (tp + fn) if (tp + fn) else 0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0

    final_score = (accuracy + precision + recall + f1) / 4

    # -------------------------------
    # FINAL SUMMARY
    # -------------------------------
    summary = {
        "total_results": len(final_results),
        "gemma_wins": gemma_wins,
        "llama_wins": llama_wins,
        "corrected": corrected,
        "accuracy": round(accuracy, 3),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "final_score": round(final_score, 3)
    }

    with allure.step("Final Summary"):
        allure.attach(
            json.dumps(summary, indent=2),
            name="Summary JSON",
            attachment_type=allure.attachment_type.JSON
        )

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "summary": summary,
            "results": final_results
        }, f, indent=4)

    print("\n✅ DONE\n")

    assert len(final_results) > 0