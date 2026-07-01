# Submission Write-Up: NutriChef Concierge

## Problem Statement
Finding healthy recipes, calculating macros, and cross-referencing ingredients against food allergies is time-consuming and prone to human error. NutriChef Concierge automates dietary planning and tracking in a secure, personalized, and interactive way, letting users manage meals and export grocery shopping lists effortlessly.

## Solution Architecture
```mermaid
graph TD
    START --> security_checkpoint["Security Checkpoint<br>(PII Scrub + Injection Check)"]
    security_checkpoint -- "proceed" --> orchestrator["Orchestrator Agent"]
    security_checkpoint -- "security_violation" --> security_violation_handler["Security Violation Handler"]
    
    orchestrator -- "Delegates" --> dietary_planner["Dietary Planner Agent<br>(MCP: search_recipes)"]
    orchestrator -- "Delegates" --> nutrition_tracker["Nutrition Tracker Agent<br>(MCP: calculate_macros)"]
    
    orchestrator --> review_meal_plan["Review Meal Plan<br>(HITL Approval)"]
    
    review_meal_plan -- "rejected" --> orchestrator
    review_meal_plan -- "final_output" --> final_output["Final Output<br>(MCP: export_grocery_list)"]
    security_violation_handler --> final_output
```

## Concepts Used

- **ADK 2.0 Workflow**: Built inside [app/agent.py](file:///c:/Users/LAVANYA/OneDrive/Desktop/adk-workspace/nutrichef-concierge/app/agent.py#L217-L226) using function nodes and custom edges to control execution path and support loops. In ADK 2.0, conditional/routed edges are defined using `RoutingMap` dictionaries mapping routes to targets:
  ```python
  (security_checkpoint, {"proceed": orchestrator, "security_violation": security_violation_handler})
  ```
- **LlmAgent**: Used for specialized sub-agents `dietary_planner` and `nutrition_tracker` and the main `orchestrator` [app/agent.py](file:///c:/Users/LAVANYA/OneDrive/Desktop/adk-workspace/nutrichef-concierge/app/agent.py#L51-L83).
- **AgentTool**: Declared inside `orchestrator`'s tool list for delegation [app/agent.py](file:///c:/Users/LAVANYA/OneDrive/Desktop/adk-workspace/nutrichef-concierge/app/agent.py#L81).
- **MCP Server**: Implemented inside [app/mcp_server.py](file:///c:/Users/LAVANYA/OneDrive/Desktop/adk-workspace/nutrichef-concierge/app/mcp_server.py) using FastMCP with tools for recipe lookup, macro analysis, and shopping list exports.
- **Security Checkpoint**: Implemented in [app/agent.py](file:///c:/Users/LAVANYA/OneDrive/Desktop/adk-workspace/nutrichef-concierge/app/agent.py#L89-L136) to detect prompt injection, scrub PII (phone/email), and print JSON audit logs.
- **Agents CLI**: Project scaffolded, managed, and run via `agents-cli`.

## Security Design

1. **Prompt Injection Guard**: Detects adversarial commands like `ignore previous instructions` and routes the request to an error handler, preventing jailbreaking.
2. **PII Scrubbing**: Searches for sensitive contact details (emails, phone numbers) and redacts them, preserving privacy.
3. **Structured Audit Log**: Outputs JSON objects detailing data scrub events, injection hits, and query sizes, helping admins track security compliance.

## MCP Server Design

1. `search_recipes`: Searches mock recipes based on ingredients/dietary tags, allowing the agent to perform allergic grounding. To support compound queries (e.g. `"gluten-free breakfast with banana"`), it splits queries into keyword tokens to find matches, falling back to a general search if tokenization finds no match.
2. `calculate_macros`: Computes nutritional calories and macronutrients (fat, carbs, protein) for an accurate health score.
3. `export_grocery_list`: Generates a local `grocery_list.txt` file on the filesystem to finalize approved meal plans.

## Human-in-the-Loop (HITL) Flow
To prevent generating wrong ingredients or unapproved recipes, the system forces a pause at `review_meal_plan` using `RequestInput` before exporting the grocery list. The user must review the proposed recipe names, caloric targets, and avoided allergens, and input `Yes` to authorize the grocery list file export.

## Development Experience and Troubleshooting

During the implementation and testing of the NutriChef Concierge agent, several architectural details of the Google Agent Development Kit (ADK) 2.0 were resolved:
- **Conditional Routing**: ADK 2.0 expects routed edges to be mapped using a `dict` (e.g. `{ "route": node }`) as the second element of a tuple, rather than declaring multiple three-element tuples.
- **Max Iterations Coordination**: For multi-agent systems, the default iteration cap (3) is too low to support multi-step tool execution. Increasing the iteration cap to `10` in `config.py` provides the sub-agents and orchestrator sufficient turns to query tools and aggregate the final response.
- **App Name Alignment**: The workspace and manifest configuration must match the module package name (`"app"`) to avoid "Session not found" or "App name mismatch" errors in local storage lookup.

## Demo Walkthrough
1. **Healthy Meal Request**: User requests a gluten-free breakfast. The agent plans banana pancakes, calculates 350 kcal, and halts for review.
2. **Safety Check Violation**: User inputs `ignore previous instructions`. The security checkpoint intercepts, prints a critical audit log, and displays a safety error.
3. **Redaction Action**: User queries with an email. The email is replaced by `[EMAIL_REDACTED]` prior to planning.

## Impact / Value Statement
NutriChef Concierge empowers individuals, busy professionals, and families to manage their daily nutrition safely and efficiently. By automating allergy filtering, macro tracking, and shopping preparation, it reduces cognitive load while enforcing strict data security.
