"""Persona：1290 维 schema 目录、样本加载、身份叙事渲染、采样。"""

from matraix_studio.persona.loader import Persona, load_persona, load_personas
from matraix_studio.persona.narrative import render_identity_narrative
from matraix_studio.persona.sampling import PersonaPool, sample_personas

__all__ = [
    "Persona",
    "load_persona",
    "load_personas",
    "render_identity_narrative",
    "PersonaPool",
    "sample_personas",
]
