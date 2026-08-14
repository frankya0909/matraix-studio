"""把 dev-sample persona 池从 200 扩充到 1000（合成生成）。

生成方式：以现有 persona 为模板，逐维度从 1290 维目录重新采样取值；
稀疏家族（lang_* / ind_* / cult_* 等）保持 85% 空值，贴近真实数据分布；
缺失的核心维度（年龄/地区/领域等）自动补齐，保证筛选与分层采样可用。

幂等：已存在的 persona_id 跳过，重复运行只会补足差额。

用法（在仓库根目录）：
    backend/.venv/Scripts/python.exe scripts/expand_pool.py
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import yaml

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from matraix_studio.config import get_settings  # noqa: E402
from matraix_studio.persona.loader import load_personas  # noqa: E402
from matraix_studio.persona.schema import is_nullish, load_dimension_catalog  # noqa: E402

TARGET = 1000
SEED = 42
SPARSE_KEEP_NULL_P = 0.85  # 模板里为空值的维度，85% 概率保持空值
MIN_TEMPLATE_DIMS = 30  # 只挑维度数足够的模板，避免生成大量空壳

# 核心维度：模板缺失时补齐，保证每个合成 persona 可被筛选/分层/摘要
CORE_DIMS = (
    "age_bracket", "region", "gender_identity", "socioeconomic_band",
    "domain", "life_stage", "dominant_trait", "risk_tolerance", "values_priority",
)


def _non_nullish(dim) -> list[str]:
    opts = [v for v in dim.values if not is_nullish(v)]
    return opts or list(dim.values)


def _make_dimensions(rng: random.Random, template_dims: dict[str, str], catalog) -> dict[str, str]:
    dims: dict[str, str] = {}
    for key, tpl_val in template_dims.items():
        dim = catalog.get(key)
        if not dim or not dim.values:
            dims[key] = tpl_val
            continue
        if is_nullish(tpl_val):
            # 稀疏家族保持稀疏：大部分保持空值，小部分抽一个非空值
            if rng.random() < SPARSE_KEEP_NULL_P:
                dims[key] = tpl_val
            else:
                dims[key] = rng.choice(_non_nullish(dim))
        else:
            dims[key] = rng.choice(_non_nullish(dim))
    for key in CORE_DIMS:
        if key not in dims:
            dim = catalog.get(key)
            if dim and dim.values:
                dims[key] = rng.choice(_non_nullish(dim))
    return dict(sorted(dims.items()))


def _update_manifest(ds_dir: Path, existing_ids: set[str], created: list[dict]) -> None:
    """同步 manifest.json：count、source_counts.synthetic 与 personas 列表。"""
    mf_path = ds_dir / "manifest.json"
    mf = json.loads(mf_path.read_text(encoding="utf-8"))
    total = len(existing_ids) + len(created)
    mf["count"] = total
    mf["source_counts"]["synthetic"] = mf["source_counts"].get("synthetic", 0) + len(created)
    for c in created:
        dims = c["dimensions"]
        mf["personas"].append({
            "persona_id": c["persona_id"],
            "path": f"persona/datasets/matraix-persona-dev-sample/persona_{c['persona_id']}.yaml",
            "source": "synthetic",
            "display_name": c["display_name"],
            "dimensions": {
                k: dims[k] for k in ("age_bracket", "region", "domain", "life_stage") if k in dims
            },
        })
    mf_path.write_text(json.dumps(mf, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    rng = random.Random(SEED)
    ds_dir = get_settings().persona_pool_dir
    catalog = load_dimension_catalog()

    existing = load_personas(ds_dir)
    templates = [p for p in existing.values() if len(p.dimensions) >= MIN_TEMPLATE_DIMS] or list(existing.values())
    names = sorted({p.display_name for p in existing.values() if p.display_name})
    existing_ids = set(existing)
    print(f"现有 persona: {len(existing)} 人，可用模板 {len(templates)} 个，姓名池 {len(names)} 个")

    numeric_ids = [int(pid) for pid in existing if pid.isdigit()]
    next_id = max(numeric_ids) + 1 if numeric_ids else 1

    created: list[dict] = []
    while len(existing_ids) + len(created) < TARGET:
        pid = f"{next_id:04d}"
        next_id += 1
        tpl = rng.choice(templates)
        dims = _make_dimensions(rng, tpl.dimensions, catalog)
        doc = {
            "persona_id": pid,
            "version": "1.0",
            "source": "synthetic",
            "display_name": rng.choice(names),
            "dimensions": dims,
        }
        (ds_dir / f"persona_{pid}.yaml").write_text(
            yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
        created.append({"persona_id": pid, "display_name": doc["display_name"], "dimensions": dims})

    _update_manifest(ds_dir, existing_ids, created)

    # 自检：重新加载池并抽样
    from matraix_studio.persona.sampling import PersonaPool, sample_personas
    pool = PersonaPool()
    assert len(pool.all()) == TARGET, f"池大小 {len(pool.all())} != {TARGET}"
    sampled = sample_personas(pool, n=TARGET, seed=1)
    assert len(sampled) == TARGET, f"抽样 {len(sampled)} != {TARGET}"
    assert len({p["persona_id"] for p in sampled}) == TARGET, "抽样出现重复 persona"
    print(f"生成 {len(created)} 个合成 persona，池共 {TARGET} 人；抽样 {TARGET} 人无重复 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
