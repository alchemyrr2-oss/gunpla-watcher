import os, json, urllib.parse, requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from google import genai

DISCORD_WEBHOOK = os.environ["DISCORD_WEBHOOK"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SEEN_FILE = "seen_items.json"

client = genai.Client(api_key=GEMINI_API_KEY)

QUERY = urllib.parse.quote("HG フリーダムガンダム ゴールドメッキ")
YAHOO_DIRECT_BASE = "https://" + "auctions.yahoo.co.jp"
MERCARI_DIRECT_BASE = "https://" + "jp." + "mercari.com"

TARGETS = [
    ("Yahoo Auctions JP (Direct)", YAHOO_DIRECT_BASE + "/search/search?p=" + QUERY + "&va=" + QUERY + "&exflg=1&b=1&n=50&s1=new&o1=d"),
    ("Mercari JP (Direct)", MERCARI_DIRECT_BASE + "/search?keyword=" + QUERY + "&status=on_sale&sort=created_time&order=desc")
]

seen = set(json.load(open(SEEN_FILE))) if os.path.exists(SEEN_FILE) else set()
new_findings = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        locale="ja-JP"
    )
    page = context.new_page()

    for source_name, url in TARGETS:
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(5000)
            for _ in range(4):
                page.evaluate("window.scrollBy(0, 2500)")
                page.wait_for_timeout(2000)

            status = response.status if response else "No status"
            title = page.title()
            print(f"{source_name} -> HTTP {status} | Title: {title}")

            soup = BeautifulSoup(page.content(), "html.parser")
            found_count = 0
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if any(k in href for k in ["/jp/auction/", "/item/", "/shops/product/"]):
                    if href.startswith("http"):
                        full_link = href
                    elif "yahoo.co.jp" in url:
                        full_link = YAHOO_DIRECT_BASE + href
                    else:
                        full_link = MERCARI_DIRECT_BASE + href

                    item_id = full_link.split("?")[0]
                    text = " ".join(a.get_text(" ", strip=True).split())
                    if len(text) > 8 and item_id not in seen:
                        seen.add(item_id)
                        new_findings.append({"source": source_name, "title": text, "url": item_id})
                        found_count += 1
                        print(f"  -> [{source_name}] {text} | {item_id}")
            print(f"{source_name}: found {found_count} new items.")
        except Exception as e:
            print(f"Error fetching {source_name}: {e}")

    browser.close()

print(f"Total new items to check with AI: {len(new_findings)}")

if new_findings:
    prompt = f"""
    You are a Gunpla collector assistant. Review these newly found listings for the rare prize kit:
    "HG 1/144 Freedom Gundam Gold Plated Ver. (HG フリーダムガンダム ゴールドメッキ / モデラーズカップ)".

    STRICT RULES:
    - ACCEPT genuine Gold Plated (ゴールドメッキ) model kits regardless of condition (unused/new, like new, used/中古, unbuilt, or built).
    - REJECT already-sold items (SOLD / 売り切れ), "Gold Injection Color" (ゴールドインジェクションカラー / セブンイレブン限定), empty boxes only (空箱のみ), instruction manuals only (説明書のみ), stickers/decals only, or unrelated mobile suits (like Strike Freedom / ストライクフリーダム or Hyaku Shiki / 百式).

    Listings to inspect:
    {json.dumps(new_findings, ensure_ascii=False)}

    If NONE are valid matches, reply ONLY with: NONE
    If one or more ARE valid matches, format a clean Discord message with the Source, English + Japanese title, Price (if visible), and clickable URL.
    """
    ai_reply = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt).text.strip()
    print(f"AI Decision: {ai_reply}")
    if ai_reply != "NONE":
        requests.post(DISCORD_WEBHOOK, json={"content": f"🚨 **Gunpla Alert!**\n{ai_reply}"})
        print("Sent alert to Discord!")

with open(SEEN_FILE, "w") as f:
    json.dump(list(seen), f)
