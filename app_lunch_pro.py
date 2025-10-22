# app_lunch_pro.py — 점심 추천 PRO (날씨 + 다양한 메뉴 + 주변 식당 + 즐겨찾기)
import os, json, math
from datetime import datetime
import requests
import pandas as pd
import streamlit as st

# ─────────────────────────────────────────────────────────
# 공통 설정
# ─────────────────────────────────────────────────────────
st.set_page_config(page_title="점심 추천 PRO", page_icon="🍱", layout="centered")
st.title("🍱 점심 추천 PRO (날씨 반영 + 주변 식당 + 즐겨찾기)")

PREF_BASE = os.path.expanduser("~/.lunch_pro")
os.makedirs(PREF_BASE, exist_ok=True)

PREF_PEOPLE = os.path.join(PREF_BASE, "people.json")
PREF_FAVS   = os.path.join(PREF_BASE, "favorites.json")

def load_json(path, default):
    try:
        if os.path.exists(path):
            return json.load(open(path, "r", encoding="utf-8"))
    except Exception:
        pass
    return default

def save_json(path, data):
    try:
        json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception as e:
        st.warning(f"저장 오류: {e}")

# ─────────────────────────────────────────────────────────
# 위치 자동 감지(여러 공급자) + 지명 역지오코딩
# ─────────────────────────────────────────────────────────
def auto_detect_location():
    providers = [
        {"url": "https://ipapi.co/json/", "lat": "latitude", "lon": "longitude",
         "city": ["city"], "region": ["region"], "country": ["country_name"]},
        {"url": "http://ip-api.com/json", "lat": "lat", "lon": "lon",
         "city": ["city"], "region": ["regionName","region"], "country": ["country"]},
        {"url": "https://ifconfig.co/json", "lat": "latitude", "lon": "longitude",
         "city": ["city"], "region": ["region_name","region"], "country": ["country"]},
    ]
    def pick(d, keys): 
        for k in keys:
            if d.get(k): return str(d.get(k))
        return ""
    for p in providers:
        try:
            r = requests.get(p["url"], headers={"User-Agent":"LunchPro/1.0"}, timeout=6)
            r.raise_for_status()
            d = r.json()
            lat, lon = d.get(p["lat"]), d.get(p["lon"])
            if lat is None or lon is None: continue
            lat, lon = float(lat), float(lon)
            label = " / ".join([x for x in [pick(d,p["city"]), pick(d,p["region"]), pick(d,p["country"])] if x])
            return lat, lon, (label or "내 근처")
        except Exception:
            continue
    return None, None, None

@st.cache_data(show_spinner=False, ttl=60*60*24)
def reverse_geocode_label(lat: float, lon: float):
    try:
        r = requests.get("https://nominatim.openstreetmap.org/reverse",
                         params={"lat":lat,"lon":lon,"format":"json","zoom":16,"addressdetails":1},
                         headers={"User-Agent":"LunchPro/1.0"}, timeout=6)
        r.raise_for_status()
        a = r.json().get("address", {})
        for k in ["station","suburb","neighbourhood","quarter","village","town","city_district","borough","city"]:
            if a.get(k): return a[k]
        return None
    except Exception:
        return None

# ─────────────────────────────────────────────────────────
# 날씨 (Open-Meteo)
# ─────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False, ttl=15*60)
def fetch_weather(lat, lon):
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,precipitation"
           "&hourly=temperature_2m,precipitation_probability"
           "&timezone=auto")
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    temp = data.get("current", {}).get("temperature_2m", 20.0)
    probs = data.get("hourly", {}).get("precipitation_probability", [])
    rain_prob = sum(probs[:6]) / min(6, len(probs)) if probs else 0.0
    return float(temp), float(rain_prob)

# ─────────────────────────────────────────────────────────
# 네이버 Open API (로컬검색/이미지) + 주소 지오코딩(OSM)
# ─────────────────────────────────────────────────────────
def _naver_headers():
    try:
        return {
            "X-Naver-Client-Id": st.secrets.get("NAVER_CLIENT_ID"),
            "X-Naver-Client-Secret": st.secrets.get("NAVER_CLIENT_SECRET"),
        }
    except Exception:
        return None

