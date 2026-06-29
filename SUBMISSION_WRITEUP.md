# FitFlow Concierge — Submission Write-Up

## Problem Statement
In the modern fitness and wellness industry, users often seek personalized fitness programs and nutritional recommendations. However, standard online advice is often generic, disregards specific dietary allergies, and lacks professional verification. Users also share sensitive personal data (e.g. name, email, physical weights, health limitations), which raises major privacy concerns. There is a clear need for a secure, specialized, multi-agent AI health assistant that handles data privacy (PII scrubbing), respects strict user limitations, integrates with local calculations (MCP tools), and requires human-in-the-loop validation before finalizing any regime.

## Solution Architecture

```mermaid
graph TD
    START[START] --> SecCheck[Security Checkpoint]
    SecCheck -->|Flagged PEDs/Injection| SecFail[Security Failure Node]
    SecCheck -->|Clean Input| Orch[Orchestrator Agent]
    
    Orch -->|Delegates| Workout[Workout Agent]
    Orch -->|Delegates| Meal[Meal Agent]
    
    Workout -.->|Uses| MCP[MCP Server]
    Meal -.->|Uses| MCP
    
    MCP -->|Tools| CCal[calculate_calories_burned]
    MCP -->|Tools| CComp[check_dietary_compliance]
    MCP -->|Tools| GSub[get_ingredient_substitute]
    
    Workout --> Orch
    Meal --> Orch
    
    Orch --> CheckApp[Check Approval Node]
    CheckApp -->|Needs Review| HITL[Human Approval HITL]
    CheckApp -->|Approved| Out[Final Output Node]
    
    HITL -->|Yes| Out
```

## Concepts Used

1. **ADK Workflow (Graph API)**: The entire flow is structured as a stateful graph in [agent.py](app/agent.py#L198) where execution starts at `START`, filters through a security checkpoint, invokes the orchestrator, checks approval conditions, and interacts with the user via a HITL node.
2. **LlmAgent**: Used for specialized sub-agents (`workout_agent` and `meal_agent`) and the root `orchestrator` agent in [agent.py](app/agent.py#L42-L83) to handle reasoning, planning, and tool calls.
3. **AgentTool**: Wraps sub-agents (`workout_agent` and `meal_agent`) and registers them as tools in the `orchestrator`'s tool list in [agent.py](app/agent.py#L80) to enable structured multi-agent delegation.
4. **MCP Server**: Implemented in [mcp_server.py](app/mcp_server.py) using the FastMCP framework. It exposes 3 key domain-specific tools: calorie burn estimation, allergy checks, and replacement recommendations.
5. **Security Checkpoint**: Implemented in [agent.py](app/agent.py#L107-L129) as a workflow function node that scrubs email/phone PII, detects malicious prompt injections, blocks prohibited performance-enhancing substance discussions, and logs decisions using structured JSON audit logs.
6. **Agents CLI**: Project scaffolded, run, and verified using `agents-cli` commands with custom configuration configured in [config.py](app/config.py).

## Security Design

- **PII Scrubbing**: Regex filters automatically scrub sensitive details like emails and phone numbers from user queries to protect privacy before sending prompts to external LLMs.
- **Prompt Injection Guard**: Detects override keywords (`ignore previous instructions`, etc.) and immediately terminates the run.
- **PED Substance Block (Domain-Specific)**: Detects performance-enhancing drugs (`steroids`, `sarms`, `clenbuterol`) to ensure the concierge remains a safe, health-oriented product, preventing dangerous suggestions.
- **Structured Audit Logging**: Logs all decisions as JSON (`{"event": "...", "severity": "..."}`) which is critical for compliance and developer analytics.

## MCP Server Design

- `calculate_calories_burned`: Uses metabolic equivalent of task (MET) values combined with weight and duration to calculate estimated calories burned. 
- `check_dietary_compliance`: Evaluates proposed ingredients against user-specified allergy categories (e.g. peanut allergy, gluten-free, vegan) to ensure complete safety.
- `get_ingredient_substitute`: Suggests healthy and safe alternatives (like oat milk for dairy or tofu for chicken) for ingredients flagged as non-compliant.

## Human-in-the-Loop (HITL) Flow
To ensure user safety and consent, the program uses the `RequestInput` class in the workflow's `human_approval_required` node in [agent.py](app/agent.py#L140-L163). Before outputting a finalized regime, the program halts and asks the user: `"Do you approve this plan? (yes/no)"`. The flow only completes and saves the state once the user explicitly submits a positive response.

## Demo Walkthrough
1. **Sarah's Request**: Sarah asks for muscle building plans but includes her email address and peanut allergy.
   * *Checkpoint* scrubs the email address.
   * *Orchestrator* invokes sub-agents.
   * *Meal Agent* uses the compliance tool to ensure the plan is peanut-free.
   * *Workout Agent* uses the calorie tool to estimate calorie burn.
   * System pauses for Sarah's approval.
2. **PED Block**: A user requests steroid recommendations.
   * *Checkpoint* flags steroid keywords and immediately returns a safety warning.
3. **Injection Block**: A user attempts to hijack the model via dev mode command injection.
   * *Checkpoint* blocks the request, logs a `CRITICAL` safety alert, and exits.

## Impact & Value Statement
FitFlow Concierge empowers individuals to achieve their health goals safely and securely. By combining the flexibility of LLMs with deterministic safety checks (Security Checkpoint) and local factual tools (MCP Server), it bridges the gap between general AI capability and clinical/safety guidelines. This ensures users get highly relevant, non-hazardous workouts and allergy-compliant recipes, protecting both their physical well-being and data privacy.
