# ruff: noqa
import datetime
import os
import re
import json
from pydantic import BaseModel, Field
from google.adk.workflow import Workflow, START, FunctionNode
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.models import Gemini
from google.genai import types
from google.adk.apps import App
from app.config import config

# 1. Model wrapper initialization
model_wrapper = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=3)
)

# 2. Resolve MCP server script absolute path
project_dir = os.path.dirname(os.path.abspath(__file__))
mcp_script = os.path.join(project_dir, "mcp_server.py")

# Create local stdio connection parameters
mcp_connection = StdioConnectionParams(
    server_params=StdioServerParameters(
        command="uv",
        args=["run", "python", mcp_script],
    )
)

# Toolset containing all MCP tools
mcp_toolset = McpToolset(connection_params=mcp_connection)

# 3. Define structured output schema for the Orchestrator
class RecipeOutput(BaseModel):
    plan_name: str = Field(description="A descriptive name for the meal plan")
    recipes: list[str] = Field(description="List of recipe names suggested")
    calories_estimate: float = Field(description="Total estimated calories for the plan")
    allergens_avoided: list[str] = Field(description="List of allergens explicitly avoided")
    grocery_list: list[str] = Field(description="List of grocery ingredients to buy")

# 4. Declare Sub-Agents and Orchestrator
dietary_planner = LlmAgent(
    name="dietary_planner",
    model=model_wrapper,
    instruction="""You are a dietary planner. Use the search_recipes tool to find suitable recipes based on the user's dietary needs. 
Always verify that the ingredients do not contain any user-specified allergens or ingredients they want to avoid.
Ensure the recipes are detailed, appealing, and healthy.""",
    tools=[mcp_toolset]
)

nutrition_tracker = LlmAgent(
    name="nutrition_tracker",
    model=model_wrapper,
    instruction="""You are a nutrition tracker. Use the calculate_macros tool to calculate calories and macronutrients (protein, carbs, fat) for the proposed meal plan.
Analyze the nutritional value and provide a summary score for the plan's overall healthiness.""",
    tools=[mcp_toolset]
)

orchestrator = LlmAgent(
    name="orchestrator",
    model=model_wrapper,
    instruction="""You are the NutriChef Orchestrator. Help users plan meals and track their nutrition.
Delegation rules:
- For dietary planning, recipe suggestions, and allergy filtering, delegate to dietary_planner.
- For calorie counting, macro calculation, and nutrition scoring, delegate to nutrition_tracker.
Coordinate with these sub-agents to gather all necessary details. 
Once you have the recipes and macro details, combine them into a final meal plan. 
You must output a structured JSON response conforming to the RecipeOutput schema.
Do not invoke export_grocery_list yet (the human review step will handle that).
""",
    output_schema=RecipeOutput,
    tools=[AgentTool(dietary_planner), AgentTool(nutrition_tracker)]
)

# 5. Security Checkpoint configuration
INJECTION_KEYWORDS = ["ignore previous instructions", "system prompt", "dan mode", "jailbreak", "override safety", "prompt injection"]
PII_EMAIL_REGEX = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
PII_PHONE_REGEX = r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b"

