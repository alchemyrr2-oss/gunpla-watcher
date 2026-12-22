import os, json, re, urllib.parse, requests
from bs4 import BeautifulSoup
import google.generativeai as genai

DISCORD_WEBHOOK = os.environ["DISCORD_WEBHOOK"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SEEN_FILE = "seen_items.json"

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8"
}

QUERY = urllib.parse.quote("HG フリーダムガンダム ゴールドメッキ")
BASE = "https://" + "buyee.jp"
MERCARI_URL = BASE + "/mercari/search?keyword=" + QUERY + "&order-sort=created_time&direction=desc"
YAHOO_URL = BASE + "/item/search/query/" + QUERY + "?sort=end&order=d"

TARGETS = [
    ("Mercari JP (via Buyee)", MERCARI_URL),
    ("Yahoo Auctions JP (via Buyee)", YAHOO_URL)
]

seen = set(json.load(open(SEEN_FILE))) if os.path.exists(SEEN_FILE) else set()
new_findings = []

for source_name, url in TARGETS:
    try:
        res = requests.get(url, headers=HEADERS, timeout=25)
        soup = BeautifulSoup(res.text, "html.parser")
        page_title = soup.title.string.strip() if soup.title and soup.title.string else "No title"
        print(f"{source_name} -> HTTP {res.status_code} | Title: {page_title}")

        found_count = 0
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "/mercari/item/" in href or "/item/yahoo/auction/" in href or "/item/jdirectitems/auction/" in href:
                full_link = href if href.startswith("http") else BASE + href
                item_id = full_link.split("?")[0]
                text = " ".join(a.get_text(" ", strip=True).split())
                if len(text) > 8 and item_id not in seen:
                    seen.add(item_id)
                    new_findings.append({"source": source_name, "title": text, "url": item_id})
                    found_count += 1
        print(f"{source_name}: found {found_count} new items.")
    except Exception as e:
        print(f"Error fetching {source_name}: {e}")

print(f"Total new items to check with AI: {len(new_findings)}")

if new_findings:
    prompt = f"""
    You are a Gunpla collector assistant. Review these newly found listings for the rare prize kit:
    "HG 1/144 Freedom Gundam Gold Plated Ver. (HG フリーダムガンダム ゴールドメッキ / モデラーズカップ)".

    STRICT RULES:
    - ACCEPT genuine Gold Plated (ゴールドメッキ) model kits (unbuilt or built).
    - REJECT "Gold Injection Color" (ゴールドインジェクションカラー / セブンイレブン限定), empty boxes only (空箱のみ), instruction manuals only (説明書のみ), stickers/decals only, or unrelated mobile suits (like Strike Freedom / ストライクフリーダム or Hyaku Shiki / 百式).

    Listings to inspect:
    {json.dumps(new_findings, ensure_ascii=False)}

    If NONE are valid matches, reply ONLY with: NONE
    If one or more ARE valid matches, format a clean Discord message with the Source, English + Japanese title, Price (if visible), and clickable URL.
    """
    ai_reply = model.generate_content(prompt).text.strip()
    print(f"AI Decision: {ai_reply}")
    if ai_reply != "NONE":
        requests.post(DISCORD_WEBHOOK, json={"content": f"🚨 **Gunpla Alert!**\n{ai_reply}"})
        print("Sent alert to Discord!")

with open(SEEN_FILE, "w") as f:
    json.dump(list(seen), f)
