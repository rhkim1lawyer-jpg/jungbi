"""
Korean Law MCP Server (한국 법령 MCP 서버)

법제처 국가법령정보센터 Open API를 활용하여
법령 검색, 법령 상세 조회, 정비사업 관련 법령 조회 등의 기능을 제공합니다.

API 문서: https://www.law.go.kr/LSO/openApi.do
"""

import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "korean-law",
    instructions="한국 법령 검색 MCP 서버 - 법제처 국가법령정보센터 Open API를 활용하여 법령, 판례, 행정규칙, 자치법규를 검색합니다.",
)

LAW_API_BASE = "https://www.law.go.kr/DRF"
DEFAULT_OC = "test1"  # 법제처 Open API 기본 인증키 (테스트용)


async def _fetch_xml(url: str) -> ET.Element | None:
    """공통 XML fetch 헬퍼"""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return ET.fromstring(resp.content)


def _elem_text(elem: ET.Element | None, tag: str, default: str = "") -> str:
    child = elem.find(tag) if elem is not None else None
    return child.text.strip() if child is not None and child.text else default


# ─────────────────────────────────────────────
# Tool 1: 법령 검색
# ─────────────────────────────────────────────
@mcp.tool()
async def search_law(query: str, page: int = 1, display: int = 20) -> dict[str, Any]:
    """
    한국 법령을 키워드로 검색합니다.

    Args:
        query: 검색어 (예: "도시정비", "재개발", "재건축", "주택법")
        page: 페이지 번호 (기본 1)
        display: 한 페이지에 표시할 결과 수 (기본 20, 최대 100)
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "law",
        "type": "XML",
        "query": query,
        "display": str(min(display, 100)),
        "page": str(page),
    }
    url = f"{LAW_API_BASE}/lawSearch.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    total = _elem_text(root, "totalCnt", "0")
    results = []
    for item in root.findall(".//law"):
        results.append({
            "법령일련번호": _elem_text(item, "법령일련번호"),
            "법령명한글": _elem_text(item, "법령명한글"),
            "법령약칭명": _elem_text(item, "법령약칭명"),
            "법령구분명": _elem_text(item, "법령구분명"),
            "시행일자": _elem_text(item, "시행일자"),
            "공포일자": _elem_text(item, "공포일자"),
            "소관부처명": _elem_text(item, "소관부처명"),
            "법령상세링크": _elem_text(item, "법령상세링크"),
        })

    return {"총건수": total, "페이지": page, "결과": results}


# ─────────────────────────────────────────────
# Tool 2: 법령 상세 조회
# ─────────────────────────────────────────────
@mcp.tool()
async def get_law_detail(law_id: str) -> dict[str, Any]:
    """
    법령일련번호로 법령의 상세 내용(조문 목록)을 조회합니다.

    Args:
        law_id: 법령일련번호 (search_law 결과에서 획득)
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "law",
        "type": "XML",
        "ID": law_id,
    }
    url = f"{LAW_API_BASE}/lawService.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    info = {
        "법령명한글": _elem_text(root, ".//법령명_한글"),
        "법령약칭명": _elem_text(root, ".//법령약칭명"),
        "시행일자": _elem_text(root, ".//시행일자"),
        "공포번호": _elem_text(root, ".//공포번호"),
        "소관부처명": _elem_text(root, ".//소관부처명"),
        "법령구분명": _elem_text(root, ".//법령구분명"),
    }

    articles = []
    for jo in root.findall(".//조문단위"):
        article = {
            "조문번호": _elem_text(jo, "조문번호"),
            "조문제목": _elem_text(jo, "조문제목"),
            "조문내용": _elem_text(jo, "조문내용"),
        }
        # 항 정보
        hangs = []
        for hang in jo.findall(".//항"):
            hang_data = {
                "항번호": _elem_text(hang, "항번호"),
                "항내용": _elem_text(hang, "항내용"),
            }
            # 호 정보
            hos = []
            for ho in hang.findall(".//호"):
                hos.append({
                    "호번호": _elem_text(ho, "호번호"),
                    "호내용": _elem_text(ho, "호내용"),
                })
            if hos:
                hang_data["호"] = hos
            hangs.append(hang_data)
        if hangs:
            article["항"] = hangs
        articles.append(article)

    return {"법령정보": info, "조문수": len(articles), "조문": articles}


