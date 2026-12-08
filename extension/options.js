const $ = (id) => document.getElementById(id);
document.querySelectorAll("[data-i18n]").forEach((e) => (e.textContent = _(e.dataset.i18n)));
document.title = _("optTitle");
chrome.storage.local.get({ port: 52525, token: "" }).then((s) => { $("port").value = s.port; $("token").value = s.token; });
$("save").onclick = async () => {
  const port = parseInt($("port").value, 10) || 52525;
  const token = $("token").value.trim();
  await chrome.storage.local.set({ port, token });
  try {
    const r = await fetch(`http://127.0.0.1:${port}/check`, { method: "POST", headers: token ? { "X-PC-Token": token } : {} });
    const j = await r.json();
    $("st").textContent = j.authed ? _("optOk") : _("optBadToken");
  } catch (e) {
    $("st").textContent = _("optNoApp");
  }
};
