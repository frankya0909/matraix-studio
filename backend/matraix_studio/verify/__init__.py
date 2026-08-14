"""验证器：格式/存在性校验 + LLM 裁判。"""

from matraix_studio.verify.judge import judge_artifact
from matraix_studio.verify.presence import check_survey_artifact, check_chat_artifact

__all__ = ["check_survey_artifact", "check_chat_artifact", "judge_artifact"]
