import os, json, math
from datetime import datetime
import requests
import pandas as pd
import streamlit as st
import urllib.parse

# ───────────────────────────────────────────────
# NAVER API: 주변 식당 + 대표 이미지
# ───────────────────────────────────────────────
def _naver_headers():
    try:
        cid = st.secrets.get("NAVER_CLIENT_ID")
        cs = st.secrets.get("NAVER_CLIENT_SECRET")
        return {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": cs}
    except Exception:
        return None

def naver_local_search(query: str, display: int = 20, start: int = 1):
    headers = _naver_headers()
    if not headers or not headers["X-Naver-Client-Id"] or not headers["X-Naver-Client-Secret"]:
        return []
    url = "https://openapi.naver.com/v1/search/local.json"
    params = {"query": query, "display": str(display), "start": str(start), "sort": "random"}
    r = requests.get(url, headers=headers, params=params, timeout=8)
    r.raise_for_status()
    items = r.json().get("items", [])
    def strip_tags(s): 
        return str(s).replace("<b>", "").replace("</b>", "")
    out = []
    for it in items:
        out.append({
            "name": strip_tags(it.get("title", "")),
            "category": it.get("category", ""),
            "link": it.get("link", ""),
            "address": it.get("address", ""),
            "roadAddress": it.get("roadAddress", ""),
            "mapx": it.get("mapx"),
            "mapy": it.get("mapy"),
        })
    return out

def naver_local_search_pages(query: str, pages: int = 3, per_page: int = 30):
    """
    네이버 로컬을 여러 페이지로 모아서 후보를 확 늘립니다.
    start는 1~1000 범위, per_page 최대 30 권장.
    """
    results = []
    start = 1
    for _ in range(pages):
        items = naver_local_search(query, display=per_page, start=start)
        if not items:
            break
        results.extend(items)
        start += per_page
    # 중복 제거 (이름+주소 기준)
    uniq = {(it["name"], it["roadAddress"] or it["address"]): it for it in results}
    return list(uniq.values())


def naver_image_search_one(query: str):
    headers = _naver_headers()
    if not headers:
        return None
    url = "https://openapi.naver.com/v1/search/image"
    params = {"query": query, "display": "1", "sort": "sim"}
    r = requests.get(url, headers=headers, params=params, timeout=8)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return None
    return items[0].get("thumbnail") or items[0].get("link")


@st.cache_data(show_spinner=False, ttl=60*60*24)
def geocode_address_osm(addr: str):
    """주소를 Nominatim으로 위경도로 변환 (하루 캐시)"""
    if not addr:
        return None, None
    try:
        url = "https://nominatim.openstreetmap.org/search"
        params = {"q": addr, "format": "json", "limit": 1}
        headers = {"User-Agent": "LunchRecommender/1.0 (contact: example@example.com)"}
        r = requests.get(url, params=params, headers=headers, timeout=6)
        r.raise_for_status()
        arr = r.json()
        if not arr:
            return None, None
        return float(arr[0]["lat"]), float(arr[0]["lon"])
    except Exception:
        return None, None


def fetch_naver_places_cards(center_label: str, lat_center: float, lon_center: float,
                             walk_minutes: int = 15, keyword: str = "점심 식당"):
    """
    1) '지명 + 키워드'로 3페이지(최대 90건) 검색
    2) 각 결과 주소를 OSM으로 지오코딩 → 위경도
    3) 중심(lat_center, lon_center) 기준 walk_minutes분(≈분*0.08km) 반경만 in_radius로 분류
    4) in_radius가 비면, 반경 밖 결과 중 '가까운 순' 8개라도 반환(in_radius=False 표시)
    """
    base_radius = walk_minutes * 0.08  # km
    query = f"{center_label} {keyword}"
    items = naver_local_search_pages(query, pages=3, per_page=30)  # 최대 90건

    rows_in, rows_out = [], []

    def distance_km(lat1, lon1, lat2, lon2):
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat/2)**2 +
             math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        return R * c

    # 주소 지오코딩 → 거리 계산
    for it in items:
        addr = it.get("roadAddress") or it.get("address")
        lat2, lon2 = geocode_address_osm(addr)
        if lat2 is None or lon2 is None:
            continue
        dist = distance_km(lat_center, lon_center, lat2, lon2)
        row = {
            "name": it.get("name") or it.get("title"),
            "category": it.get("category", ""),
            "address": addr,
            "link": it.get("link"),
            "photo_url": naver_image_search_one(it.get("name") or ""),
            "distance_km": round(dist, 2),
            "in_radius": dist <= base_radius
        }
        (rows_in if row["in_radius"] else rows_out).append(row)

    # 우선: 반경 안 결과 정렬
    df_in = pd.DataFrame(rows_in)
    if not df_in.empty:
        df_in = df_in.sort_values("distance_km").reset_index(drop=True)
        df_in.attrs["used_query"] = query
        df_in.attrs["used_radius_km"] = base_radius
        df_in.attrs["candidates_total"] = len(items)
        df_in.attrs["candidates_geocoded"] = len(rows_in) + len(rows_out)
        return df_in

    # 폴백: 반경 밖이라도 가까운 순 8개 보여주기
    df_out = pd.DataFrame(rows_out)
    if not df_out.empty:
        df_out = df_out.sort_values("distance_km").head(8).reset_index(drop=True)
        df_out.attrs["used_query"] = query + " (반경 밖 폴백)"
        df_out.attrs["used_radius_km"] = base_radius
        df_out.attrs["candidates_total"] = len(items)
        df_out.attrs["candidates_geocoded"] = len(rows_in) + len(rows_out)
        return df_out

    # 진짜로 아무 것도 없을 때
    empty = pd.DataFrame([])
    empty.attrs["used_query"] = query
    empty.attrs["used_radius_km"] = base_radius
    empty.attrs["candidates_total"] = len(items)
    empty.attrs["candidates_geocoded"] = len(rows_in) + len(rows_out)
    return empty