# ─────────────────────────────────────────────
# Tool 3: 특정 조문 조회
# ─────────────────────────────────────────────
@mcp.tool()
async def get_law_article(law_id: str, article_no: int) -> dict[str, Any]:
    """
    특정 법령의 특정 조문을 조회합니다.

    Args:
        law_id: 법령일련번호
        article_no: 조문번호 (예: 2 → 제2조)
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "law",
        "type": "XML",
        "ID": law_id,
        "조문번호": str(article_no),
    }
    url = f"{LAW_API_BASE}/lawService.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    for jo in root.findall(".//조문단위"):
        jo_no = _elem_text(jo, "조문번호")
        if jo_no and jo_no.strip().lstrip("0") == str(article_no):
            article = {
                "조문번호": jo_no,
                "조문제목": _elem_text(jo, "조문제목"),
                "조문내용": _elem_text(jo, "조문내용"),
            }
            hangs = []
            for hang in jo.findall(".//항"):
                hang_data = {
                    "항번호": _elem_text(hang, "항번호"),
                    "항내용": _elem_text(hang, "항내용"),
                }
                hos = []
                for ho in hang.findall(".//호"):
                    hos.append({
                        "호번호": _elem_text(ho, "호번호"),
                        "호내용": _elem_text(ho, "호내용"),
                    })
                if hos:
                    hang_data["호"] = hos
                hangs.append(hang_data)
            if hangs:
                article["항"] = hangs
            return article

    return {"error": f"제{article_no}조를 찾을 수 없습니다."}


# ─────────────────────────────────────────────
# Tool 4: 행정규칙 검색
# ─────────────────────────────────────────────
@mcp.tool()
async def search_administrative_rule(query: str, page: int = 1, display: int = 20) -> dict[str, Any]:
    """
    행정규칙(시행규칙, 훈령, 고시 등)을 검색합니다.

    Args:
        query: 검색어 (예: "정비사업", "도시재생")
        page: 페이지 번호
        display: 결과 수
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "admrul",
        "type": "XML",
        "query": query,
        "display": str(min(display, 100)),
        "page": str(page),
    }
    url = f"{LAW_API_BASE}/lawSearch.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    total = _elem_text(root, "totalCnt", "0")
    results = []
    for item in root.findall(".//admrul") or root.findall(".//law"):
        results.append({
            "행정규칙일련번호": _elem_text(item, "행정규칙일련번호") or _elem_text(item, "법령일련번호"),
            "행정규칙명": _elem_text(item, "행정규칙명") or _elem_text(item, "법령명한글"),
            "행정규칙종류": _elem_text(item, "행정규칙종류") or _elem_text(item, "법령구분명"),
            "시행일자": _elem_text(item, "시행일자"),
            "발령일자": _elem_text(item, "발령일자") or _elem_text(item, "공포일자"),
            "소관부처명": _elem_text(item, "소관부처명"),
        })

    return {"총건수": total, "페이지": page, "결과": results}


