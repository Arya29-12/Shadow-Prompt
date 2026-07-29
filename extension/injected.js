console.log("ShadowPrompt injected script loaded");
// -----------------------------
// 📦 STANDARD ENTITY CONTRACT
// Every detection stage reads/writes this shape.
// -----------------------------

/*
{
  text: "...original or current text...",
  entities: [
    {
      type: "email",
      value: "john@gmail.com",
      placeholder: "[EMAIL_1]",   // assigned by sanitizer, not detector
      span: { start: 15, end: 29 },
      source_stage: "regex",
      confidence: 1.0
    }
  ]
}
*/
const SOURCE_STAGE = {
  REGEX: "regex"
};

// -----------------------------
// 🧠 GLOBAL MAP
// -----------------------------
let lastProcessingResult = {
  text: "",
  entities: []
};

// -----------------------------
// 🔍 DETECT (regex stage)
// Detectors ONLY find entities. They know nothing about
// placeholders or sanitization — just { type, value, span, source_stage, confidence }.
// -----------------------------
function detectSensitive(text) {
  const patterns = {
    email: /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi,
    phone: /\b\d{10}\b/g,
    apiKey: /\b(sk-[a-zA-Z0-9]{20,})\b/g
  };

  const entities = [];

  for (const type of Object.keys(patterns)) {
    const regex = patterns[type];
    let match;
    while ((match = regex.exec(text)) !== null) {
      entities.push({
        type,
        value: match[0],
        span: { start: match.index, end: match.index + match[0].length },
        source_stage: SOURCE_STAGE.REGEX,
        confidence: 1.0
      });
    }
  }

  // sort by position so downstream stages / sanitizer can rely on order
  entities.sort((a, b) => a.span.start - b.span.start);
  return entities;
}

// -----------------------------
// 🧼 SANITIZE (fully generic)
// Knows NOTHING about entity types (email/phone/apiKey/etc).
// Just takes text + entities[] and masks each span,
// assigning a placeholder per (type, occurrence).
// Adding a new detector (NER, LLM, policy engine) needs
// zero changes here.
// -----------------------------
function sanitize(text, entities) {
  const counters = {};
  const enriched = [];

  // replace from the end so earlier offsets stay valid
  const ordered = [...entities].sort((a, b) => b.span.start - a.span.start);

  let cleaned = text;

  for (const entity of ordered) {
    counters[entity.type] = (counters[entity.type] || 0) + 1;
    const label = entity.type.toUpperCase();
    const placeholder = `[${label}_${counters[entity.type]}]`;

    cleaned =
      cleaned.slice(0, entity.span.start) +
      placeholder +
      cleaned.slice(entity.span.end);

    enriched.push({ ...entity, placeholder });
  }

  // restore original (ascending) order for the returned entity list
  enriched.sort((a, b) => a.span.start - b.span.start);

  return {
    text: cleaned,
    entities: enriched
  };
}

// -----------------------------
// 🔁 RESTORE (generic — placeholder agnostic)
// Takes text + entities[] explicitly, no hidden global lookups.
// Fixed: build "restored" correctly via replaceAll per entity.
// -----------------------------
function restore(text, entities) {
  let restored = text;

  entities.forEach((entity) => {
    restored = restored.replaceAll(entity.placeholder, entity.value);
  });

  return restored;
}

// -----------------------------
// 🧠 EXTRACT PROMPT
// -----------------------------
function extractPrompt(body) {
  try {
    return body?.messages?.slice(-1)[0]?.content?.parts?.[0] || "";
  } catch {
    return "";
  }
}

// -----------------------------
// 🧠 REPLACE PROMPT
// -----------------------------
function replacePrompt(body, newText) {
  try {
    body.messages[body.messages.length - 1].content.parts[0] = newText;
  } catch {}
  return body;
}
/*
PIPELINE

Original Prompt
      │
      ▼
Detection Stage(s) — Regex → NER → Local LLM → Enterprise Policies
      │  (each stage ONLY returns entities[])
      ▼
Entity Contract  { text, entities[] }
      │
      ▼
Generic Sanitize (type-agnostic, placeholder + mask)
      │
      ▼
Send to AI
      │
      ▼
Streaming Response
      │
      ▼
Generic Restore (placeholder agnostic)
      │
      ▼
User Sees Original Values

Adding a new detection stage only means adding a function that
returns entities[] in the standard shape. sanitize() and restore()
never need to change.
*/
// -----------------------------
// 🚫 FETCH INTERCEPT (REQUEST ONLY)
// -----------------------------
const originalFetch = window.fetch;

window.fetch = async function (...args) {
  let [url, config] = args;

  try {
    if (config?.body && typeof config.body === "string") {
      let body;

      try {
        body = JSON.parse(config.body);
      } catch {
        return originalFetch.apply(this, args);
      }

      const prompt = extractPrompt(body);

      if (prompt) {
        console.log("Captured prompt:", prompt);

        const entities = detectSensitive(prompt);

        if (entities.length > 0) {
          const issues = [...new Set(entities.map((e) => e.type))];
          console.log("Sensitive detected:", issues);

          const processingResult = sanitize(prompt, entities);

          lastProcessingResult = processingResult;

          body = replacePrompt(body, processingResult.text);
          config.body = JSON.stringify(body);

          alert("Sensitive data detected: " + issues.join(", "));
        }
      }
    }
  } catch (err) {
    console.log("Intercept error:", err);
  }

  return originalFetch.apply(this, [url, config]);
};

// -----------------------------
// 👀 SAFE TEXT NODE RESTORE (generic, no hardcoded placeholder checks)
// -----------------------------
function restoreTextNodes(node) {
  if (!node) return;

  if (node.nodeType === Node.TEXT_NODE) {
    if (lastProcessingResult.entities.length > 0) {
      node.nodeValue = restore(node.nodeValue, lastProcessingResult.entities);
    }
  }

  node.childNodes.forEach(restoreTextNodes);
}

// -----------------------------
// 🔭 OBSERVE + DEBOUNCE
// Watches childList AND characterData so streamed text that lands
// as fragmented mutations still gets caught, then re-scans the
// whole body once the burst of mutations settles.
// -----------------------------
function observeResponses() {
  let debounceTimer = null;

  const observer = new MutationObserver(() => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      restoreTextNodes(document.body);
    }, 150);
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true
  });
}

observeResponses();