# 위치 자동 감지
# ───────────────────────────────────────────────
# 위치 자동 감지 (여러 공급자 + 안전 폴백)
# ───────────────────────────────────────────────
def auto_detect_location():
    """
    여러 공개 IP 지오 서비스 중 되는 것을 순차 시도.
    실패해도 예외 대신 (None, None, None) 반환.
    """
    providers = [
        {
            "name": "ipapi",
            "url": "https://ipapi.co/json/",
            "headers": {},
            "lat_key": "latitude",
            "lon_key": "longitude",
            "city_keys": ["city"],
            "region_keys": ["region"],
            "country_keys": ["country_name"],
        },
        {
            "name": "ip-api",
            "url": "http://ip-api.com/json",
            "headers": {},
            "lat_key": "lat",
            "lon_key": "lon",
            "city_keys": ["city"],
            "region_keys": ["regionName", "region"],
            "country_keys": ["country"],
        },
        {
            "name": "ifconfig",
            "url": "https://ifconfig.co/json",
            "headers": {"User-Agent": "LunchRecommender/1.0"},
            "lat_key": "latitude",
            "lon_key": "longitude",
            "city_keys": ["city"],
            "region_keys": ["region_name", "region"],
            "country_keys": ["country"],
        },
    ]

    def pick_first(d: dict, keys: list[str]) -> str | None:
        for k in keys:
            v = d.get(k)
            if v:
                return str(v)
        return None

    for p in providers:
        try:
            r = requests.get(p["url"], headers=p["headers"], timeout=6)
            r.raise_for_status()
            data = r.json() if isinstance(r.json(), dict) else {}
            # 서비스가 에러 형식으로 응답하는 경우 방어
            lat = data.get(p["lat_key"])
            lon = data.get(p["lon_key"])
            if lat is None or lon is None:
                continue
            lat = float(lat)
            lon = float(lon)

            city = pick_first(data, p["city_keys"]) or ""
            region = pick_first(data, p["region_keys"]) or ""
            country = pick_first(data, p["country_keys"]) or ""
            label = " / ".join([x for x in [city, region, country] if x])
            return lat, lon, (label or "내 근처")
        except Exception:
            continue

    # 전부 실패하면 None 반환
    return None, None, None

