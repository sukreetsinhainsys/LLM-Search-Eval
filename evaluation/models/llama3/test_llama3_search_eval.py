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
MODEL_NAME = "llama3"
INPUT_FILE = "../results/electrician.json"

BASE_DIR = os.path.dirname(__file__)
OUTPUT_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "..", "output", "llama3_results.json")
)

# -------------------------------
# 🧩 SAFE TEXT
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
@allure.title("Llama3 Evaluation - Improved Ranking")
def test_llama3_batch():

    print("\n🔥 STARTING LLAMA3 EVALUATION\n")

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

    persona_text = generate_persona(keyword)

    print(f"👤 Persona: {persona_text}")

    final_results = []

    # -------------------------------
    # 🔁 LOOP
    # -------------------------------
    for i, item in enumerate(data):

        print(f"\n🔹 Processing result {i+1}")

        payload = [{
            "result_number": i + 1,
            "result_title": item.get("title") or "No title",
            "description": item.get("description") or "No description"
        }]

        payload_json = json.dumps(payload, indent=2)

        # -------------------------------
        # 🔥 UPDATED PROMPT (KEY FIX)
        # -------------------------------
        prompt = (
            "You are a strict relevancy judge. Return ONLY a JSON array.\n\n"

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

            f"PERSONA:\n{persona_text}\n\n"
            f"KEYWORD: \"{keyword}\"\n\n"

            "EVALUATION RULES:\n"
            "- Evaluate using ALL THREE:\n"
            "  1. Title relevance\n"
            "  2. Description quality\n"
            "  3. Usefulness for persona\n\n"

            "- Do NOT rely only on keyword match\n"
            "- Weak description → lower score\n"
            "- Generic title → lower score\n\n"

            "SCORING:\n"
            "- 9-10 → Highly specific + detailed + best match\n"
            "- 7-8 → Good match but slightly generic\n"
            "- 5-6 → Moderate relevance\n"
            "- 3-4 → Weak relevance\n"
            "- 1-2 → Poor or irrelevant\n\n"

            "STRICT RULES:\n"
            "- DO NOT give same rating to all results\n"
            "- Differentiate results clearly\n"
            "- Only best results can get 9\n\n"

            f"RESULT:\n{payload_json}\n"
        )

        start = time.time()

        parsed = call_llm(model, prompt)

        # -------------------------------
        # 🔥 FORCE FIX
        # -------------------------------
        expected = payload[0]
        item = parsed[0] if parsed else {}

        item["result_number"] = expected["result_number"]

        if not item.get("result_title"):
            item["result_title"] = expected["result_title"]

        if item.get("relevancy") not in ["High", "Medium", "Low"]:
            item["relevancy"] = "Low"

        rating = int(item.get("rating", 3))
        if rating > 10:
            rating = int(rating / 10)

        eval_time = round(time.time() - start, 2)

        result_obj = {
            "result_number": item.get("result_number"),
            "query": keyword,
            "persona": persona_text,
            "result_title": item.get("result_title"),
            "relevancy": item.get("relevancy"),
            "rating": rating,
            "rating_str": str(rating),
            "reason": item.get("reason"),
            "evaluation_time_sec": eval_time,
            "model_used": MODEL_NAME
        }

        final_results.append(result_obj)

        print(f"⭐ {result_obj['result_number']} → {rating}")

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

    assert len(final_results) > 0