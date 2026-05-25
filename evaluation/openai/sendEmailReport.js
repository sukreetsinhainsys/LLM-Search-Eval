import nodemailer from "nodemailer";
import fs from "fs";
import dotenv from "dotenv";

// 🔹 Load env file
dotenv.config({ path: "D:/ai-search-testing/evaluation/pass.env" });

// ================= EMAIL FUNCTION =================
export async function sendEmailReport(filePath, modelName) {

    console.log("📧 Preparing email...");
    console.log("EMAIL_USER:", process.env.EMAIL_USER);

    // 🔹 Validate env variables
    if (!process.env.EMAIL_USER || !process.env.EMAIL_PASS || !process.env.EMAIL_TO) {
        console.error("❌ Missing environment variables. Check pass.env file.");
        return;
    }

    // 🔹 Validate file exists
    if (!fs.existsSync(filePath)) {
        console.error("❌ File not found:", filePath);
        return;
    }

    // 🔹 Create transporter
    const transporter = nodemailer.createTransport({
        service: "gmail",
        auth: {
            user: process.env.EMAIL_USER,
            pass: process.env.EMAIL_PASS
        }
    });

    // 🔹 Email options
    const mailOptions = {
        from: process.env.EMAIL_USER,
        to: process.env.EMAIL_TO,
        subject: `AI Evaluation Report - ${modelName}`,
        text: `
Hello,

Your AI evaluation report for model "${modelName}" is attached.

Regards,
Automation Script
        `,
        attachments: [
            {
                filename: `evaluation_${modelName}.json`,
                content: fs.readFileSync(filePath)
            }
        ]
    };

    // 🔹 Send email
    try {
        const info = await transporter.sendMail(mailOptions);
        console.log("✅ Email sent successfully!");
        console.log("Message ID:", info.messageId);
    } catch (error) {
        console.error("❌ Email failed:", error.message);
    }
}