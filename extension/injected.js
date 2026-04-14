console.log("ShadowPrompt injected script loaded");

// -----------------------------
// 🧠 GLOBAL MAP
// -----------------------------
let lastMap = {};

// -----------------------------
// 🔍 DETECT
// -----------------------------
function detectSensitive(text) {
  const patterns = {
    email: /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i,
    phone: /\b\d{10}\b/,
    apiKey: /\b(sk-[a-zA-Z0-9]{20,})\b/
  };

  return Object.keys(patterns).filter((k) => patterns[k].test(text));
}

// -----------------------------
// 🧼 SANITIZE
// -----------------------------
function sanitize(text) {
  const map = {};
  let i = 1;

  let cleaned = text
    .replace(/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi, (m) => {
      const key = `[EMAIL_${i++}]`;
      map[key] = m;
      return key;
    })
    .replace(/\b\d{10}\b/g, (m) => {
      const key = `[PHONE_${i++}]`;
      map[key] = m;
      return key;
    })
    .replace(/\b(sk-[a-zA-Z0-9]{20,})\b/g, (m) => {
      const key = `[API_KEY_${i++}]`;
      map[key] = m;
      return key;
    });

  return { cleaned, map };
}

// -----------------------------
// 🔁 RESTORE
// -----------------------------
function restore(text) {
  let restored = text;

  for (const key in lastMap) {
    restored = restored.replaceAll(key, lastMap[key]);
  }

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

        const issues = detectSensitive(prompt);

        if (issues.length > 0) {
          console.log("Sensitive detected:", issues);

          const { cleaned, map } = sanitize(prompt);
          lastMap = map;

          body = replacePrompt(body, cleaned);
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
// 👀 SAFE TEXT NODE RESTORE
// -----------------------------
function restoreTextNodes(node) {
  if (!node) return;

  // if it's a text node
  if (node.nodeType === Node.TEXT_NODE) {
    let text = node.nodeValue;

    if (
      text.includes("[EMAIL_") ||
      text.includes("[PHONE_") ||
      text.includes("[API_KEY_")
    ) {
      node.nodeValue = restore(text);
    }
  }

  // recursively check children
  node.childNodes.forEach(restoreTextNodes);
}

function observeResponses() {
  const observer = new MutationObserver((mutations) => {
    mutations.forEach((mutation) => {
      mutation.addedNodes.forEach((node) => {
        restoreTextNodes(node);
      });
    });
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true
  });
}

observeResponses();

