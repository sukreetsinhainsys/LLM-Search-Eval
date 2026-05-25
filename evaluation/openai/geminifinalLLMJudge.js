import fs from "fs";
import { GoogleGenerativeAI }
    from "@google/generative-ai";


// ======================================================
// CONFIG
// ======================================================

const GEMINI_API_KEY =
    process.env.GEMINI_API_KEY;

if (!GEMINI_API_KEY) {

    console.error(
        "❌ GEMINI_API_KEY missing"
    );

    process.exit(1);
}

const genAI =
    new GoogleGenerativeAI(
        GEMINI_API_KEY
    );

const model =
    genAI.getGenerativeModel({

        model: "gemini-2.5-pro",

        generationConfig: {

            temperature: 0,

            responseMimeType:
                "application/json"
        }
    });


// ======================================================
// FILE PATHS
// ======================================================

const GPT4O_FILE =
    "./evaluation/openai/evaluation_gpt-4o-mini.json";

const GPT41_FILE =
    "./evaluation/openai/evaluation_gpt-4.1.json";

const OUTPUT_FILE =
    "./evaluation/openai/gemini_final_results.json";


// ======================================================
// HELPERS
// ======================================================

function normalizeWinner(value) {

    const text =
        String(value || "")
            .toLowerCase()
            .trim();

    if (
        text.includes("4.1")
    ) {

        return "gpt-4.1";
    }

    if (
        text.includes("mini")
    ) {

        return "gpt-4o-mini";
    }

    return "hybrid";
}


function normalizeRelevancy(value) {

    const text =
        String(value || "")
            .toLowerCase()
            .trim();

    if (
        text.includes("high")
    ) {

        return "High";
    }

    if (
        text.includes("medium")
    ) {

        return "Medium";
    }

    return "Low";
}


function normalizeRating(value) {

    const num =
        Number(value);

    if (
        isNaN(num)
    ) {

        return 5;
    }

    return Math.max(
        0,
        Math.min(
            10,
            Number(num.toFixed(2))
        )
    );
}


function normalizeConfidence(value) {

    const num =
        Number(value);

    if (
        isNaN(num)
    ) {

        return 0.5;
    }

    return Math.max(
        0,
        Math.min(
            1,
            Number(num.toFixed(2))
        )
    );
}


// ======================================================
// SAFE JSON PARSER
// ======================================================

function safeParse(text) {

    try {

        return JSON.parse(text);

    } catch {

        try {

            const cleaned =
                text
                    .replace(/```json/g, "")
                    .replace(/```/g, "")
                    .trim();

            return JSON.parse(
                cleaned
            );

        } catch {

            try {

                const match =
                    text.match(
                        /\{[\s\S]*\}/
                    );

                if (match) {

                    return JSON.parse(
                        match[0]
                    );
                }

            } catch { }

            return null;
        }
    }
}


// ======================================================
// DCG
// ======================================================

function dcg(scores) {

    return scores.reduce(

        (sum, rel, i) => {

            return (
                sum +
                (
                    rel /
                    Math.log2(i + 2)
                )
            );

        },

        0
    );
}


// ======================================================
// NDCG
// ======================================================

function computeNDCG(results) {

    const ranked =
        [...results]
            .sort(
                (
                    a,
                    b
                ) =>
                    b.final_rating -
                    a.final_rating
            );

    const predicted =
        ranked.map(
            r => r.ground_truth
        );

    const ideal =
        [...predicted]
            .sort(
                (
                    a,
                    b
                ) => b - a
            );

    const predictedDCG =
        dcg(predicted);

    const idealDCG =
        dcg(ideal);

    return (
        predictedDCG /
        (idealDCG || 1)
    );
}


// ======================================================
// MRR
// ======================================================

function computeMRR(results) {

    const sorted =
        [...results]
            .sort(
                (
                    a,
                    b
                ) =>
                    b.final_rating -
                    a.final_rating
            );

    for (
        let i = 0;
        i < sorted.length;
        i++
    ) {

        if (
            sorted[i]
                .ground_truth >= 2
        ) {

            return 1 / (i + 1);
        }
    }

    return 0;
}


// ======================================================
// PRECISION@K
// ======================================================

function precisionAtK(
    results,
    k = 5
) {

    const sorted =
        [...results]
            .sort(
                (
                    a,
                    b
                ) =>
                    b.final_rating -
                    a.final_rating
            )
            .slice(0, k);

    const relevant =
        sorted.filter(
            r =>
                r.ground_truth >= 2
        ).length;

    return (
        relevant / k
    );
}


// ======================================================
// RECALL@K
// ======================================================

function recallAtK(
    results,
    k = 5
) {

    const totalRelevant =
        results.filter(
            r =>
                r.ground_truth >= 2
        ).length;

    const sorted =
        [...results]
            .sort(
                (
                    a,
                    b
                ) =>
                    b.final_rating -
                    a.final_rating
            )
            .slice(0, k);

    const foundRelevant =
        sorted.filter(
            r =>
                r.ground_truth >= 2
        ).length;

    return (
        foundRelevant /
        (totalRelevant || 1)
    );
}


// ======================================================
// READ FILES
// ======================================================

const gpt4oJson = JSON.parse(
    fs.readFileSync(
        GPT4O_FILE,
        "utf8"
    )
);

const gpt41Json = JSON.parse(
    fs.readFileSync(
        GPT41_FILE,
        "utf8"
    )
);

const gpt4oData =
    gpt4oJson.results || [];

const gpt41Data =
    gpt41Json.results || [];