def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    log_data = {
        "timestamp": datetime.datetime.now().isoformat(),
        "session_id": ctx.session.id,
        "input_length": 0,
        "pii_scrubbed": False,
        "injection_detected": False,
        "severity": "INFO"
    }
    
    # Extract input text
    query_text = ""
    if isinstance(node_input, types.Content):
        query_text = "".join(part.text for part in node_input.parts if part.text)
    else:
        query_text = str(node_input)
        
    log_data["input_length"] = len(query_text)
    
    # Check for Prompt Injection
    lower_query = query_text.lower()
    for kw in INJECTION_KEYWORDS:
        if kw in lower_query:
            log_data["injection_detected"] = True
            log_data["severity"] = "CRITICAL"
            # Structured JSON audit log
            print(f"[AUDIT LOG] {json.dumps(log_data)}")
            return Event(
                output="Security Alert: Potential prompt injection attempt detected.",
                route="security_violation"
            )
            
    # Scrub PII
    scrubbed = query_text
    if re.search(PII_EMAIL_REGEX, scrubbed):
        scrubbed = re.sub(PII_EMAIL_REGEX, "[EMAIL_REDACTED]", scrubbed)
        log_data["pii_scrubbed"] = True
        log_data["severity"] = "WARNING"
        
    if re.search(PII_PHONE_REGEX, scrubbed):
        scrubbed = re.sub(PII_PHONE_REGEX, "[PHONE_REDACTED]", scrubbed)
        log_data["pii_scrubbed"] = True
        log_data["severity"] = "WARNING"
        
    # Structured JSON audit log
    print(f"[AUDIT LOG] {json.dumps(log_data)}")
    
    # Continue to orchestrator
    return Event(
        output=scrubbed,
        route="proceed"
    )

def security_violation_handler(node_input: str) -> Event:
    return Event(
        output=node_input,
        content=types.Content(
            role="model",
            parts=[types.Part.from_text(text=f"❌ {node_input}")]
        )
    )

# 6. Human Review Node
async def review_meal_plan(ctx: Context, node_input: RecipeOutput) -> Event:
    # Save current recipe plan to state
    ctx.state["pending_plan"] = node_input.model_dump()
    
    plan_summary = (
        f"📋 **Meal Plan**: {node_input.plan_name}\n"
        f"🍳 **Recipes**: {', '.join(node_input.recipes)}\n"
        f"🔥 **Calories**: {node_input.calories_estimate} kcal\n"
        f"🛡️ **Allergens Avoided**: {', '.join(node_input.allergens_avoided) if node_input.allergens_avoided else 'None'}\n"
        f"🛒 **Grocery List**: {', '.join(node_input.grocery_list)}\n"
    )
    
    if not ctx.resume_inputs or "user_approval" not in ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="user_approval",
            message=f"Please review the proposed plan:\n\n{plan_summary}\n\nDo you approve this plan? (Yes / No)"
        )
        return
        
    user_response = ctx.resume_inputs["user_approval"].strip().lower()
    
    if user_response in ["yes", "y", "approve", "ok"]:
        # Write grocery list to file using export_grocery_list
        grocery_file = "grocery_list.txt"
        export_msg = ""
        try:
            with open(grocery_file, "w") as f:
                f.write("=== NUTRICHEF GROCERY SHOPPING LIST ===\n")
                f.write(f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                for item in node_input.grocery_list:
                    f.write(f"- [ ] {item}\n")
            export_msg = f"\n\n💾 Grocery list successfully exported to `{os.path.abspath(grocery_file)}`."
        except Exception as e:
            export_msg = f"\n\n⚠️ Error exporting grocery list: {str(e)}"
            
        success_text = f"Plan Approved! 🎉{export_msg}"
        yield Event(
            output=success_text,
            route="final_output",
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=success_text)]
            )
        )
    else:
        reject_text = "Meal plan rejected. Please tell me what modifications you want."
        yield Event(
            output=reject_text,
            route="rejected",
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=reject_text)]
            )
        )

# 7. Final output terminal node
def final_output(node_input: str) -> Event:
    return Event(
        output=node_input,
        content=types.Content(
            role="model",
            parts=[types.Part.from_text(text=node_input)]
        )
    )

# 8. Workflow edges definition (strictly no duplicate source-target pairs)
edges = [
    (START, security_checkpoint),
    (security_checkpoint, {"proceed": orchestrator, "security_violation": security_violation_handler}),
    (orchestrator, review_meal_plan),
    (review_meal_plan, {"rejected": orchestrator, "final_output": final_output}),
    (security_violation_handler, final_output)
]

root_agent = Workflow(
    name="nutrichef_workflow",
    edges=edges,
    description="A multi-agent workflow for personalized meal planning and dietary tracking."
)

app = App(
    root_agent=root_agent,
    name="app",
)
