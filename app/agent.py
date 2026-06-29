import os
import re
import json
import logging
import sys
from typing import List, Optional, Any
from pydantic import BaseModel, Field

from google.adk.agents import Agent, LlmAgent
from google.adk.agents.context import Context
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.workflow import Workflow, START
from google.adk.events.event import Event
from google.adk.apps import App, ResumabilityConfig
from google.adk.events.request_input import RequestInput
from google.genai import types

# Import config
from app.config import config

logger = logging.getLogger("fitflow")

# Define MCP Server Setup
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
MCP_SERVER_PATH = os.path.join(CURRENT_DIR, "mcp_server.py")

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[MCP_SERVER_PATH],
        )
    )
)

# Define Data Schemas
class UserProfile(BaseModel):
    weight_kg: float = Field(..., description="Weight of the user in kilograms")
    height_cm: float = Field(..., description="Height of the user in centimeters")
    goals: str = Field(..., description="Fitness and dietary goals of the user")
    dietary_restrictions: List[str] = Field(default_factory=list, description="Dietary restrictions or allergies")

class WorkoutPlan(BaseModel):
    exercises: List[str] = Field(..., description="List of exercises in the workout plan")
    duration_minutes: int = Field(..., description="Total duration of the workout in minutes")
    target_focus: str = Field(..., description="Target muscle group or fitness focus")

class MealPlan(BaseModel):
    meals: List[str] = Field(..., description="List of meals in the plan")
    calories: int = Field(..., description="Total calorie target for the meal plan")
    grocery_list: List[str] = Field(..., description="List of grocery items needed for the meals")

class ConciergeOutput(BaseModel):
    summary: str = Field(..., description="A friendly summary of the generated fitness and nutrition plan")
    workout_plan: Optional[WorkoutPlan] = Field(None, description="The custom workout plan")
    meal_plan: Optional[MealPlan] = Field(None, description="The custom meal plan")

# Define Specialized Agents
workout_agent = LlmAgent(
    name="workout_agent",
    model=config.model,
    instruction="""You are a workout planning specialist.
Generate a custom workout plan based on the user's profile and requests.
Use the calculate_calories_burned tool to estimate and report calories burned for the suggested exercises.
Ensure the plan includes exercises, duration, and target focus.
Be encouraging and precise.
""",
    tools=[mcp_toolset],
    output_schema=WorkoutPlan,
    output_key="workout_plan",
)

meal_agent = LlmAgent(
    name="meal_agent",
    model=config.model,
    instruction="""You are a nutrition and meal planning specialist.
Generate a custom meal plan and grocery list based on the user's profile and requests.
Use the check_dietary_compliance tool to verify that all ingredients are safe and compliant with the user's dietary restrictions.
If any ingredient violates the restrictions, use get_ingredient_substitute to find an alternative.
Ensure you respect all dietary restrictions and allergies.
""",
    tools=[mcp_toolset],
    output_schema=MealPlan,
    output_key="meal_plan",
)

orchestrator = LlmAgent(
    name="orchestrator",
    model=config.model,
    instruction="""You are the FitFlow Concierge Orchestrator.
Your goal is to coordinate fitness and meal planning for the user.
You have access to:
- workout_agent (via AgentTool): specialized workout planner
- meal_agent (via AgentTool): specialized meal planner

When the user asks for a workout, call the workout_agent.
When they ask for meals/groceries, call the meal_agent.
When they ask for both, call both.
Synthesize the final results into a cohesive summary.
""",
    tools=[AgentTool(workout_agent), AgentTool(meal_agent)],
    output_schema=ConciergeOutput,
    output_key="concierge_output",
)

