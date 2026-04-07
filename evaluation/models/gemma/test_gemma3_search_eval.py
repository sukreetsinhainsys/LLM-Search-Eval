import json
import time
import os
import re
import pytest
import allure
from deepeval.models import OllamaModel

# -------------------------------
# ⚙️ CONFIG
# -------------------------------
MODEL_NAME = "gemma3:4b"

INPUT_FILE = "../results/electrician.json"

BASE_DIR = os.path.dirname(__file__)
OUTPUT_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "output", "gemma3_results.json")
)

# -------------------------------
# 🧩 SAFE TEXT EXTRACTOR
# -------------------------------
def get_text(response):
    return response[0] if isinstance(response, tuple) else str(response)

# -------------------------------
# 🧩 JSON EXTRACTOR
# -------------------------------
def extract_json_array(text):
    try:
        return json.loads(text)
    except:
        pass

    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except:
            pass

    return None

# -------------------------------
# 🧠 PERSONA
# -------------------------------
def generate_persona(query):
    return f"A skilled electrician or electrical service professional with hands-on experience, searching for '{query}' related work or service opportunities, focusing strictly on relevant electrical domain results."

# -------------------------------
# 🔁 LLM CALL
# -------------------------------
def call_llm(model, prompt, retries=3):
    for i in range(retries):
        raw = model.generate(prompt)
        text = get_text(raw)

        print("\n🔍 RAW RESPONSE:\n", text[:300])

        parsed = extract_json_array(text)
        if parsed:
            return parsed

        print(f"⚠️ Retry {i+1}...")

    return None

# -------------------------------
# 🧪 TEST
# -------------------------------
@allure.title("Gemma Evaluation - Strict Judge (Single Execution)")
def test_gemma_batch():

    print("\n🔥 STARTING GEMMA EVALUATION (ONE BY ONE)\n")

    with open(INPUT_FILE, encoding="utf-8") as f:
        data = json.load(f)

    print(f"✅ Loaded {len(data)} records")

    model = OllamaModel(model=MODEL_NAME, temperature=0.0)

    # -------------------------------
    # 🔥 KEYWORD LOGIC
    # -------------------------------
    file_name = os.path.basename(INPUT_FILE).lower()

    if "electric" in file_name:
        default_query = "electrician services"
    else:
        default_query = "services"

    keyword = data[0].get("query", default_query)

    persona = generate_persona(keyword)

    print(f"👤 Persona: {persona}")

    final_results = []

    # -------------------------------
    # 🔁 SINGLE LOOP
    # -------------------------------
    for i, item in enumerate(data):

        print(f"\n🔹 Processing result {i+1}")

        payload = [{
            "result_number": i + 1,
            "result_title": item.get("title", ""),
            "description": item.get("description", "")
        }]

        payload_json = json.dumps(payload, indent=2)

        # ✅ FIXED INDENTATION HERE
        prompt = (
            "You are a strict relevancy judge. Analyze the results and return ONLY a JSON array.\n"
            "Use double quotes for all fields and values.\n\n"

            "FORMAT:\n"
            "[{\n"
            '  "result_number": <int>,\n'
            '  "result_title": "<string>",\n'
            '  "relevancy": "High" | "Medium" | "Low",\n'
            '  "rating": <1-10>,\n'
                        'reason": "<Detailed explanation (50-100 words) explaining: \
1. How the title matches the keyword, \
2. What the description adds (or lacks), \
3. How useful it is for the persona, \
4. Why this rating was assigned compared to other results>"'
            "}]\n\n"

            f"PERSONA:\n{persona}\n\n"
            f"KEYWORD: \"{keyword}\"\n\n"

            "RULES:\n"
            "- Evaluate ALL results (title + description)\n"
            "- Relevance MUST be based primarily on how well the result satisfies the KEYWORD intent\n"
            "- Persona provides context, but MUST NOT override keyword intent\n\n"

            "SCORING GUIDELINES:\n"
            "- High (8-10): Direct, specific, and complete match to the keyword intent\n"
            "- Medium (5-7): Partial or generic match, lacks detail or specificity\n"
            "- Low (1-4): Weak, indirect, or unrelated to the keyword\n\n"

            "STRICT EVALUATION RULES:\n"
            "- Do NOT assume relevance based only on domain similarity\n"
            "- Prefer specificity over generic matches\n"
            "- Penalize vague or unclear results\n"
            "- Different results MUST have different ratings if relevance differs\n"
            "- Avoid giving all results the same score\n\n"

            "- Keep same result_number\n"
            "- No extra text outside JSON\n\n"

            f"RESULTS (1 item):\n{payload_json}\n"
        )

        start = time.time()

        parsed = call_llm(model, prompt)

        if not parsed:
            print("❌ Failed, skipping...")
            continue

        eval_time = round(time.time() - start, 2)

        item = parsed[0]

        rating = int(item.get("rating", 0))
        if rating > 10:
            rating = int(rating / 10)

        result_obj = {
            "result_number": item.get("result_number"),
            "query": keyword,
            "persona": persona,
            "result_title": item.get("result_title"),
            "relevancy": item.get("relevancy"),
            "rating": rating,
            "rating_str": str(rating),
            "reason": item.get("reason"),
            "evaluation_time_sec": eval_time,
            "model_used": MODEL_NAME
        }

        final_results.append(result_obj)

        print(f"⭐ {result_obj['result_number']} → {rating} ({result_obj['relevancy']})")

        allure.attach(
            json.dumps(result_obj, indent=2),
            name=f"Result {result_obj['result_number']}",
            attachment_type=allure.attachment_type.JSON
        )

    # -------------------------------
    # 💾 SAVE
    # -------------------------------
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=4)

    print("\n📁 Saved:", OUTPUT_FILE)
    print("✅ GEMMA EVALUATION COMPLETED\n")

    assert len(final_results) > 0