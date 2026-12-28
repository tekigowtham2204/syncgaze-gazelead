/* SyncGaze GazeLead Content Script — 1-click user-initiated insert on linkedin.com/in/* only.
 * Performs ZERO background scraping or automated clicking.
 */
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || msg.type !== "GAZELEAD_INSERT" || !msg.text) {
    return;
  }

  // Target LinkedIn connection note textarea or active message composer box.
  const targets = [
    document.querySelector('textarea[name="message"]'),
    document.querySelector('textarea[id="custom-message"]'),
    document.querySelector('div[role="textbox"][contenteditable="true"]'),
    document.activeElement,
  ].filter(Boolean);

  for (const el of targets) {
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      el.focus();
      el.value = msg.text;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      sendResponse({ ok: true, target: el.tagName });
      return true;
    }
    if (el.isContentEditable) {
      el.focus();
      document.execCommand("insertText", false, msg.text);
      sendResponse({ ok: true, target: "contenteditable" });
      return true;
    }
  }

  sendResponse({ ok: false, reason: "No active LinkedIn note or message input found." });
  return true;
});
