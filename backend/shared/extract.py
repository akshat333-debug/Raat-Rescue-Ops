"""LLM intake extraction: Hindi/Hinglish report text -> structured fields. The LLM only extracts (D-18);
priority, destination and state changes are decided by backend/shared/rules.py."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

MODEL_ID = "openai.gpt-oss-120b"  # D-14: default until the DEV split picks a model

Flag = Literal["elderly", "child", "sick", "injured", "intoxicated"]


class Intake(BaseModel):
    count: Optional[int] = Field(None, description="How many people need help; null if not said")
    gender: Optional[Literal["male", "female", "mixed"]] = Field(None, description="null if not said")
    age_group: Optional[Literal["child", "adult", "elderly"]] = Field(
        None, description="Youngest group present: child if any child; null if not said")
    flags: list[Flag] = Field(default_factory=list, description="Only flags the report states or clearly implies")
    landmark: Optional[str] = Field(None, description="Place words exactly as the spotter gave them; null if none")


SYSTEM = """Reasoning: low
You read short reports from people in Delhi who saw someone out in the cold at night.
Reports may be Hindi, Hinglish or English, typed or transcribed from speech.
Fill the fields from what the report says. Do not guess: leave a field null (or flags empty) when the report
does not say it. "budhe/buzurg/dada/amma" means elderly; "baccha/bachi" means child; "behosh, khoon, chot"
mean injured; "bimar, bukhar, khaans" mean sick; "nashe mein, sharabi" means intoxicated.
Speech transcripts usually arrive in Devanagari: the same words apply (बुज़ुर्ग/बूढ़े = elderly, बच्चा/बच्ची = child,
बेहोश/खून/चोट = injured, बीमार/बुखार/खाँसी = sick, नशे में/शराबी = intoxicated).
English words count the same: "elderly/old man/old woman" = elderly, "child/kid/baby" = child, "sick/fever/cough" = sick,
"injured/bleeding/unconscious" = injured, "drunk" = intoxicated, "woman" = female, "man" = male.
An elderly flag also means age_group elderly (unless a child is there); a child flag means age_group child."""


def make_model():
    from strands.models.openai import OpenAIModel

    return OpenAIModel(model_id=MODEL_ID, bedrock_mantle_config={"region": "ap-southeast-2"},
                       params={"temperature": 0})


def extract(text, model):
    from strands import Agent

    agent = Agent(model=model, system_prompt=SYSTEM, callback_handler=None)
    return agent(f"Report: {text}", structured_output_model=Intake).structured_output
