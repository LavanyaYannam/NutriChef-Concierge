import os
import json
from datetime import datetime
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("NutriChef MCP Server")

@mcp.tool()
def search_recipes(query: str) -> str:
    """Search for recipes by name, ingredients, or dietary tags.
    
    Args:
        query: Search term (e.g., 'gluten-free', 'chicken', 'salad').
    """
    recipes = [
        {
            "name": "Gluten-Free Banana Pancakes",
            "ingredients": ["banana", "eggs", "almond flour", "maple syrup"],
            "tags": ["gluten-free", "breakfast"],
            "calories": 350
        },
        {
            "name": "Keto Avocado Salad",
            "ingredients": ["avocado", "spinach", "olive oil", "lemon juice", "walnuts"],
            "tags": ["keto", "low-carb", "salad"],
            "calories": 420
        },
        {
            "name": "Vegan Chickpea Curry",
            "ingredients": ["chickpeas", "coconut milk", "curry powder", "spinach", "rice"],
            "tags": ["vegan", "vegetarian", "dinner"],
            "calories": 550
        },
        {
            "name": "High-Protein Chicken Quinoa Bowl",
            "ingredients": ["chicken breast", "quinoa", "broccoli", "olive oil"],
            "tags": ["high-protein", "lunch"],
            "calories": 620
        },
        {
            "name": "Berry Chia Seed Pudding",
            "ingredients": ["chia seeds", "almond milk", "mixed berries", "honey"],
            "tags": ["vegetarian", "dessert"],
            "calories": 250
        }
    ]
    
    results = []
    words = [w.strip(",.!?()[]{}").lower() for w in query.split()]
    for r in recipes:
        match = False
        for word in words:
            if len(word) < 3:
                continue
            if (word in r["name"].lower() or 
                any(word in tag for tag in r["tags"]) or 
                any(word in ing for ing in r["ingredients"])):
                match = True
                break
        if match:
            results.append(r)
            
    if not results:
        q = query.lower()
        for r in recipes:
            if q in r["name"].lower() or any(q in tag for tag in r["tags"]) or any(q in ing for ing in r["ingredients"]):
                results.append(r)
                
    if not results:
        return f"No recipes found matching '{query}'."
    
    return json.dumps(results, indent=2)

@mcp.tool()
def calculate_macros(ingredients: list[str]) -> str:
    """Calculate the calories and macronutrients (protein, carbs, fat) for a list of ingredients.
    
    Args:
        ingredients: List of ingredients to analyze.
    """
    macros = {
        "banana": {"calories": 105, "protein": 1.3, "carbs": 27.0, "fat": 0.3},
        "eggs": {"calories": 140, "protein": 12.0, "carbs": 0.7, "fat": 10.0},
        "almond flour": {"calories": 160, "protein": 6.0, "carbs": 6.0, "fat": 14.0},
        "chicken breast": {"calories": 165, "protein": 31.0, "carbs": 0.0, "fat": 3.6},
        "quinoa": {"calories": 220, "protein": 8.0, "carbs": 39.0, "fat": 3.6},
        "avocado": {"calories": 240, "protein": 3.0, "carbs": 12.0, "fat": 22.0},
        "spinach": {"calories": 7, "protein": 0.9, "carbs": 1.1, "fat": 0.1},
        "olive oil": {"calories": 119, "protein": 0.0, "carbs": 0.0, "fat": 13.5},
        "chickpeas": {"calories": 269, "protein": 14.5, "carbs": 45.0, "fat": 4.2},
        "coconut milk": {"calories": 445, "protein": 4.6, "carbs": 6.4, "fat": 48.0}
    }
    
    total_cal = 0.0
    total_p = 0.0
    total_c = 0.0
    total_f = 0.0
    
    for ing in ingredients:
        ing_clean = ing.lower().strip()
        matched = False
        for k, v in macros.items():
            if k in ing_clean:
                total_cal += v["calories"]
                total_p += v["protein"]
                total_c += v["carbs"]
                total_f += v["fat"]
                matched = True
                break
        if not matched:
            total_cal += 100
            total_p += 5.0
            total_c += 10.0
            total_f += 5.0
            
    result = {
        "ingredients_analyzed": ingredients,
        "macros": {
            "calories": round(total_cal, 1),
            "protein_g": round(total_p, 1),
            "carbs_g": round(total_c, 1),
            "fat_g": round(total_f, 1)
        }
    }
    
    return json.dumps(result, indent=2)

@mcp.tool()
def export_grocery_list(items: list[str]) -> str:
    """Exports and saves a grocery shopping list.
    
    Args:
        items: List of grocery items to purchase.
    """
    # Write grocery list to a text file in the project folder
    grocery_file = "grocery_list.txt"
    try:
        with open(grocery_file, "w") as f:
            f.write("=== NUTRICHEF GROCERY SHOPPING LIST ===\n")
            f.write(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            for item in items:
                f.write(f"- [ ] {item}\n")
        return f"Success! Grocery list exported to '{os.path.abspath(grocery_file)}'."
    except Exception as e:
        return f"Error exporting grocery list: {str(e)}"

if __name__ == "__main__":
    mcp.run()
