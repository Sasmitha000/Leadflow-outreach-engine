import asyncio

from app.scrapers.meta_ad_harvester import (build_overpass_query, harvest_leads, instagram_handle_from_tags,
                                           overpass_element_to_lead, phone_from_tags, query_meta_ad_library,
                                           query_openstreetmap, rank_leads, split_city, tags_for_keyword)

ELEMENTS = [
    {"type": "node", "id": 1, "lat": 7.29, "lon": 80.63,
     "tags": {"name": "Kandy Gems", "shop": "jewelry", "website": "https://kandygems.lk",
              "phone": "+94 81 234 5678; +94 77 000 0000", "contact:instagram": "https://www.instagram.com/kandy.gems/"}},
    {"type": "way", "id": 2, "center": {"lat": 7.3, "lon": 80.6}, "tags": {"name": "Big Chain Jewellers", "shop": "jewelry", "brand": "Big Chain"}},
    {"type": "node", "id": 3, "tags": {"name": "Silver Corner", "shop": "jewelry"}},
    {"type": "node", "id": 4, "tags": {"shop": "jewelry"}},          # no name: skipped
]


class FakeResp:
    def __init__(self, data, code=200, text=None):
        import json as _j
        self._d, self.status_code = data, code
        self.text = text if text is not None else _j.dumps(data)

    def json(self):
        import json as _j
        return _j.loads(self.text)


class FakeClient:
    def __init__(self, geo=None, overpass=None, codes=(200, 200), texts=()):
        self.geo = geo if geo is not None else [{"boundingbox": ["7.2", "7.4", "80.5", "80.7"]}]
        self.overpass, self.codes, self.posts, self.gets = overpass, list(codes), [], []
        self.texts = list(texts)

    async def get(self, url, params=None):
        self.gets.append((url, params))
        if "graph.facebook" in url:
            return FakeResp(self.overpass)
        return FakeResp(self.geo)

    async def post(self, url, data=None):
        self.posts.append((url, data))
        text = self.texts.pop(0) if self.texts else None
        return FakeResp(self.overpass, self.codes.pop(0) if self.codes else 200, text)


def test_keyword_maps_to_business_types_and_city():
    assert ("shop", "jewelry") in tags_for_keyword("Jewellery")
    assert ("amenity", "dentist") in tags_for_keyword("cosmetic dentistry")
    assert tags_for_keyword("zzz unknown") == []
    assert split_city("jewellery in Kandy", "Colombo") == ("jewellery", "Kandy")
    assert split_city("dentist", "Colombo") == ("dentist", "Colombo")


def test_overpass_query_uses_tags_or_name_search():
    q = build_overpass_query([("shop", "jewelry")], "jewellery", (7.2, 7.4, 80.5, 80.7), 10)
    assert 'nwr["shop"="jewelry"]["name"](7.2,80.5,7.4,80.7);' in q and "out center tags 40" in q
    q2 = build_overpass_query([], "Glow", (1, 2, 3, 4), 5)
    assert '["name"~"glow",i]' in q2


def test_roofing_searches_type_and_names():
    from app.scrapers.meta_ad_harvester import name_stems
    assert name_stems("roofing contractors") == ["roof", "contractor"]
    assert name_stems("jewellery") == ["jewell"]
    q = build_overpass_query(tags_for_keyword("roofing"), "roofing", (1, 2, 3, 4), 10)
    assert 'nwr["craft"="roofer"]["name"]' in q                  # tagged roofers
    assert 'nwr["office"]["name"~"roof",i]' in q                 # "XYZ Roofing Ltd" mapped as a company


def test_real_tags_only_and_ranking():
    leads = [overpass_element_to_lead(e, "jewellery", "LK", "Kandy") for e in ELEMENTS]
    assert leads[3] is None
    kg = leads[0]
    assert kg["ig_handle"] == "kandy.gems" and kg["whatsapp_phone"] == "94812345678"
    assert kg["custom_notes"].startswith("Source: OpenStreetMap https://www.openstreetmap.org/node/1")
    sc = leads[2]
    assert sc["ig_handle"] == "" and sc["whatsapp_phone"] == "" and sc["has_active_ads"] is False
    ranked = [l["business_name"] for l in rank_leads([l for l in leads if l])]
    assert ranked == ["Kandy Gems", "Silver Corner", "Big Chain Jewellers"]   # chains last
    assert instagram_handle_from_tags({"instagram": "@shop_lk"}) == "shop_lk"
    assert instagram_handle_from_tags({"instagram": "not a handle!"}) == ""
    assert phone_from_tags({"phone": "123"}) == ""


def test_query_openstreetmap_end_to_end_and_fallback_server():
    client = FakeClient(overpass={"elements": ELEMENTS}, codes=(504, 200, 200, 200))
    leads, note = asyncio.run(query_openstreetmap("jewellery in Kandy", "LK", 3, client=client))
    assert [l["business_name"] for l in leads][0] == "Kandy Gems" and note == ""
    assert len(client.posts) == 2                                     # first server busy, second used; 3 found = enough


def test_thin_results_widen_the_area():
    client = FakeClient(overpass={"elements": ELEMENTS[:1]})
    leads, note = asyncio.run(query_openstreetmap("roofing in Kandy", "LK", 10, client=client))
    assert len(client.posts) == 3 and "surrounding area" in note and len(leads) == 1
    assert client.gets[0][1]["q"] == "Kandy"


