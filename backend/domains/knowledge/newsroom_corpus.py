"""Authored evaluation fixtures for two newsrooms (N6.6).

These entries are sample data, never fetched web pages or verified health advice.
"""
from typing import Any, Dict, List, Optional
from backend.domains.newsroom.scope import assign_source
from backend.domains.newsroom.scope import newsroom_id as validate_newsroom_id
from backend.api.errors import ApiError
from backend.domains.knowledge.research import detect_duplicates


def get_newsroom_a_sources() -> List[Dict[str, Any]]:
    """Return sources belonging strictly to Newsroom A (Hien Tra)."""
    raw = [
        # Demo fixtures (origin: self-authored-fixture, trustTier: None)
        {
            "id": "catalog",
            "title": "Danh mục sản phẩm Hiên Trà",
            "collection": "Sản phẩm",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "Trà Cúc Mộc: hoa cúc sấy lạnh nguyên bông, đóng gói túi 40 g với giá 85.000 đồng. "
                "Trà Gừng Sả: gừng sẻ và sả chanh sấy khô, đóng gói túi 60 g với giá 78.000 đồng. "
                "Túi trà thảo mộc được đóng trong bao bì zip tráng bạc giữ kín hương vị tự nhiên. "
                "Hạn sử dụng khuyến nghị là 12 tháng kể từ ngày sản xuất."
            ),
        },
        {
            "id": "brewing-guide",
            "title": "Cẩm nang pha và kiểm soát nhiệt độ trà thảo mộc",
            "collection": "Kỹ thuật",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Kỹ thuật hãm trà thảo mộc\n\n"
                "Trước khi pha trà cần làm sạch và tráng ấm hoặc dụng cụ lọc bằng nước sôi để ổn định nhiệt. "
                "Nhiệt độ nước lý tưởng để pha hoa cúc sấy và thảo mộc thanh nhẹ là từ 85 đến 90 độ C. "
                "Không nên dùng nước sôi 100 độ C trực tiếp vì dễ làm cháy cánh hoa và mất hương thơm dịu. "
                "Thời gian ngâm hãm tiêu chuẩn là từ 3 đến 5 phút trước khi thưởng thức."
            ),
        },
        # Authored evaluation fixtures; no claim of a fetched web snapshot.
        {
            "id": "who-herbal-guidelines",
            "title": "Tài liệu mẫu: bảo quản thảo mộc",
            "collection": "Y tế & Quy chuẩn",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Tình huống mẫu về bảo quản thảo mộc\n\n"
                "Trong tình huống mẫu, thảo mộc khô được bảo quản ở độ ẩm dưới 12% "
                "để ngăn ngừa hoàn toàn nguy cơ nấm mốc và độc tố vi sinh vật phát triển. "
                "Bao bì chứa trà thảo mộc phải được niêm phong kín, đặt tại nơi thoáng mát, tránh ánh sáng mặt trời chiếu trực tiếp."
            ),
        },
        {
            "id": "herbal-antioxidant-study",
            "title": "Tài liệu mẫu: thành phần trà hoa cúc",
            "collection": "Khoa học & Kỹ thuật",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Hoạt chất sinh học trong hoa cúc sấy\n\n"
                "Tình huống mẫu ghi nhận hoa cúc sấy lạnh giữ được hơn 80% hàm lượng flavonoid tự nhiên, "
                "đặc biệt là apigenin giúp làm dịu hệ thần kinh và hỗ trợ giấc ngủ ngon. "
                "Trà gừng sả chứa hợp chất gingerol có tác dụng giữ ấm cơ thể trong những buổi sáng thời tiết se lạnh."
            ),
        },
    ]
    return [assign_source(s, "toa-a") for s in raw]


