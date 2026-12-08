const $ = (id) => document.getElementById(id);
chrome.storage.local.get({ port: 52525, token: "" }).then((s) => { $("port").value = s.port; $("token").value = s.token; });
$("save").onclick = async () => {
  const port = parseInt($("port").value, 10) || 52525;
  const token = $("token").value.trim();
  await chrome.storage.local.set({ port, token });
  try {
    const r = await fetch(`http://127.0.0.1:${port}/ping`, { headers: { "X-PC-Token": token } });
    const j = await r.json();
    $("st").textContent = j.authed ? "✓ 連線成功" : "✖ 有連到程式，但配對碼不對";
  } catch (e) {
    $("st").textContent = "✖ 連不到桌面程式，請確認程式已開啟";
  }
};
