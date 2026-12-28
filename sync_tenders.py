import json
import re
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html, */*",
}


def guess_category(title):
    t = title.lower()
    if "housekeeping" in t or "cleaning" in t:
        return "Housekeeping"
    if "haulage" in t or "handling" in t or "shifting" in t:
        return "Haulage"
    if "painting" in t:
        return "Painting"
    if "electrical" in t or "ev " in t:
        return "Electrical"
    return "Civil Maintenance"


def fetch_gem_iocl():
    tenders = []
    url = "https://bidplus.gem.gov.in/all-bids-data"
    payload = {
        "page": 1,
        "param": json.dumps({
            "searchBid": "Indian Oil",
            "searchType": "fullText",
        }),
        "filter": json.dumps({
            "bidStatusType": "ongoing_bids",
            "byType": "all",
            "highBidValue": "",
            "byEndDate": {"from": "", "to": ""},
            "sort": "Bid-End-Date-Oldest",
        }),
    }
    try:
        s = requests.Session()
        home = s.get("https://bidplus.gem.gov.in/all-bids", headers=HEADERS, timeout=20)
        m = re.search(r"csrf_bd_gem_nk['\"]?\s*[:=]\s*['\"]([a-f0-9]+)['\"]", home.text)
        if m:
            payload["csrf_bd_gem_nk"] = m.group(1)

        r = s.post(
            url,
            data=payload,
            headers={**HEADERS, "X-Requested-With": "XMLHttpRequest"},
            timeout=25,
        )
        data = r.json()
        docs = data.get("response", {}).get("response", {}).get("docs", [])

        for i, d in enumerate(docs[:25]):
            bid_no = (d.get("b_bid_number") or [""])[0]
            title = (d.get("b_category_name") or ["GeM Bid"])[0]
            dept = (d.get("ba_official_details_deptName") or ["IOCL"])[0]
            end_raw = (d.get("final_end_date_sort") or [""])[0]
            closing = end_raw[:10] if len(end_raw) >= 10 else "2027-01-31"
            safe_bid = re.sub(r"[^A-Za-z0-9]", "_", bid_no)
            tenders.append({
                "id": f"GEM_{i}_{safe_bid}",
                "portal": "IOCL (via GeM)" if "indian oil" in dept.lower() else "GeM Portal",
                "ref": bid_no,
                "title": f"{title} — {dept}",
                "location": (d.get("ba_official_details_minName") or ["India"])[0],
                "category": guess_category(title),
                "value": "Check GeM Bid",
                "emd": "Exempt (MSME) / Check Bid",
                "closing": closing,
                "msme": True,
                "url": "https://bidplus.gem.gov.in/all-bids",
            })
    except Exception as e:
        print("GeM fetch error:", e)
    print(f"GeM tenders fetched: {len(tenders)}")
    return tenders


def fetch_iocl_etender():
    tenders = []
    url = "https://iocletenders.nic.in/nicgep/app"
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        soup = BeautifulSoup(r.text, "html.parser")
        for idx, tr in enumerate(soup.select("table.list_table tr")[1:20]):
            cols = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(cols) >= 4:
                title, ref, closing_txt = cols[0], cols[1], cols[2]
                m = re.search(r"(\d{2})-(\w{3})-(\d{4})", closing_txt)
                closing = "2027-01-31"
                if m:
                    try:
                        closing = datetime.strptime(m.group(0), "%d-%b-%Y").strftime("%Y-%m-%d")
                    except ValueError:
                        pass
                safe_ref = re.sub(r"[^A-Za-z0-9]", "_", ref)
                tenders.append({
                    "id": f"IOCL_{idx}_{safe_ref}",
                    "portal": "IOCL e-Tender",
                    "ref": ref,
                    "title": title,
                    "location": "IOCL Location (Check NIT)",
                    "category": guess_category(title),
                    "value": "Check NIT",
                    "emd": "Check NIT",
                    "closing": closing,
                    "msme": True,
                    "url": "https://iocletenders.nic.in/nicgep/app",
                })
    except Exception as e:
        print("IOCL fetch error:", e)
    print(f"IOCL tenders fetched: {len(tenders)}")
    return tenders


def main():
    live = fetch_gem_iocl() + fetch_iocl_etender()
    if not live:
        print("No new tenders fetched; keeping existing live_tenders.json")
        return

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "count": len(live),
        "tenders": live,
    }
    with open("live_tenders.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(live)} live tenders.")


if __name__ == "__main__":
    main()