def naver_local_search(query: str, display: int = 30, start: int = 1):
    headers = _naver_headers()
    if not headers or not headers["X-Naver-Client-Id"] or not headers["X-Naver-Client-Secret"]:
        return []
    url = "https://openapi.naver.com/v1/search/local.json"
    params = {"query": query, "display": str(display), "start": str(start), "sort": "random"}
    r = requests.get(url, headers=headers, params=params, timeout=8)
    r.raise_for_status()
    items = r.json().get("items", [])
    strip = lambda s: str(s).replace("<b>","").replace("</b>","")
    out = []
    for it in items:
        out.append({
            "name": strip(it.get("title","")),
            "category": it.get("category",""),
            "link": it.get("link",""),
            "address": it.get("address",""),
            "roadAddress": it.get("roadAddress",""),
        })
    return out

def naver_local_search_pages(query: str, pages: int = 3, per_page: int = 30):
    res, start = [], 1
    for _ in range(pages):
        chunk = naver_local_search(query, display=per_page, start=start)
        if not chunk: break
        res.extend(chunk)
        start += per_page
    uniq = {(it["name"], it["roadAddress"] or it["address"]): it for it in res}
    return list(uniq.values())

@st.cache_data(show_spinner=False, ttl=60*60*24)
def geocode_address_osm(addr: str):
    if not addr: return (None, None)
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search",
                         params={"q":addr,"format":"json","limit":1},
                         headers={"User-Agent":"LunchPro/1.0"}, timeout=6)
        r.raise_for_status()
        arr = r.json()
        if not arr: return (None, None)
        return float(arr[0]["lat"]), float(arr[0]["lon"])
    except Exception:
        return (None, None)