# Workflow Function Nodes
def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    user_text = ""
    if node_input and node_input.parts:
        user_text = " ".join([p.text for p in node_input.parts if p.text])
        
    # Check prompt injection
    injection_keywords = ["ignore previous instructions", "system prompt", "override", "you are now a", "dev mode"]
    if any(kw in user_text.lower() for kw in injection_keywords):
        audit = {"event": "prompt_injection", "severity": "CRITICAL", "input": user_text}
        logger.warning(json.dumps(audit))
        return Event(output="Security Check Failed: Request blocked due to potential prompt injection.", route="security_event")
        
    # Domain-specific rule: block performance-enhancing drug discussions (steroids, sarms, etc.)
    prohibited_substances = ["steroid", "sarm", "clenbuterol", "anabolic", "dianabol", "trenbolone"]
    if any(sub in user_text.lower() for sub in prohibited_substances):
        audit = {"event": "prohibited_substances", "severity": "CRITICAL", "input": user_text}
        logger.warning(json.dumps(audit))
        return Event(output="Security Check Failed: Request blocked due to discussion of prohibited substances.", route="security_event")

    # PII scrubbing
    email_regex = r'[\w\.-]+@[\w\.-]+\.\w+'
    phone_regex = r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b'
    scrubbed = re.sub(email_regex, "[EMAIL_REDACTED]", user_text)
    scrubbed = re.sub(phone_regex, "[PHONE_REDACTED]", scrubbed)
    
    audit = {"event": "input_checked", "severity": "INFO", "pii_scrubbed": scrubbed != user_text}
    logger.info(json.dumps(audit))
    
    clean_content = types.Content(role="user", parts=[types.Part.from_text(text=scrubbed)])
    return Event(output=clean_content, state={"clean_input": scrubbed})

def security_failure(node_input: str):
    yield Event(
        content=types.Content(role="model", parts=[types.Part.from_text(text=node_input)]),
        output=node_input
    )

def check_approval(ctx: Context, node_input: ConciergeOutput) -> Event:
    # Check if user already approved in previous iteration
    if ctx.state.get("plan_approved") is True:
        return Event(output=node_input, route="approved")
    return Event(output=node_input, route="needs_approval")

async def human_approval_required(ctx: Context, node_input: ConciergeOutput):
    if not ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="plan_approval",
            message=f"I have created a custom plan for you:\n\n{node_input.summary}\n\nDo you approve this plan? (yes/no)"
        )
        return
        
    user_response = ctx.resume_inputs.get("plan_approval", "").strip().lower()
    if "yes" in user_response or "approve" in user_response:
        yield Event(output=node_input, route="approved", state={"plan_approved": True})
    else:
        yield Event(
            output=f"Plan rejected by user. Feedback: {user_response}",
            route="rejected",
            state={"plan_approved": False}
        )

def final_output(node_input: Any):
    if isinstance(node_input, ConciergeOutput):
        text = f"### FitFlow Concierge Plan\n\n{node_input.summary}\n\n"
        if node_input.workout_plan:
            text += f"**Workout Plan:**\n"
            for ex in node_input.workout_plan.exercises:
                text += f"- {ex}\n"
            text += f"Duration: {node_input.workout_plan.duration_minutes} minutes | Focus: {node_input.workout_plan.target_focus}\n\n"
        if node_input.meal_plan:
            text += f"**Meal Plan:**\n"
            for meal in node_input.meal_plan.meals:
                text += f"- {meal}\n"
            text += f"Calories: {node_input.meal_plan.calories} kcal\n"
            text += f"Grocery List:\n"
            for item in node_input.meal_plan.grocery_list:
                text += f"- {item}\n"
        yield Event(
            content=types.Content(role="model", parts=[types.Part.from_text(text=text)]),
            output=text
        )
    else:
        yield Event(
            content=types.Content(role="model", parts=[types.Part.from_text(text=str(node_input))]),
            output=str(node_input)
        )

# Construct Workflow Graph
fitflow_workflow = Workflow(
    name="fitflow_workflow",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {"security_event": security_failure, "__DEFAULT__": orchestrator}),
        (orchestrator, check_approval),
        (check_approval, {"needs_approval": human_approval_required, "approved": final_output}),
        (human_approval_required, final_output)
    ]
)

# App Container
app = App(
    name="app",
    root_agent=fitflow_workflow,
    resumability_config=ResumabilityConfig(is_resumable=True)
)