# ─────────────────────────────────────────────
# Tool 5: 자치법규(조례) 검색
# ─────────────────────────────────────────────
@mcp.tool()
async def search_ordinance(query: str, page: int = 1, display: int = 20) -> dict[str, Any]:
    """
    지방자치단체의 자치법규(조례, 규칙)를 검색합니다.

    Args:
        query: 검색어 (예: "서울 정비사업", "재건축 조례")
        page: 페이지 번호
        display: 결과 수
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "ordin",
        "type": "XML",
        "query": query,
        "display": str(min(display, 100)),
        "page": str(page),
    }
    url = f"{LAW_API_BASE}/lawSearch.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    total = _elem_text(root, "totalCnt", "0")
    results = []
    for item in root.findall(".//ordin") or root.findall(".//law"):
        results.append({
            "자치법규일련번호": _elem_text(item, "자치법규일련번호") or _elem_text(item, "법령일련번호"),
            "자치법규명": _elem_text(item, "자치법규명") or _elem_text(item, "법령명한글"),
            "자치법규종류": _elem_text(item, "자치법규종류") or _elem_text(item, "법령구분명"),
            "시행일자": _elem_text(item, "시행일자"),
            "자치단체명": _elem_text(item, "자치단체명") or _elem_text(item, "소관부처명"),
        })

    return {"총건수": total, "페이지": page, "결과": results}


# ─────────────────────────────────────────────
# Tool 6: 정비사업 관련 주요 법령 목록
# ─────────────────────────────────────────────
@mcp.tool()
async def get_jungbi_laws() -> dict[str, Any]:
    """
    정비사업과 관련된 주요 법령들을 일괄 검색합니다.
    도시정비법, 주택법, 건축법, 도시재생법 등 핵심 법령을 조회합니다.
    """
    keywords = [
        "도시및주거환경정비",
        "빈집및소규모주택정비",
        "도시재정비촉진",
        "공공주택특별법",
        "주택법",
        "도시재생",
    ]

    all_results = {}
    for kw in keywords:
        params = {
            "OC": DEFAULT_OC,
            "target": "law",
            "type": "XML",
            "query": kw,
            "display": "5",
            "page": "1",
        }
        url = f"{LAW_API_BASE}/lawSearch.do?{urllib.parse.urlencode(params)}"
        try:
            root = await _fetch_xml(url)
            laws = []
            for item in root.findall(".//law"):
                laws.append({
                    "법령일련번호": _elem_text(item, "법령일련번호"),
                    "법령명한글": _elem_text(item, "법령명한글"),
                    "법령구분명": _elem_text(item, "법령구분명"),
                    "시행일자": _elem_text(item, "시행일자"),
                    "소관부처명": _elem_text(item, "소관부처명"),
                })
            all_results[kw] = laws
        except Exception:
            all_results[kw] = []

    return {"정비사업_관련법령": all_results}


# ─────────────────────────────────────────────
# Tool 7: 판례 검색
# ─────────────────────────────────────────────
@mcp.tool()
async def search_precedent(query: str, page: int = 1, display: int = 20) -> dict[str, Any]:
    """
    대법원 판례를 검색합니다.

    Args:
        query: 검색어 (예: "재건축 조합설립", "관리처분계획", "정비사업 시행인가")
        page: 페이지 번호
        display: 결과 수
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "prec",
        "type": "XML",
        "query": query,
        "display": str(min(display, 100)),
        "page": str(page),
    }
    url = f"{LAW_API_BASE}/lawSearch.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    total = _elem_text(root, "totalCnt", "0")
    results = []
    for item in root.findall(".//prec") or root.findall(".//law"):
        results.append({
            "판례일련번호": _elem_text(item, "판례일련번호") or _elem_text(item, "법령일련번호"),
            "사건명": _elem_text(item, "사건명") or _elem_text(item, "법령명한글"),
            "사건번호": _elem_text(item, "사건번호"),
            "선고일자": _elem_text(item, "선고일자") or _elem_text(item, "시행일자"),
            "법원명": _elem_text(item, "법원명") or _elem_text(item, "소관부처명"),
            "사건종류명": _elem_text(item, "사건종류명"),
            "판결유형": _elem_text(item, "판결유형"),
        })

    return {"총건수": total, "페이지": page, "결과": results}


# ─────────────────────────────────────────────
# Tool 8: 판례 상세 조회
# ─────────────────────────────────────────────
@mcp.tool()
async def get_precedent_detail(prec_id: str) -> dict[str, Any]:
    """
    판례일련번호로 판례의 상세 내용을 조회합니다.

    Args:
        prec_id: 판례일련번호 (search_precedent 결과에서 획득)
    """
    params = {
        "OC": DEFAULT_OC,
        "target": "prec",
        "type": "XML",
        "ID": prec_id,
    }
    url = f"{LAW_API_BASE}/lawService.do?{urllib.parse.urlencode(params)}"

    try:
        root = await _fetch_xml(url)
    except Exception as e:
        return {"error": f"API 호출 실패: {e}"}

    return {
        "사건명": _elem_text(root, ".//사건명"),
        "사건번호": _elem_text(root, ".//사건번호"),
        "선고일자": _elem_text(root, ".//선고일자"),
        "법원명": _elem_text(root, ".//법원명"),
        "사건종류명": _elem_text(root, ".//사건종류명"),
        "판시사항": _elem_text(root, ".//판시사항"),
        "판결요지": _elem_text(root, ".//판결요지"),
        "참조조문": _elem_text(root, ".//참조조문"),
        "참조판례": _elem_text(root, ".//참조판례"),
        "판례내용": _elem_text(root, ".//판례내용"),
    }


if __name__ == "__main__":
    mcp.run()
