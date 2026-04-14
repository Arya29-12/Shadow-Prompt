# ShadowPrompt – AI Privacy Firewall

ShadowPrompt is a browser extension that protects sensitive data from being exposed to AI tools like ChatGPT, Gemini, and Claude.

## 🚀 Features
- Intercepts prompts before sending to AI
- Detects sensitive data (emails, phone numbers, API keys)
- Automatically sanitizes prompts using placeholder masking
- Prevents data leakage to external AI systems
- Restores original data in AI responses (client-side)
- Works in real-time with streaming responses

## 🛠️ Tech Stack
- JavaScript (Vanilla)
- Chrome Extension (Manifest V3)
- DOM MutationObserver
- Regex-based detection

## 🔒 Use Cases
- Secure AI usage in corporate environments
- Prevent accidental data leaks
- Safe usage for students, developers, and organizations

## ⚡ How It Works
1. User types a prompt
2. Extension intercepts request
3. Sensitive data is detected and masked
4. Only sanitized prompt is sent to AI
5. Response is restored locally for the user

## 📌 Status
V1 Complete: Intercept + Detect + Sanitize + Restore

## 🔮 Future Work
- Real-time detection while typing
- Advanced NER-based detection
- Risk scoring and dashboard
- Backend policy engine

---

**Built for privacy-first AI usage**
