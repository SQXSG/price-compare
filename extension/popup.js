document.querySelectorAll("[data-i18n]").forEach((e) => (e.textContent = _(e.dataset.i18n)));
const msg = document.getElementById("msg");
const btn = document.getElementById("send");
document.getElementById("opt").onclick = () => chrome.runtime.openOptionsPage();
btn.onclick = async () => {
  btn.disabled = true;
  msg.className = ""; msg.textContent = _("sending");
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    await sendToApp(tab, (m) => (msg.textContent = m));
    chrome.runtime.sendMessage({ type: "pc-loop" }); // 讓背景程式待命，幫忙搜尋 momo、蝦皮
    msg.className = "ok"; msg.textContent = _("sent");
  } catch (e) {
    msg.className = "err"; msg.textContent = e.message;
  }
  btn.disabled = false;
};