def haversine_km(lat1, lon1, lat2, lon2):
    R=6371.0
    dlat=math.radians(lat2-lat1); dlon=math.radians(lon2-lon1)
    a=(math.sin(dlat/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2)
    return R*2*math.atan2(math.sqrt(a), math.sqrt(1-a))

def fetch_nearby_from_naver(label, latc, lonc, walk_minutes=15, keyword="맛집"):
    radius_km = walk_minutes * 0.08
    query = f"{label} {keyword}"
    items = naver_local_search_pages(query, pages=3, per_page=30)

    rows_in, rows_out = [], []
    for it in items:
        addr = it.get("roadAddress") or it.get("address")
        lat2, lon2 = geocode_address_osm(addr)
        if lat2 is None: continue
        dist = round(haversine_km(latc, lonc, lat2, lon2), 2)
        row = {
            "name": it["name"], "category": it.get("category",""), "address": addr,
            "link": it.get("link",""), "distance_km": dist, "in_radius": dist <= radius_km
        }
        (rows_in if row["in_radius"] else rows_out).append(row)

    df_in = pd.DataFrame(rows_in)
    if not df_in.empty:
        df_in = df_in.sort_values("distance_km").reset_index(drop=True)
        df_in.attrs["label"]=label; df_in.attrs["radius_km"]=radius_km; df_in.attrs["query"]=query
        return df_in

    df_out = pd.DataFrame(rows_out)
    if not df_out.empty:
        df_out = df_out.sort_values("distance_km").head(8).reset_index(drop=True)
        df_out.attrs["label"]=label; df_out.attrs["radius_km"]=radius_km; df_out.attrs["query"]=query+" (반경 밖 폴백)"
        return df_out

    return pd.DataFrame([])

# ─────────────────────────────────────────────────────────
# 내부 메뉴(다양) + 날씨 가중치 스코어
# ─────────────────────────────────────────────────────────
DEFAULT_MENUS = pd.DataFrame([
    # name, category, spicy(0~1), hot(0~1), soup(0~1), heaviness(0~1), price
    ["비빔밥","한식",0.2,0.2,0.0,0.4,9000],
    ["김치찌개","한식",0.6,1.0,1.0,0.7,9000],
    ["된장찌개","한식",0.3,0.8,1.0,0.6,9000],
    ["부대찌개","한식",0.4,1.0,1.0,0.9,11000],
    ["칼국수","한식",0.2,0.7,1.0,0.6,9000],
    ["냉면","한식",0.2,0.0,0.2,0.4,11000],
    ["돈까스","일식",0.2,0.2,0.0,0.7,12000],
    ["초밥","일식",0.1,0.1,0.0,0.3,15000],
    ["우동","일식",0.1,0.5,1.0,0.5,9000],
    ["라멘","일식",0.4,0.8,1.0,0.7,12000],
    ["짜장면","중식",0.1,0.2,0.0,0.6,8000],
    ["짬뽕","중식",0.6,0.9,1.0,0.7,9000],
    ["마라탕","중식",0.8,0.9,1.0,0.7,12000],
    ["쌀국수","아시아",0.2,0.5,1.0,0.5,11000],
    ["팟타이","아시아",0.2,0.2,0.0,0.5,12000],
    ["분짜","아시아",0.2,0.1,0.0,0.4,13000],
    ["피자","양식",0.1,0.2,0.0,0.9,16000],
    ["파스타","양식",0.1,0.2,0.0,0.6,14000],
    ["샐러드","양식",0.0,0.0,0.0,0.2,11000],
    ["부리또","기타",0.2,0.2,0.0,0.6,9000],
], columns=["name","category","spicy","hot","soup","heaviness","price"])

def score_menu(row, temp, rain_prob):
    s=0.0
    # 더우면: 차갑거나 가벼운 메뉴 가산
    if temp >= 25:
        s += (1-row["hot"]) + (1-row["heaviness"]) + (1-row["soup"])
        if row["name"] in ["냉면","샐러드","초밥","분짜"]: s += 0.6
    # 추움/비옴: 따뜻하고 국물/무거운 메뉴 가산
    if temp <= 10 or rain_prob >= 50:
        s += row["hot"] + row["soup"] + row["heaviness"]
        if row["name"] in ["칼국수","우동","라멘","김치찌개","된장찌개","짬뽕","부대찌개","쌀국수"]: s += 0.6
    # 기본 선호(적당한 가격 선호)
    s += (13000 - row["price"]) / 4000 * 0.3
    # 약간의 다양성 부스팅
    s += (0.1 if row["spicy"]<=0.3 else 0.0)
    return float(s)

# ─────────────────────────────────────────────────────────
# 즐겨찾기(미하무 포함) — 이름+주소를 지오코딩해 현재 위치와 거리 계산
# ─────────────────────────────────────────────────────────
favs = load_json(PREF_FAVS, default=[
    {"name":"미하무(돈까스)", "address":"(예시) 서울 강남구 어딘가 123", "note":"돈까스 맛집"},
])
with st.container(border=True):
    st.subheader("⭐ 즐겨찾기(가까운 순)")
    st.caption("예: '미하무(돈까스)', 주소를 대략이라도 입력하면 거리 계산이 쉬워요.")
    # 추가/수정 UI
    with st.expander("즐겨찾기 편집"):
        df_f = pd.DataFrame(favs)
        new_name = st.text_input("가게명 추가", "")
        new_addr = st.text_input("가게 주소 추가", "")
        new_note = st.text_input("메모(선택)", "")
        cols = st.columns([1,1])
        if cols[0].button("추가"):
            if new_name and new_addr:
                favs.append({"name":new_name, "address":new_addr, "note":new_note})
                save_json(PREF_FAVS, favs)
                st.success("추가 완료! (다시 보기 누르면 반영)")
        if cols[1].button("지금 저장"):
            save_json(PREF_FAVS, favs); st.success("저장 완료")

# ─────────────────────────────────────────────────────────
# 지역/요일/인원 설정
# ─────────────────────────────────────────────────────────
with st.container(border=True):
    st.subheader("📍 지역 설정")
    if st.button("내 위치 자동 설정"):
        la, lo, label = auto_detect_location()
        if la is None:
            st.warning("자동 감지 실패. 와이파이/네트워크를 바꿔보세요.")
        else:
            nice = reverse_geocode_label(la, lo) or label
            st.session_state["lat"] = la; st.session_state["lon"] = lo; st.session_state["label"] = nice
            st.success(f"위치: {nice} (lat {la:.5f}, lon {lo:.5f})")
    lat = float(st.number_input("위도", value=float(st.session_state.get("lat", 37.5665)), format="%.6f"))
    lon = float(st.number_input("경도", value=float(st.session_state.get("lon", 126.9780)), format="%.6f"))
    loc_label = st.text_input("지역 라벨(검색용)", value=st.session_state.get("label","강남역"))

with st.container(border=True):
    st.subheader("🔎 검색 옵션")
    walk_minutes = st.slider("도보 시간(분)", 10, 25, 15, 1, help="15분 ≈ 1.2km")
    keyword = st.selectbox("검색 키워드", ["맛집","점심 식당","한식","일식","중식","카페"], index=0)

people = load_json(PREF_PEOPLE, {"men":2,"women":2})
with st.container(border=True):
    st.subheader("👥 구성")
    c1,c2,c3 = st.columns(3)
    men = c1.number_input("남자",0,200,people["men"])
    women = c2.number_input("여자",0,200,people["women"])
    total = max(1, men+women)
    c3.metric("남성 비율", f"{round(men/total*100)}%")
    if st.button("구성 저장"):
        save_json(PREF_PEOPLE, {"men":int(men),"women":int(women)})
        st.success("저장 완료!")

# ─────────────────────────────────────────────────────────
# 실행: 오늘 추천 보기
# ─────────────────────────────────────────────────────────
if st.button("오늘 추천 보기"):
    # 1) 날씨
    temp, rain_prob = fetch_weather(lat, lon)
    st.info(f"📍 {loc_label} · 기온 {temp:.1f}°C · 강수 {rain_prob:.0f}% · 인원 남:{men} 여:{women}")

    # 2) 내부 메뉴 스코어링 (날씨 반영)
    menus = DEFAULT_MENUS.copy()
    menus["score"] = menus.apply(lambda r: score_menu(r, temp, rain_prob), axis=1)
    menus = menus.sort_values("score", ascending=False)
    st.subheader("🥇 내부 메뉴 TOP 5 (날씨 반영)")
    for i, row in menus.head(5).iterrows():
        with st.container(border=True):
            st.markdown(f"**{int(i)+1}위 · {row['name']}** — {row['category']} / {int(row['price']):,}원")
            st.progress(min(max(row["score"]/ (menus.head(5)["score"].max() or 1), 0), 1))
    with st.expander("전체 메뉴 표 보기"):
        st.dataframe(menus, width="stretch")

    # 3) 즐겨찾기 거리 계산 (미하무 포함)
    st.subheader("⭐ 즐겨찾기(가장 가까운 순)")
    fav_rows=[]
    for fv in favs:
        lat2, lon2 = geocode_address_osm(fv.get("address",""))
        if lat2 is None: 
            fav_rows.append({"name":fv["name"], "note":fv.get("note",""), "address":fv.get("address",""), "distance_km": None})
            continue
        dist = round(haversine_km(lat, lon, lat2, lon2), 2)
        fav_rows.append({"name":fv["name"], "note":fv.get("note",""), "address":fv.get("address",""), "distance_km": dist})
    df_fav = pd.DataFrame(fav_rows)
    if not df_fav.empty:
        df_fav = df_fav.sort_values(["distance_km"], na_position="last").reset_index(drop=True)
        for i, r in df_fav.iterrows():
            with st.container(border=True):
                near = f" · {r['distance_km']} km" if pd.notna(r["distance_km"]) else " · (주소 위치 미확인)"
                st.markdown(f"**{i+1}. {r['name']}**{near}")
                if r.get("note"): st.caption(r["note"])
                if r.get("address"): st.write(r["address"])
    else:
        st.info("즐겨찾기를 추가해 보세요! (예: 미하무(돈까스) + 주소)")

    # 4) 네이버 기반 주변 식당 (도보 반경 우선)
    st.subheader("🧭 주변 식당 (도보 반경 기준)")
    df_nv = fetch_nearby_from_naver(loc_label, lat, lon, walk_minutes=walk_minutes, keyword=keyword)
    if df_nv.empty:
        st.warning("주변 결과가 적어요. 라벨을 더 구체적으로(예: 강남역/여의도) 또는 도보 시간을 늘려보세요.")
    else:
        cap = getattr(df_nv, "query", None); rad = getattr(df_nv, "radius_km", None)
        if cap: st.caption(f"※ {cap} · 반경 {rad:.2f} km 기준")
        for i, row in df_nv.iterrows():
            with st.container(border=True):
                badge = "" if row.get("in_radius", False) else " · (반경 밖)"
                st.markdown(f"**{i+1}. {row['name']}** — {row['distance_km']} km{badge}")
                st.write(row.get("category","-"))
                st.write(row.get("address","-"))
                if row.get("link"): st.markdown(f"[네이버에서 보기]({row['link']})")