def test_empty_results_explain_why():
    import app.scrapers.meta_ad_harvester as h
    leads, note = asyncio.run(query_openstreetmap("jewellery in Nowhere", "LK", 5, client=FakeClient(geo=[])))
    assert leads == [] and "Could not find the city" in note
    leads, note = asyncio.run(query_openstreetmap("zzzz", "LK", 5, client=FakeClient(overpass={"elements": []})))
    assert leads == [] and "in or around Colombo" in note
    h.OVERPASS_RETRY_WAIT_S = 0
    busy = FakeClient(overpass=None, codes=(429,) * 8)
    leads, note = asyncio.run(query_openstreetmap("dentist", "LK", 5, client=busy))
    assert leads == [] and "busy" in note and len(busy.posts) == 8      # 4 servers x 2 rounds (429 = busy, retried)


def test_error_page_with_200_is_not_a_crash():
    import app.scrapers.meta_ad_harvester as h
    h.OVERPASS_RETRY_WAIT_S = 0
    html = "<html><body><p>Error: runtime error: Query timed out</p></body></html>"
    remark = '{"elements": [], "remark": "runtime error: Query timed out in \\"query\\" at line 1"}'
    client = FakeClient(overpass={"elements": ELEMENTS}, codes=(200, 200, 200), texts=(html, remark))
    leads, note = asyncio.run(query_openstreetmap("jewellery in Kandy", "LK", 3, client=client))
    assert leads and note == "" and len(client.posts) == 3              # third server answered properly
    assert h.parse_overpass_response(200, "")[0] is None
    assert h.parse_overpass_response(200, '{"elements": []}')[0] == {"elements": []}   # genuinely empty is fine


def test_meta_api_skipped_outside_eu_uk():
    client = FakeClient(overpass={"data": [{"page_name": "X", "page_id": "1"}]})
    assert asyncio.run(query_meta_ad_library("dentist", "LK", "token", client=client)) == []
    assert client.gets == []


def test_meta_api_used_for_uk_and_labelled():
    client = FakeClient(overpass={"data": [{"id": "9", "page_name": "Glow Clinic", "page_id": "55", "ad_snapshot_url": "u"},
                                           {"id": "10", "page_name": "Glow Clinic", "page_id": "55"}]})
    leads = asyncio.run(query_meta_ad_library("clinic", "GB", "token", client=client))
    assert len(leads) == 1 and leads[0]["has_active_ads"] and leads[0]["ig_handle"] == ""
    assert "Meta Ad Library API, ad 9" in leads[0]["custom_notes"]


def test_harvest_skips_existing_and_saves_new(monkeypatch):
    import app.scrapers.meta_ad_harvester as h

    async def fake_osm(keyword, country, limit, city="", client=None):
        leads = [overpass_element_to_lead(e, "jewellery", country, "Kandy") for e in ELEMENTS]
        return rank_leads([l for l in leads if l]), ""
    monkeypatch.setattr(h, "query_openstreetmap", fake_osm)
    saved = []

    async def save(lead):
        saved.append(lead)
        return len(saved)
    out, note = asyncio.run(harvest_leads("jewellery", "LK", 5, save=save,
                                          exists=lambda name, city: name == "Kandy Gems"))
    assert [l["business_name"] for l in out] == ["Silver Corner", "Big Chain Jewellers"]
    assert "Skipped 1" in note and "_is_chain" not in out[0]
    out, note = asyncio.run(harvest_leads("jewellery", "LK", 5, save=save, exists=lambda n, c: True))
    assert out == [] and "already in your leads" in note


def test_no_hardcoded_directory_left():
    import app.scrapers.meta_ad_harvester as h
    src = open(h.__file__, encoding="utf-8").read()
    assert "VERIFIED_REAL" not in src and "94777123456" not in src


def test_overpass_down_uses_nominatim_backup(monkeypatch):
    import app.scrapers.meta_ad_harvester as h
    h.OVERPASS_RETRY_WAIT_S = 0

    async def no_sleep(_):
        return None
    monkeypatch.setattr(h.asyncio, "sleep", no_sleep)
    city = [{"boundingbox": ["25.7", "25.85", "-80.32", "-80.13"], "category": "boundary"}]
    roofers = [{"osm_type": "node", "osm_id": 9, "lat": "25.7", "lon": "-80.2", "category": "craft",
                "name": "Sunshine Roofing", "extratags": {"website": "https://sunshine.example"},
                "address": {"city": "Miami"}},
               {"osm_type": "relation", "osm_id": 1, "category": "boundary", "name": "Miami"}]

    class Down(FakeClient):
        async def get(self, url, params=None):
            self.gets.append((url, params))
            return FakeResp(city if len(self.gets) == 1 else roofers)

    client = Down(overpass=None, codes=(502,) * 8)
    leads, note = asyncio.run(h.query_openstreetmap("roofing", "US", 10, client=client))
    assert [l["business_name"] for l in leads] == ["Sunshine Roofing"] and "simpler name search" in note
    assert leads[0]["custom_notes"].startswith("Source: OpenStreetMap https://www.openstreetmap.org/node/9")
    assert client.gets[1][1]["q"] == "roofing Miami" and client.gets[2][1]["q"] == "roofers in Miami"


def test_error_page_reason_is_extracted():
    import app.scrapers.meta_ad_harvester as h
    page = "<html><p>OSM3S Response The data included...</p><p><strong>Error</strong>: runtime error: Query timed out</p></html>"
    data, reason = h.parse_overpass_response(200, page)
    assert data is None and "runtime error: Query timed out" in reason


def test_broken_servers_are_not_retried():
    import app.scrapers.meta_ad_harvester as h
    h.OVERPASS_RETRY_WAIT_S = 0
    client = FakeClient(overpass=None, codes=(502,) * 8)
    asyncio.run(h._run_overpass(client, "q"))
    assert len(client.posts) == 4                                        # each broken server tried once