def get_newsroom_b_sources() -> List[Dict[str, Any]]:
    """Return sources belonging strictly to Newsroom B (Moc Mien Coffee)."""
    raw = [
        # Demo fixtures (origin: self-authored-fixture, trustTier: None)
        {
            "id": "catalog",
            "title": "Danh mục hạt cà phê đặc sản Mộc Miên",
            "collection": "Sản phẩm",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "Cà phê Robusta Buôn Ma Thuột: hạt rang mộc vừa, túi 250 g với giá 110.000 đồng. "
                "Cà phê Arabica Cầu Đất Đà Lạt: hạt chế biến ướt rang vừa, hương hoa quả chua thanh, túi 250 g với giá 145.000 đồng. "
                "Cà phê phin blend tỷ lệ 70% Robusta và 30% Arabica tạo độ đậm đà hậu ngọt truyền thống."
            ),
        },
        {
            "id": "brewing-guide",
            "title": "Cẩm nang mẫu: kỹ thuật pha phin và espresso",
            "collection": "Kỹ thuật",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Kỹ thuật pha cà phê phin và máy\n\n"
                "Phin pha hoặc tay pha máy cần được tráng nước sôi làm nóng đều trước khi cho bột cà phê vào. "
                "Tỷ lệ bột cà phê và nước chuẩn cho pha phin truyền thống là 1:4 (20 g bột chiết xuất 80 ml nước). "
                "Cần ủ bột cà phê với 20 ml nước nóng trong khoảng 30 giây để bột nở đều trước khi châm lượng nước còn lại."
            ),
        },
        # Authored evaluation fixtures; no claim of a fetched web snapshot.
        {
            "id": "fda-caffeine-safety",
            "title": "Tài liệu mẫu: lượng caffeine trong cà phê",
            "collection": "Y tế & Quy chuẩn",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Tình huống mẫu về caffeine\n\n"
                "Tài liệu mẫu đặt giả định mức tiêu thụ caffeine "
                "cho người trưởng thành khỏe mạnh là tối đa 400 miligam mỗi ngày, tương đương khoảng 4 tách cà phê phin tiêu chuẩn. "
                "Con số trong tình huống này chỉ dùng để thử truy hồi, không phải tư vấn sức khỏe."
            ),
        },
        {
            "id": "sca-extraction-temperature",
            "title": "Tài liệu mẫu: nhiệt độ chiết xuất cà phê",
            "collection": "Khoa học & Kỹ thuật",
            "origin": "self-authored-fixture",
            "originalUrl": None,
            "trustTier": None,
            "content": (
                "# Tình huống mẫu về nhiệt độ chiết xuất\n\n"
                "Tài liệu mẫu dùng nhiệt độ nước tiếp xúc để chiết xuất cà phê từ 92 đến 96 độ C. "
                "Nhiệt độ nước dưới 90 độ C sẽ dẫn đến hiện tượng trích xuất thiếu (underextraction), khiến vị cà phê bị chua gắt và thiếu body. "
                "Nhiệt độ trên 96 độ C có nguy cơ chiết xuất quá mức các chất đắng không mong muốn."
            ),
        },
    ]
    return [assign_source(s, "toa-b") for s in raw]


def get_two_newsrooms_corpus() -> List[Dict[str, Any]]:
    """Return combined corpus for Newsroom A and Newsroom B with deduplication applied."""
    sources_a = get_newsroom_a_sources()
    sources_b = get_newsroom_b_sources()
    return detect_duplicates(sources_a + sources_b)


# These four authored evaluation fixtures were present in older workspaces with
# origin="web".  Keep the URLs as a migration fingerprint so they cannot be
# counted as live research sources after a workspace is reopened.
LEGACY_MISLABELED_WEB_URLS = frozenset({
    'https://www.who.int/publications/herbal-tea-standards',
    'https://www.aboutcoffee.org/herbal-properties',
    'https://www.fda.gov/food/caffeine-daily-intake',
    'https://sca.coffee/brewing-standards',
})


def remove_legacy_mislabeled_web_sources(state: Dict[str, Any]) -> int:
    """Remove the four old authored fixtures from the shared source library."""
    sources = state.get('sources', [])
    kept = [
        source for source in sources
        if source.get('originalUrl') not in LEGACY_MISLABELED_WEB_URLS
    ]
    removed = len(sources) - len(kept)
    if removed:
        state['sources'] = kept
    return removed


def seed_newsrooms(store, newsroom_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Seed newsroom sources into store workspace state."""
    if newsroom_id is not None and newsroom_id not in ('toa-a', 'toa-b'):
        validate_newsroom_id(newsroom_id)
        raise ApiError(400, 'Corpus chỉ hỗ trợ toa-a và toa-b.')
    with store.lock:
        existing = store.state.get("sources", [])
        existing_keys = {(s.get("newsroomId"), s["id"]) for s in existing}

        if newsroom_id == "toa-a":
            to_add = [s for s in get_newsroom_a_sources() if (s.get("newsroomId"), s["id"]) not in existing_keys]
        elif newsroom_id == "toa-b":
            to_add = [s for s in get_newsroom_b_sources() if (s.get("newsroomId"), s["id"]) not in existing_keys]
        else:
            all_sources = get_two_newsrooms_corpus()
            to_add = [s for s in all_sources if (s.get("newsroomId"), s["id"]) not in existing_keys]

        combined = []
        changed = False
        for old in existing:
            if old.get('originalUrl') in LEGACY_MISLABELED_WEB_URLS:
                changed = True
            else:
                combined.append(old)
        if to_add or changed:
            combined.extend(to_add)
            store.state["sources"] = detect_duplicates(combined)
            store.save()
        if newsroom_id:
            return [s for s in store.state["sources"] if s.get("newsroomId") == newsroom_id]
        return [s for s in store.state["sources"] if s.get("newsroomId") in ("toa-a", "toa-b")]