// ======================================================
// MAP GPT4.1
// ======================================================

const gpt41Map = {};

for (const item of gpt41Data) {

    gpt41Map[item.rank] = item;
}


// ======================================================
// FINAL RESULTS
// ======================================================

const finalResults = [];


// ======================================================
// GEMINI JUDGE
// ======================================================

async function judgeResult(
    gpt4o,
    gpt41
) {

    const prompt = `
Evaluate which model provides
the more accurate relevance assessment
for the given query and search result.

Focus on:
- semantic relevance
- contextual alignment
- intent satisfaction
- reasoning quality

QUERY:
${gpt4o.query}

TITLE:
${gpt4o.title}

DESCRIPTION:
${gpt4o.description}

==================================================

GPT-4o-mini Evaluation

Rating:
${gpt4o.rating}

Relevancy:
${gpt4o.relevancy}

Reason:
${gpt4o.reason}

==================================================

GPT-4.1 Evaluation

Rating:
${gpt41.rating}

Relevancy:
${gpt41.relevancy}

Reason:
${gpt41.reason}

==================================================

Return ONLY valid JSON with fields:

winner
final_rating
final_relevancy
confidence
final_reason
`;

    try {

        const response =
            await model.generateContent(
                prompt
            );

        let raw = "";

        try {

            raw =
                response.response
                    .candidates[0]
                    .content
                    .parts[0]
                    .text;

        } catch {

            raw =
                response.response.text();
        }

        console.log(
            "\n=========== GEMINI RAW ===========\n"
        );

        console.log(raw);

        const parsed =
            safeParse(raw);

        if (!parsed) {

            throw new Error(
                "Failed to parse Gemini response"
            );
        }

        return {

            winner:
                normalizeWinner(
                    parsed.winner
                ),

            final_rating:
                normalizeRating(
                    parsed.final_rating
                ),

            final_relevancy:
                normalizeRelevancy(
                    parsed.final_relevancy
                ),

            confidence:
                normalizeConfidence(
                    parsed.confidence
                ),

            final_reason:
                parsed.final_reason ||
                "No reason provided"
        };

    } catch (error) {

        console.error(
            "\n❌ GEMINI ERROR\n"
        );

        console.error(error);

        // SAFE FALLBACK
        const avgScore =
            (
                Number(gpt4o.rating || 0) +
                Number(gpt41.rating || 0)
            ) / 2;

        return {

            winner: "hybrid",

            final_rating:
                normalizeRating(
                    avgScore
                ),

            final_relevancy:
                avgScore >= 8
                    ? "High"
                    : avgScore >= 5
                        ? "Medium"
                        : "Low",

            confidence: 0.4,

            final_reason:
                "Fallback due to Gemini parsing failure"
        };
    }
}


// ======================================================
// MAIN
// ======================================================

async function run() {

    console.log(
        "\n🚀 STARTING GEMINI FINAL JUDGE\n"
    );

    let gpt4oWins = 0;
    let gpt41Wins = 0;
    let hybridWins = 0;

    for (const gpt4o of gpt4oData) {

        const gpt41 =
            gpt41Map[
            gpt4o.rank
            ];

        if (!gpt41) continue;

        console.log(
            `\n🔹 ${gpt4o.rank}/${gpt4oData.length}`
        );

        const start =
            Date.now();

        const judged =
            await judgeResult(
                gpt4o,
                gpt41
            );

        if (
            judged.winner ===
            "gpt-4.1"
        ) {

            gpt41Wins++;

        } else if (
            judged.winner ===
            "gpt-4o-mini"
        ) {

            gpt4oWins++;

        } else {

            hybridWins++;
        }

        const evaluationTime =
            Math.round(
                (
                    Date.now() - start
                ) / 1000
            );

        finalResults.push({

            rank:
                gpt4o.rank,

            query:
                gpt4o.query,

            title:
                gpt4o.title,

            description:
                gpt4o.description,

            gpt4o_rating:
                gpt4o.rating,

            gpt41_rating:
                gpt41.rating,

            final_rating:
                judged.final_rating,

            final_relevancy:
                judged.final_relevancy,

            ground_truth:
                Number(
                    gpt4o.ground_truth || 0
                ),

            winner:
                judged.winner,

            confidence:
                judged.confidence,

            final_reason:
                judged.final_reason,

            evaluation_time_sec:
                evaluationTime
        });
    }


    // ======================================================
    // METRICS
    // ======================================================

    const ndcg =
        computeNDCG(
            finalResults
        );

    const mrr =
        computeMRR(
            finalResults
        );

    const precision5 =
        precisionAtK(
            finalResults,
            5
        );

    const recall5 =
        recallAtK(
            finalResults,
            5
        );


    // ======================================================
    // SUMMARY
    // ======================================================

    const summary = {

        total_results:
            finalResults.length,

        gpt4o_wins:
            gpt4oWins,

        gpt41_wins:
            gpt41Wins,

        hybrid:
            hybridWins,

        ndcg:
            Number(
                ndcg.toFixed(3)
            ),

        mrr:
            Number(
                mrr.toFixed(3)
            ),

        precision_at_5:
            Number(
                precision5.toFixed(3)
            ),

        recall_at_5:
            Number(
                recall5.toFixed(3)
            )
    };


    // ======================================================
    // SAVE
    // ======================================================

    fs.writeFileSync(

        OUTPUT_FILE,

        JSON.stringify(
            {
                summary,
                results:
                    finalResults
            },
            null,
            2
        )
    );

    console.log(
        "\n✅ COMPLETED\n"
    );

    console.log(summary);
}


run();