# ───────────────────────────────────────────────
# 위/경도로 동네 이름(가장 가까운 지명) 자동 추출
# ───────────────────────────────────────────────
def reverse_geocode_label(lat: float, lon: float) -> str | None:
    """
    OpenStreetMap Nominatim으로 근처 지명 추출.
    (User-Agent 필수, 너무 자주 호출하지 말 것)
    """
    try:
        url = "https://nominatim.openstreetmap.org/reverse"
        params = {"lat": lat, "lon": lon, "format": "json", "zoom": 16, "addressdetails": 1}
        headers = {"User-Agent": "LunchRecommender/1.0 (contact: example@example.com)"}
        r = requests.get(url, params=params, headers=headers, timeout=6)
        r.raise_for_status()
        addr = r.json().get("address", {})
        # 우선순위: 역/지하철 -> 동네/동 -> 구 -> 시
        for key in ["station", "suburb", "neighbourhood", "quarter", "village", "town", "city_district", "borough", "city"]:
            if addr.get(key):
                return addr[key]
        return None
    except Exception:
        return None

with st.container(border=True):
    st.subheader("📍 지역 설정")
    if st.button("내 위치 자동 설정"):
        lat_auto, lon_auto, label = auto_detect_location()
        if lat_auto is None:
            st.warning("위치 자동 감지에 실패했어요. 와이파이를 바꾸거나 잠시 후 다시 시도해 주세요.")
        else:
            st.session_state["lat"] = lat_auto
            st.session_state["lon"] = lon_auto
            st.session_state["city"] = label
            st.success(f"위치 감지 완료: {label} (위도 {lat_auto:.4f}, 경도 {lon_auto:.4f})")

    # 입력칸(수동 폴백)
    lat = st.number_input("위도", value=float(st.session_state.get("lat", 37.5665)))
    lon = st.number_input("경도", value=float(st.session_state.get("lon", 126.9780)))
    city = st.text_input("지역명 (예: 강남역, 여의도, 신촌)", value=st.session_state.get("city", "서울"))

# 검색 옵션
with st.container(border=True):
    st.subheader("🔎 검색 옵션")
    walk_minutes = st.slider("도보 시간(분)", 10, 25, 15, 1)
    keyword = st.selectbox("검색 키워드", ["점심 식당", "맛집", "한식", "일식", "중식", "카페"])

# 실행 버튼 (안전 기본값 확보)
lat = float(st.session_state.get("lat", 37.5665))
lon = float(st.session_state.get("lon", 126.9780))
city = st.session_state.get("city", "서울")

if st.button("오늘 추천 보기"):
    # 먼저 현재 설정을 표시
    st.info(f"📍 지역: {city} | 도보 {walk_minutes}분 | 키워드: {keyword}")

    # 1) 데이터 가져오기
    df = fetch_naver_places_cards(city, lat, lon, walk_minutes, keyword)

    # 2) 결과가 완전 비었을 때
    if df.empty:
        st.warning("조건(도보 거리) 안의 결과가 적습니다. 지역 라벨을 더 구체적으로(예: 강남역, 신촌) 입력해보세요.")
    else:
        # 3) 디버그/설명 캡션 (실제 사용 질의·반경·후보수)
        used_q = getattr(df, "used_query", None)
        used_r = getattr(df, "used_radius_km", None)
        cand_total = getattr(df, "candidates_total", None)
        cand_geo = getattr(df, "candidates_geocoded", None)
        if used_q:
            st.caption(
                f"※ 질의: {used_q} · 반경: {used_r:.2f} km · "
                f"후보 {cand_total}건(지오코딩 {cand_geo}건)"
            )

        # 4) 카드 렌더링
        st.subheader("🍽️ 주변 식당 추천")
        for i, row in df.iterrows():
            with st.container(border=True):
                badge = "" if row.get("in_radius", False) else " · (반경 밖)"
                st.markdown(
                    f"**{i+1}. {row['name']}** ({row.get('category','')}) — "
                    f"{row['distance_km']} km{badge}"
                )
                st.write(row.get("address", ""))
                if row.get("photo_url"):
                    st.image(row["photo_url"], width=250)
                if row.get("link"):
                    st.markdown(f"[네이버에서 보기]({row['link']})")
