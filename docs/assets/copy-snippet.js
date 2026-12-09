document.querySelectorAll(".copy-code").forEach((button) => {
  const targetId = button.getAttribute("aria-controls");
  const target = targetId ? document.getElementById(targetId) : null;
  if (!target) return;
  const container = button.closest("figure, .pub-cite");
  const status = container ? container.querySelector(".copy-status") : null;
  const label = button.dataset.copyLabel || "Teks";

  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(target.textContent.trim());
      if (status) status.textContent = `${label} disalin.`;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(target);
      target.focus?.();
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      if (status) status.textContent = `${label} dipilih. Salin secara manual.`;
    }
  });
});

// Automatically open the results disclosure when navigating directly to #hasil.
function openResultsIfTargeted() {
  if (location.hash === "#hasil") {
    const disclosure = document.querySelector(".results-disclosure");
    if (disclosure) disclosure.open = true;
  }
}
window.addEventListener("hashchange", openResultsIfTargeted);
openResultsIfTargeted();
document.querySelectorAll('a[href="#hasil"]').forEach((link) => {
  link.addEventListener("click", () => {
    const disclosure = document.querySelector(".results-disclosure");
    if (disclosure) disclosure.open = true;
  });
});
