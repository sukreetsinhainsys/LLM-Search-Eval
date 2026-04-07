import json
import time
import os
import pytest
import allure
from deepeval.models import OllamaModel

# -------------------------------
# ⚙️ CONFIG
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
# 🧩 SAFE TEXT
# -------------------------------
def get_text(response):
    return response[0] if isinstance(response, tuple) else str(response)

# -------------------------------
# 🧪 TEST
# -------------------------------
@allure.title("Mistral Final Judge - Clean & Stable")
def test_mistral_final():

    print("\n🔥 STARTING MISTRAL FINAL JUDGE\n")

    with open(GEMMA_FILE, encoding="utf-8") as f:
        gemma_data = json.load(f)

    with open(LLAMA_FILE, encoding="utf-8") as f:
        llama_data = json.load(f)

    print(f"✅ Loaded Gemma: {len(gemma_data)} | Llama3: {len(llama_data)}")

    llama_map = {item["result_number"]: item for item in llama_data}

    model = OllamaModel(model=MODEL_NAME, temperature=0.0)

    final_results = []

    # -------------------------------
    # 🔁 LOOP
    # -------------------------------
    for g in gemma_data:

        result_number = g["result_number"]
        query = g.get("query", "")
        title = g.get("result_title")

        l = llama_map.get(result_number)

        if not l:
            l = {
                "relevancy": "Low",
                "rating": 3,
                "reason": "Missing Llama3 result"
            }

        print("\n" + "="*80)
        print(f"🚀 RESULT {result_number}")

        # -------------------------------
        # 🧠 PROMPT
        # -------------------------------
        prompt = f"""
You are a strict FINAL ranking judge.

Keyword: "{query}"
Result Title: "{title}"

Gemma:
- Relevancy: {g.get("relevancy")}
- Rating: {g.get("rating")}
- Reason: {g.get("reason")}

Llama3:
- Relevancy: {l.get("relevancy")}
- Rating: {l.get("rating")}
- Reason: {l.get("reason")}

TASK:
- Compare both models
- Decide which is more accurate
- If both are wrong, correct them

EVALUATE BASED ON:
1. Title relevance
2. Description usefulness
3. Persona usefulness

SCORING:
- 9-10 → highly specific and best match
- 7-8 → good match
- 5-6 → moderate
- 3-4 → weak
- 1-2 → irrelevant

REASON RULES:
- Minimum 50 words
- Must explain comparison
- Must justify final rating
- Avoid generic phrases

OUTPUT JSON ONLY:
{{
  "result_number": {result_number},
  "final_relevancy": "High|Medium|Low",
  "final_rating": <1-10>,
  "final_reason": "<detailed explanation>"
}}
"""

        start = time.time()
        text = ""   # ✅ FIX

        try:
            raw = model.generate(prompt)
            text = get_text(raw)

            print("\n🔍 RAW:\n", text[:300])

            parsed = json.loads(text)

        except Exception as e:
            print("❌ ERROR:", e)

            parsed = {
                "result_number": result_number,
                "final_relevancy": "Low",
                "final_rating": 3,
                "final_reason": "Fallback due to parsing/model error"
            }

            text = str(e)   # ✅ FIX

        eval_time = round(time.time() - start, 2)

        # -------------------------------
        # 🔥 SAFETY
        # -------------------------------
        try:
            rating = int(parsed.get("final_rating", 3))
        except:
            rating = 3

        relevancy = parsed.get("final_relevancy") or "Low"
        reason = parsed.get("final_reason") or "No reasoning provided"

        result_obj = {
            "result_number": result_number,
            "query": query,
            "title": title,
            "gemma": g,
            "llama3": l,
            "final_relevancy": relevancy,
            "final_rating": rating,
            "final_reason": reason,
            "evaluation_time_sec": eval_time,
            "model_used": MODEL_NAME
        }

        final_results.append(result_obj)

        print(f"🏁 FINAL → {rating} ({relevancy})")

        # -------------------------------
        # 📊 CLIENT SUMMARY
        # -------------------------------
        allure.attach(
            f"""
🔍 Query:
{query}

📌 Result Title:
{title}

🤖 Model Comparison:
- Gemma → {g.get("rating")} ({g.get("relevancy")})
- Llama3 → {l.get("rating")} ({l.get("relevancy")})

🏁 Final Decision:
- Rating → {rating}/10
- Relevancy → {relevancy}

🧠 Explanation:
{reason}
""",
            name=f"📊 Summary - Result {result_number}",
            attachment_type=allure.attachment_type.TEXT
        )

        # -------------------------------
        # 📎 FINAL JSON
        # -------------------------------
        allure.attach(
            json.dumps(result_obj, indent=2),
            name=f"📎 Final JSON - Result {result_number}",
            attachment_type=allure.attachment_type.JSON
        )

        # -------------------------------
        # 🔍 DEBUG
        # -------------------------------
        allure.attach(
            json.dumps(g, indent=2),
            name="Gemma Input",
            attachment_type=allure.attachment_type.JSON
        )

        allure.attach(
            json.dumps(l, indent=2),
            name="Llama3 Input",
            attachment_type=allure.attachment_type.JSON
        )

        allure.attach(
            text,
            name="Mistral Raw Output",
            attachment_type=allure.attachment_type.TEXT
        )

    # -------------------------------
    # 💾 SAVE
    # -------------------------------
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=4)

    print("\n📁 Saved:", OUTPUT_FILE)
    print("✅ MISTRAL FINAL COMPLETED\n")

    assert len(final_results) > 0