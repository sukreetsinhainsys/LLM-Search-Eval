import fs from "fs";
import OpenAI from "openai";

const INPUT_FILE = "D:/ai-search-testing/results/lightingcontrols_bidsOnUI.json";
const TOP_K = 5;

//  MULTIPLE MODELS
const MODELS = ["gpt-4o-mini", "gpt-4.1"];

const client = new OpenAI({
    apiKey: process.env.OPENAI_API_KEY,
});

// ================= LOAD =================
function loadInput() {
    if (!fs.existsSync(INPUT_FILE)) {
        console.error(" Input file not found:", INPUT_FILE);
        process.exit(1);
    }
    return JSON.parse(fs.readFileSync(INPUT_FILE, "utf-8"));
}

// ================= PROMPT =================
function buildPrompt(context, bid) {
    return `You are a strict and objective evaluator.

TASK:
Evaluate how relevant the given bid is to the user's intent.

CONTEXT:
Keyword: ${context.keyword}
Expanded Query: ${context.expanded_query}
Persona: ${context.persona}

BID:
Title: ${bid.title}
Description: ${bid.description}

Additional Signal:
LLM Score (0-10): ${bid.llm_score}

--------------------------------------------------

UNDERSTAND THE INTENT:

- Identify the CORE intent from the keyword and expanded query
- Identify REQUIRED concepts (what MUST be present)
- Identify RELATED concepts (optional but helpful)
- Identify IRRELEVANT or loosely related concepts

--------------------------------------------------

SCORING RULES (STRICT):

You MUST score based only on explicit evidence in the bid.

Rating scale (1 to 10):

10 → Exact match  
8–9 → Strongly relevant  
6–7 → Moderately relevant  
4–5 → Weak relevance  
1–3 → Not relevant  

--------------------------------------------------

STRICT EVALUATION RULES:

- DO NOT assume relevance
- DO NOT overgeneralize
- DO NOT infer missing details
- Missing required concepts → downgrade
- Be conservative

--------------------------------------------------

OUTPUT REQUIREMENTS:

Return ONLY valid JSON. Do not include any text outside JSON.

{
  "rating": number (1-10),
  "relevancy": "High | Medium | Low",
  "predicted_binary": 1 if rating >= 8 else 0,
  "confidence": number (0-1),
  "reason": "Short(40-60 Words)"
}
`;
}

// ================= OPENAI =================
async function evaluateBid(context, bid, MODEL_NAME) {
    const start = Date.now();

    const response = await client.responses.create({
        model: MODEL_NAME,
        input: buildPrompt(context, bid),
        text: { format: { type: "json_object" } }
    });

    const output = JSON.parse(response.output_text);

    return {
        ...output,

        raw_model_output: response.output_text,

        evaluation_time:
            Math.round((Date.now() - start) / 1000)
    };
}

// ================= GROUND TRUTH =================
function getGroundTruth(bid, context = {}) {
    const keyword = context.keyword || "";
    const expanded = context.expanded_query || "";

    const text = (
        bid.title + " " + bid.description
    ).toLowerCase();

    const queryText = `
        ${context.keyword}
        ${context.expanded_query}
    `.toLowerCase();

    const queryWords = [
        ...new Set(
            queryText
                .split(/\W+/)
                .filter(w => w.length > 2)
        )
    ];

    let matchedWords = 0;

    for (const word of queryWords) {

        if (text.includes(word)) {
            matchedWords++;
        }
    }

    const score =
        matchedWords / queryWords.length;

    // Graded relevance
    if (score >= 0.6) return 3;

    if (score >= 0.4) return 2;

    if (score >= 0.2) return 1;

    return 0;
}

// ================= METRICS =================
function computeF1(yTrue, yPred) {

    let tp = 0;
    let fp = 0;
    let fn = 0;

    for (let i = 0; i < yTrue.length; i++) {

        if (yTrue[i] === 1 && yPred[i] === 1) tp++;

        else if (yTrue[i] === 0 && yPred[i] === 1) fp++;

        else if (yTrue[i] === 1 && yPred[i] === 0) fn++;
    }

    const precision =
        (tp + fp) === 0 ? 0 : tp / (tp + fp);

    const recall =
        (tp + fn) === 0 ? 0 : tp / (tp + fn);

    const f1 =
        (precision + recall) === 0
            ? 0
            : (2 * precision * recall) / (precision + recall);

    return {
        precision,
        recall,
        f1,
        tp,
        fp,
        fn
    };
}

function dcg(scores) {
    return scores.reduce((sum, rel, i) =>
        sum + (rel / Math.log2(i + 2)), 0);
}

