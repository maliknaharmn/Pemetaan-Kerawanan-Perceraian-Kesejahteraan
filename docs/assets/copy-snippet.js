const copyButton = document.querySelector(".copy-code");
const code = document.getElementById("colab-code");
const copyStatus = document.querySelector(".copy-status");

copyButton.hidden = false;
copyButton.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(code.textContent);
    copyStatus.textContent = "Script disalin.";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(code);
    code.parentElement.focus();
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    copyStatus.textContent = "Script dipilih. Salin secara manual.";
  }
});
