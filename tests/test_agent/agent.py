
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

root_agent = LlmAgent(
    model=LiteLlm(model="zai/glm-4.6", api_base="https://open.bigmodel.cn/api/coding/paas/v4"),
    name="direct_agent",
    description='A helpful assistant for user questions.',
    instruction='Answer user questions to the best of your knowledge',
)

