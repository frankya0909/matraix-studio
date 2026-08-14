"""Persona 相关端点。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from matraix_studio.persona import PersonaPool
from matraix_studio.persona.narrative import render_dimension_sections
from matraix_studio.persona.schema import category_infos, load_dimension_catalog, persona_summary

router = APIRouter(prefix="/api/personas", tags=["personas"])


def _pool(request: Request) -> PersonaPool:
    return request.app.state.pool


@router.get("/pools")
async def list_pools(request: Request):
    return {"pools": _pool(request).sources}


@router.get("/catalog")
async def catalog():
    """维度目录（供筛选器与 persona 详情展示）。"""
    by_id = load_dimension_catalog()
    groups = []
    for cat in category_infos():
        dims = []
        for dim in by_id.values():
            if dim.category == cat.name:
                dims.append({
                    "id": dim.id, "label": dim.label, "description": dim.description,
                    "values": list(dim.values[:40]), "total_values": len(dim.values),
                })
        groups.append({"name": cat.name, "count": cat.count, "dimensions": dims})
    return {"groups": groups}


@router.get("")
async def list_personas(
    request: Request,
    limit: int = Query(60, ge=1, le=500),
    offset: int = Query(0, ge=0),
    q: str = "",
):
    """浏览/搜索 dev-sample persona 池。"""
    pool = _pool(request)
    personas = pool.all()
    if q:
        personas = [p for p in personas if q.lower() in p.display_name.lower()]
    total = len(personas)
    page = personas[offset:offset + limit]
    return {
        "total": total,
        "items": [
            {"persona_id": p.persona_id, "display_name": p.display_name,
             "source": p.source, "dimension_count": len(p.dimensions),
             "summary": persona_summary(p.dimensions)}
            for p in page
        ],
    }


@router.get("/{persona_id}")
async def get_persona(request: Request, persona_id: str):
    pool = _pool(request)
    persona = pool.get(persona_id)
    if persona is None:
        raise HTTPException(status_code=404, detail=f"persona {persona_id} 不存在")
    sections = render_dimension_sections(persona.dimensions)
    return {
        **persona.to_dict(),
        "dimension_count": len(persona.dimensions),
        "summary": persona_summary(persona.dimensions),
        "narrative_sections": sections,
    }


@router.post("/{persona_id}/narrative")
async def persona_narrative(request: Request, persona_id: str):
    pool = _pool(request)
    persona = pool.get(persona_id)
    if persona is None:
        raise HTTPException(status_code=404, detail=f"persona {persona_id} 不存在")
    from matraix_studio.persona.narrative import render_identity_narrative

    return {"persona_id": persona_id, "system_prompt": render_identity_narrative(persona)}
