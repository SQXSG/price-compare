"""用 Claude（含網頁搜尋 / 網頁讀取工具）辨識商品並到其他網站找相同商品。"""
import json
import re

import anthropic

import i18n

SYSTEM = """你是比價助理。使用者會給你一個商品網頁的網址，以及程式先抓到的網頁內容（可能不完整或抓取失敗）。

請依序完成：
1. 辨識這個商品：名稱、品牌、型號、價格、幣別、重要規格。若提供的內容不足，用 web_fetch 讀取原網址。
2. 用 web_search 到「其他」購物網站或品牌官網找「同一個商品」（同品牌、同型號、同規格/容量/顏色）。優先找使用者所在地區的商店。必要時用 web_fetch 打開商品頁確認價格。
3. 盡量找到 3 到 8 個不同網站的報價。規格不同但很接近的商品可以列入，但 match 標為「相近」並在 note 說明差異。找不到價格就不要編造，price 填 null。

最後只輸出一段 JSON，放在 <result> 與 </result> 之間，格式如下（所有文字用繁體中文）：
<result>
{
  "product": {"name": "", "brand": "", "model": "", "price": 0, "currency": "TWD",
               "specs": {"規格名稱": "值"}, "site": "原網站名稱", "url": "原網址"},
  "offers": [
    {"site": "網站名稱", "title": "該網站上的商品標題", "price": 0, "currency": "TWD",
     "url": "商品頁網址", "match": "相同" 或 "相近", "in_stock": true/false/null, "note": ""}
  ],
  "summary": "一兩句結論，例如哪裡最便宜、差多少"
}
</result>
price 一律填數字（不含逗號和貨幣符號）。offers 不要包含原網址本身。"""

# 這些模型支援伺服器端 fallback（遇到安全分類器誤判時自動改用其他模型完成）
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}


class AIError(Exception):
    pass


def _build_prompt(page: dict) -> str:
    parts = [f"商品網址：{page['url']}"]
    if page.get("fetch_error"):
        parts.append(f"（程式抓取網頁失敗：{page['fetch_error']}，請自行用 web_fetch 讀取）")
    if page.get("title"):
        parts.append(f"網頁標題：{page['title']}")
    if page.get("meta"):
        parts.append("Meta 標籤：" + json.dumps(page["meta"], ensure_ascii=False))
    if page.get("jsonld"):
        parts.append("結構化商品資料(JSON-LD)：" + json.dumps(page["jsonld"], ensure_ascii=False)[:15000])
    if page.get("text"):
        parts.append("網頁文字內容：\n" + page["text"])
    return "\n\n".join(parts)


def parse_result(text: str) -> dict:
    m = re.search(r"<result>\s*(.*?)\s*</result>", text, re.S)
    raw = m.group(1) if m else text
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < 0:
        raise AIError("AI 回覆中找不到 JSON 結果")
    try:
        data = json.loads(raw[start : end + 1])
    except ValueError as e:
        raise AIError(f"AI 回覆的 JSON 無法解析：{e}") from e
    data.setdefault("product", {})
    data.setdefault("offers", [])
    data.setdefault("summary", "")
    for o in data["offers"]:
        o["price"] = _num(o.get("price"))
    data["product"]["price"] = _num(data["product"].get("price"))
    return data


def _num(v):
    if v is None or isinstance(v, (int, float)):
        return v
    s = re.sub(r"[^\d.]", "", str(v))
    try:
        return float(s) if s else None
    except ValueError:
        return None


def compare(page: dict, cfg: dict, log=print) -> dict:
    client = anthropic.Anthropic(api_key=cfg["api_key"]) if cfg.get("api_key") else anthropic.Anthropic()
    model = cfg.get("model") or "claude-opus-5-5"
    tools = [
        {
            "type": "web_search_20260318",
            "name": "web_search",
            "max_uses": int(cfg.get("max_searches", 8)),
            "user_location": {"type": "approximate", "country": cfg.get("country", "TW")},
        },
        {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 10},
    ]
    lang_note = {"zh_tw": "", "en": "\n\nWrite all text fields in English.",
                 "vi": "\n\nViết tất cả các trường văn bản bằng tiếng Việt."}[i18n.current()]
    kwargs = dict(
        model=model,
        max_tokens=32000,
        system=SYSTEM + lang_note,
        tools=tools,
        thinking={"type": "adaptive"},
        output_config={"effort": cfg.get("effort", "medium")},
    )
    if model in FALLBACK_MODELS:
        kwargs["betas"] = ["server-side-fallback-2026-07-01"]
        kwargs["fallbacks"] = "default"

    messages = [{"role": "user", "content": _build_prompt(page)}]
    container = None
    try:
        for _ in range(6):  # 伺服器端工具迴圈可能暫停（pause_turn），最多續跑 5 次
            extra = {"container": container} if container else {}
            with client.beta.messages.stream(messages=messages, **kwargs, **extra) as stream:
                msg = stream.get_final_message()
            if getattr(msg, "container", None):
                container = msg.container.id
            for b in msg.content:
                if b.type == "server_tool_use":
                    q = b.input.get("query") or b.input.get("url") or ""
                    log(f"AI {'搜尋' if b.name == 'web_search' else '讀取'}：{q}")
            if msg.stop_reason != "pause_turn":
                break
            messages.append({"role": "assistant", "content": msg.content})
        else:
            raise AIError("AI 搜尋次數過多仍未完成")
    except anthropic.AuthenticationError as e:
        raise AIError("API 金鑰無效，請到「設定」重新輸入") from e
    except anthropic.RateLimitError as e:
        raise AIError("API 使用量達上限，請稍後再試") from e
    except anthropic.APIStatusError as e:
        raise AIError(f"API 錯誤 {e.status_code}：{e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AIError("無法連線到 Claude API，請檢查網路") from e

    if msg.stop_reason == "refusal":
        raise AIError("AI 拒絕處理這個網頁")
    text = "".join(b.text for b in msg.content if b.type == "text")
    data = parse_result(text)
    data["product"].setdefault("url", page["url"])
    if not data["product"].get("url"):
        data["product"]["url"] = page["url"]
    return data
