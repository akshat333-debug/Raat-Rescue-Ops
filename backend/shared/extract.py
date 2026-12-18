"""LLM intake extraction: Hindi/Hinglish report text -> structured fields. The LLM only extracts (D-18);
priority, destination and state changes are decided by backend/shared/rules.py."""
import os
from typing import Literal, Optional

from pydantic import BaseModel, Field

MODEL_ID = os.environ.get("RRO_MODEL", "zai.glm-5")  # intake model picked on the DEV split (D-14); RRO_MODEL lets the eval try others
AGENT_MODEL_ID = "openai.gpt-oss-120b"  # coordinator agent: tool calls verified with Strands

Flag = Literal["elderly", "child", "sick", "injured", "intoxicated"]


class Intake(BaseModel):
    count: Optional[int] = Field(None, description="How many people need help; null if not said")
    gender: Optional[Literal["male", "female", "mixed"]] = Field(None, description="null if not said")
    age_group: Optional[Literal["child", "adult", "elderly"]] = Field(
        None, description="Youngest group present: child if any child; null if not said")
    flags: list[Flag] = Field(default_factory=list, description="Only flags the report states or clearly implies")
    landmark: Optional[str] = Field(None, description="The named place only, in English/Latin letters, without words like "
                                    "'ke paas', 'ke neeche', 'near' (e.g. 'Rajiv Chowk metro'); null if no place is named")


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
Count everyone the report says is there, including family members with them (a mother with her son and daughter is 3;
"mummy papa aur teen bacche" is 5). A group of men and women, or a family, is gender mixed.
age_group is the youngest person present: child if anyone is under 18 (a "10 saal ka ladka", "14 saal ke ladke"),
else adult if any adult (aadmi, aurat, ladka, lady, man, woman with no sign of old age), else elderly.
Anyone under 18 also gets the child flag; anyone old also gets the elderly flag.
Write the landmark as the place name alone in English/Latin letters (एम्स = AIIMS, राजीव चौक मेट्रो = Rajiv Chowk metro)."""


def make_model(model_id=None):
    from strands.models.openai import OpenAIModel

    return OpenAIModel(model_id=model_id or MODEL_ID, bedrock_mantle_config={"region": "ap-southeast-2"},
                       params={"temperature": 0})


def extract(text, model):
    from strands import Agent

    agent = Agent(model=model, system_prompt=SYSTEM, callback_handler=None)
    return agent(f"Report: {text}", structured_output_model=Intake).structured_output
