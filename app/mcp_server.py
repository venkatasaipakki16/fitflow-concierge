from mcp.server.fastmcp import FastMCP

mcp = FastMCP("FitFlow MCP Server")

@mcp.tool()
def calculate_calories_burned(exercise: str, duration_minutes: int, weight_kg: float) -> str:
    """Calculates estimated calories burned for an activity.
    
    Args:
        exercise: The type of exercise (e.g. running, cycling, swimming, lifting, yoga)
        duration_minutes: Duration in minutes
        weight_kg: Weight of the user in kg
    """
    met_map = {
        "running": 9.8,
        "cycling": 7.5,
        "swimming": 8.0,
        "lifting": 3.5,
        "yoga": 2.5,
        "walking": 3.8
    }
    exercise_lower = exercise.lower()
    met = 5.0  # default MET
    for k, v in met_map.items():
        if k in exercise_lower:
            met = v
            break
            
    # Calories = MET * 3.5 * weight / 200 * duration
    calories = met * 3.5 * weight_kg / 200.0 * duration_minutes
    return f"Calculated: {round(calories)} kcal burned doing {exercise} for {duration_minutes} minutes."

@mcp.tool()
def check_dietary_compliance(ingredients: list[str], dietary_restrictions: list[str]) -> str:
    """Checks ingredients against user's dietary restrictions.
    
    Args:
        ingredients: List of food ingredients to check
        dietary_restrictions: List of dietary restrictions (e.g. peanut allergy, gluten-free, vegan, vegetarian, dairy-free)
    """
    flagged = []
    allergen_map = {
        "peanut allergy": ["peanut", "groundnut", "arachis oil"],
        "gluten-free": ["wheat", "barley", "rye", "bread", "pasta", "flour"],
        "vegan": ["milk", "egg", "cheese", "butter", "chicken", "beef", "pork", "fish", "meat", "honey"],
        "vegetarian": ["chicken", "beef", "pork", "fish", "meat"],
        "dairy-free": ["milk", "cheese", "butter", "yogurt", "cream"]
    }
    
    for restriction in dietary_restrictions:
        rest_lower = restriction.lower()
        triggers = allergen_map.get(rest_lower, [rest_lower])
        for ing in ingredients:
            ing_lower = ing.lower()
            if any(t in ing_lower for t in triggers):
                flagged.append(f"'{ing}' violates restriction '{restriction}'")
                
    if flagged:
        return "Warning: " + ", ".join(flagged)
    return "All ingredients are compliant with restrictions."

@mcp.tool()
def get_ingredient_substitute(restricted_ingredient: str) -> str:
    """Suggests an alternative ingredient for a restricted or allergenic item.
    
    Args:
        restricted_ingredient: The ingredient to replace (e.g. peanut, milk, egg, butter, chicken)
    """
    subs = {
        "peanut": "almond butter or sunflower seed butter",
        "milk": "almond milk, oat milk, or soy milk",
        "butter": "olive oil or coconut oil",
        "egg": "flaxseed meal (mixed with water), applesauce, or mashed banana",
        "wheat flour": "almond flour or coconut flour",
        "pasta": "zucchini noodles or spaghetti squash",
        "chicken": "tofu, tempeh, or chickpeas",
        "beef": "portobello mushrooms or lentils"
    }
    ing_lower = restricted_ingredient.lower()
    for k, v in subs.items():
        if k in ing_lower:
            return f"Substitute for {restricted_ingredient}: Use {v}."
    return f"No common substitute found for {restricted_ingredient}. Try using a similar plant-based alternative."

if __name__ == "__main__":
    mcp.run()
