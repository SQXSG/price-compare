const msg = document.getElementById("msg");
const btn = document.getElementById("send");
document.getElementById("opt").onclick = () => chrome.runtime.openOptionsPage();
btn.onclick = async () => {
  btn.disabled = true;
  msg.className = ""; msg.textContent = "傳送中…";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    await sendToApp(tab);
    msg.className = "ok"; msg.textContent = "已送出！結果會顯示在桌面程式並寫入 Excel。";
  } catch (e) {
    msg.className = "err"; msg.textContent = e.message;
  }
  btn.disabled = false;
};