function computeNDCG(yTrue, yScores) {

    const ranked = yScores
        .map((score, idx) => ({
            score,
            relevance: yTrue[idx]
        }))
        .sort((a, b) => b.score - a.score);

    const dcg = ranked.reduce((sum, item, i) => {
        return sum + (
            item.relevance / Math.log2(i + 2)
        );
    }, 0);

    const ideal = [...yTrue]
        .sort((a, b) => b - a);

    const idcg = ideal.reduce((sum, rel, i) => {
        return sum + (
            rel / Math.log2(i + 2)
        );
    }, 0);

    return idcg === 0 ? 0 : dcg / idcg;
}

function computeNDCGAtK(yTrue, yScores, k) {

    const rankedIdx = yScores
        .map((score, idx) => ({
            score,
            idx
        }))
        .sort((a, b) => b.score - a.score)
        .slice(0, k);

    const dcg = rankedIdx.reduce((sum, item, rank) => {

        const rel = yTrue[item.idx];

        return sum + (
            (Math.pow(2, rel) - 1)
            / Math.log2(rank + 2)
        );

    }, 0);

    const ideal = [...yTrue]
        .sort((a, b) => b - a)
        .slice(0, k);

    const idcg = ideal.reduce((sum, rel, rank) => {

        return sum + (
            (Math.pow(2, rel) - 1)
            / Math.log2(rank + 2)
        );

    }, 0);

    return idcg === 0 ? 0 : dcg / idcg;
}

function precisionAtK(yTrue, yScores, k) {
    const idx = yScores.map((s, i) => [s, i])
        .sort((a, b) => b[0] - a[0])
        .slice(0, k)
        .map(x => x[1]);

    return idx.filter(i => yTrue[i] === 1).length / k;
}

function recallAtK(yTrue, yScores, k) {
    const totalRelevant = yTrue.filter(x => x === 1).length;

    const idx = yScores.map((s, i) => [s, i])
        .sort((a, b) => b[0] - a[0])
        .slice(0, k)
        .map(x => x[1]);

    return idx.filter(i => yTrue[i] === 1).length / (totalRelevant || 1);
}

function computeMRR(yTrue, yScores) {
    const idx = yScores.map((s, i) => [s, i])
        .sort((a, b) => b[0] - a[0])
        .map(x => x[1]);

    for (let i = 0; i < idx.length; i++) {
        if (yTrue[idx[i]] === 1) return 1 / (i + 1);
    }
    return 0;
}

function computeP95Latency(results) {
    const times = results.map(r => r.evaluation_time).sort((a, b) => a - b);
    const index = Math.ceil(0.95 * times.length) - 1;
    return times[index] || 0;
}

// ================= RUN PER MODEL =================
async function runEvaluation(MODEL_NAME) {
    console.log(` Running for ${MODEL_NAME}`);

    const data = loadInput();

    const context = {
        keyword: data.keyword,
        expanded_query: data.classification.expanded_query,
        persona: data.classification.matched_persona.persona
    };

    const bids = data.bids;
    let results = [];

    for (let i = 0; i < bids.length; i++) {
        console.log(`🔹 ${i + 1}/${bids.length}`);

        const evalResult = await evaluateBid(context, bids[i], MODEL_NAME);

        results.push({
            rank: i + 1,
            query: context.keyword,
            title: bids[i].title,
            description: bids[i].description,
            raw_llm_score: bids[i].llm_score,
            rating: evalResult.rating,
            relevancy: evalResult.relevancy,
            predicted_binary: evalResult.predicted_binary,
            ground_truth: getGroundTruth(
                bids[i],
                context
            ),
            raw_model_output: evalResult.raw_model_output,
            reason: evalResult.reason,
            confidence: evalResult.confidence,
            evaluation_time: evalResult.evaluation_time
        });
    }
    const yTrue = results.map(r => r.ground_truth);
    const yPred = results.map(r => r.predicted_binary);
    const yScores = results.map(r => r.rating);

    const summary = {
        total_results: results.length,
        f1: computeF1(yTrue, yPred),
        ndcg: computeNDCG(yTrue, yScores),
        "ndcg@5": computeNDCGAtK(yTrue, yScores, 5),
        "ndcg@10": computeNDCGAtK(yTrue, yScores, 10),
        "precision@k": precisionAtK(yTrue, yScores, TOP_K),
        "precision@5": precisionAtK(yTrue, yScores, 5),
        "recall@k": recallAtK(yTrue, yScores, TOP_K),
        mrr: computeMRR(yTrue, yScores),
        p95_latency: computeP95Latency(results)
    };

    const finalOutput = {
        model: MODEL_NAME,
        summary,
        results
    };

    const OUTPUT_FILE = `D:/ai-search-testing/evaluation/openai/evaluation_${MODEL_NAME}.json`;

    fs.writeFileSync(OUTPUT_FILE, JSON.stringify(finalOutput, null, 2));

    console.log(`Done for ${MODEL_NAME}`);
}

// ================= MAIN =================
(async () => {
    for (const model of MODELS) {
        await runEvaluation(model);
    }
})();