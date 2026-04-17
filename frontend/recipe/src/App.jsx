import { useEffect, useState } from 'react'
import './App.css'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

function apiUrl(path) {
  return `${API_BASE}${path}`
}

async function fetchJson(path, options = {}) {
  const response = await fetch(apiUrl(path), {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.detail || 'Something went wrong.')
  }
  return payload
}

function formatDate(value) {
  if (!value) return 'Unknown'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function sentenceCase(value) {
  if (!value) return 'Not set'
  return value.charAt(0).toUpperCase() + value.slice(1)
}

function MetaPill({ label, value }) {
  return (
    <div className="meta-pill">
      <span>{label}</span>
      <strong>{value || 'Not set'}</strong>
    </div>
  )
}

function IngredientList({ ingredients }) {
  if (!ingredients?.length) return <p className="muted-copy">No ingredients captured.</p>
  return (
    <div className="stack-list">
      {ingredients.map((ingredient, index) => (
        <div className="ingredient-row" key={`${ingredient.item}-${index}`}>
          <strong>{ingredient.quantity || '-'}</strong>
          <span>{ingredient.unit || '-'}</span>
          <span>{ingredient.item}</span>
        </div>
      ))}
    </div>
  )
}

function InstructionList({ instructions }) {
  if (!instructions?.length) return <p className="muted-copy">No instructions captured.</p>
  return (
    <ol className="instruction-list">
      {instructions.map((instruction, index) => (
        <li key={`${instruction}-${index}`}>{instruction}</li>
      ))}
    </ol>
  )
}

function PillList({ items }) {
  if (!items?.length) return <p className="muted-copy">Nothing generated yet.</p>
  return (
    <div className="pill-grid">
      {items.map((item, index) => (
        <div className="pill-card" key={`${item}-${index}`}>
          {item}
        </div>
      ))}
    </div>
  )
}

function ShoppingList({ shoppingList }) {
  const categories = Object.entries(shoppingList || {})
  if (!categories.length) return <p className="muted-copy">No grouped shopping list available.</p>
  return (
    <div className="shopping-grid">
      {categories.map(([category, items]) => (
        <section className="shopping-card" key={category}>
          <h4>{sentenceCase(category)}</h4>
          <div className="stack-list">
            {items.map((item, index) => (
              <div className="shopping-item" key={`${item}-${index}`}>
                {item}
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}

function NutritionCard({ nutrition }) {
  return (
    <div className="pill-grid">
      <div className="pill-card">
        <span className="label">Calories</span>
        <strong>{nutrition?.calories ?? 'Not set'}</strong>
      </div>
      <div className="pill-card">
        <span className="label">Protein</span>
        <strong>{nutrition?.protein || 'Not set'}</strong>
      </div>
      <div className="pill-card">
        <span className="label">Carbs</span>
        <strong>{nutrition?.carbs || 'Not set'}</strong>
      </div>
      <div className="pill-card">
        <span className="label">Fat</span>
        <strong>{nutrition?.fat || 'Not set'}</strong>
      </div>
    </div>
  )
}

function RecipePanel({ recipe }) {
  return (
    <article className="recipe-layout">
      <header className="recipe-header">
        <div>
          <p className="eyebrow">Structured Recipe</p>
          <h2>{recipe.title}</h2>
          <p className="muted-copy url-copy">{recipe.url}</p>
          <div className="meta-row">
            <MetaPill label="Cuisine" value={recipe.cuisine} />
            <MetaPill label="Difficulty" value={sentenceCase(recipe.difficulty)} />
            <MetaPill label="Servings" value={recipe.servings} />
            <MetaPill label="Prep" value={recipe.prep_time} />
            <MetaPill label="Cook" value={recipe.cook_time} />
            <MetaPill label="Total" value={recipe.total_time} />
          </div>
        </div>
        <span className="hero-chip">{sentenceCase(recipe.difficulty)}</span>
      </header>

      <div className="recipe-grid">
        <section className="panel-card">
          <h3>Ingredients</h3>
          <IngredientList ingredients={recipe.ingredients} />
        </section>

        <section className="panel-card">
          <h3>Nutrition Estimate</h3>
          <NutritionCard nutrition={recipe.nutrition_estimate} />
        </section>

        <section className="panel-card">
          <h3>Instructions</h3>
          <InstructionList instructions={recipe.instructions} />
        </section>

        <section className="panel-card">
          <h3>Ingredient Substitutions</h3>
          <PillList items={recipe.substitutions} />
        </section>

        <section className="panel-card">
          <h3>Shopping List</h3>
          <ShoppingList shoppingList={recipe.shopping_list} />
        </section>

        <section className="panel-card">
          <h3>Related Recipes</h3>
          <PillList items={recipe.related_recipes} />
        </section>
      </div>
    </article>
  )
}

function EmptyState({ title, body }) {
  return (
    <section className="empty-state">
      <h2>{title}</h2>
      <p>{body}</p>
    </section>
  )
}

function App() {
  const [activeTab, setActiveTab] = useState('extract')
  const [recipeUrl, setRecipeUrl] = useState('https://www.recipetineats.com/spaghetti-bolognese/')
  const [extractStatus, setExtractStatus] = useState('Paste a recipe URL and extract the structured recipe card.')
  const [historyStatus, setHistoryStatus] = useState('Loading saved recipes...')
  const [mealPlanStatus, setMealPlanStatus] = useState('Select three to five recipes to build a meal plan.')
  const [currentRecipe, setCurrentRecipe] = useState(null)
  const [history, setHistory] = useState([])
  const [selectedIds, setSelectedIds] = useState([])
  const [mealPlan, setMealPlan] = useState(null)
  const [modalRecipe, setModalRecipe] = useState(null)
  const [isExtracting, setIsExtracting] = useState(false)
  const [isMealPlanning, setIsMealPlanning] = useState(false)

  async function loadHistory() {
    try {
      const data = await fetchJson('/api/recipes/history/')
      setHistory(data)
      setHistoryStatus(data.length ? `${data.length} saved recipe${data.length === 1 ? '' : 's'} ready.` : 'No saved recipes yet.')
    } catch (error) {
      setHistoryStatus(error.message)
    }
  }

  useEffect(() => {
    loadHistory()
  }, [])

  useEffect(() => {
    if (selectedIds.length === 0) {
      setMealPlanStatus('Select three to five recipes to build a meal plan.')
      return
    }
    setMealPlanStatus(`${selectedIds.length} recipe${selectedIds.length === 1 ? '' : 's'} selected. Choose between 3 and 5 to enable meal planning.`)
  }, [selectedIds])

  async function handleExtract(event) {
    event.preventDefault()
    setIsExtracting(true)
    setExtractStatus('Scraping the page and generating structured recipe data...')
    try {
      const recipe = await fetchJson('/api/recipes/extract/', {
        method: 'POST',
        body: JSON.stringify({ url: recipeUrl }),
      })
      setCurrentRecipe(recipe)
      setExtractStatus('Recipe extracted and saved.')
      await loadHistory()
    } catch (error) {
      setCurrentRecipe(null)
      setExtractStatus(error.message)
    } finally {
      setIsExtracting(false)
    }
  }

  async function openRecipeDetails(recipeId) {
    try {
      const recipe = await fetchJson(`/api/recipes/${recipeId}/`)
      setModalRecipe(recipe)
    } catch (error) {
      setHistoryStatus(error.message)
    }
  }

  function toggleRecipeSelection(recipeId) {
    setSelectedIds((current) =>
      current.includes(recipeId)
        ? current.filter((id) => id !== recipeId)
        : [...current, recipeId],
    )
  }

  async function handleMealPlan() {
    setIsMealPlanning(true)
    setMealPlanStatus('Generating combined shopping list and meal schedule...')
    try {
      const plan = await fetchJson('/api/recipes/meal-plan/', {
        method: 'POST',
        body: JSON.stringify({ recipe_ids: selectedIds }),
      })
      setMealPlan(plan)
      setMealPlanStatus('Meal plan generated.')
    } catch (error) {
      setMealPlan(null)
      setMealPlanStatus(error.message)
    } finally {
      setIsMealPlanning(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="hero-shell">
        <div>
          <p className="eyebrow">Recipe Intelligence Studio</p>
          <h1>Recipe Extractor &amp; Meal Planner</h1>
          <p className="hero-copy">
            Turn raw recipe URLs into structured data, save the results, and merge ingredients across meals in one clean workspace.
          </p>
        </div>
        {/* <div className="hero-chip-row">
          <span className="hero-chip">Django API</span>
          <span className="hero-chip">LangChain</span>
          <span className="hero-chip">React UI</span>
        </div> */}
      </header>

      <nav className="tab-row" aria-label="Workspace tabs">
        <button className={activeTab === 'extract' ? 'tab-button active' : 'tab-button'} onClick={() => setActiveTab('extract')} type="button">
          Extract Recipe
        </button>
        <button className={activeTab === 'history' ? 'tab-button active' : 'tab-button'} onClick={() => setActiveTab('history')} type="button">
          Saved Recipes
        </button>
      </nav>

      {activeTab === 'extract' ? (
        <section className="workspace">
          <div className="panel-card form-card">
            <form className="extract-form" onSubmit={handleExtract}>
              <label htmlFor="recipe-url">Recipe blog URL</label>
              <div className="input-row">
                <input
                  id="recipe-url"
                  type="url"
                  value={recipeUrl}
                  onChange={(event) => setRecipeUrl(event.target.value)}
                  placeholder="https://www.recipetineats.com/spaghetti-bolognese/"
                  required
                />
                <button className="primary-button" disabled={isExtracting} type="submit">
                  {isExtracting ? 'Extracting...' : 'Extract Recipe'}
                </button>
              </div>
            </form>
            <p className="muted-copy">{extractStatus}</p>
          </div>

          {currentRecipe ? (
            <RecipePanel recipe={currentRecipe} />
          ) : (
            <EmptyState
              title="Nothing extracted yet"
              body="The generated recipe card, nutrition estimate, substitutions, shopping list, and related recipes will appear here."
            />
          )}
        </section>
      ) : (
        <section className="workspace">
          <div className="panel-card">
            <div className="history-header">
              <div>
                <h2>Saved Recipes</h2>
                <p className="muted-copy">Select three to five recipes to generate a combined meal plan shopping list.</p>
              </div>
              <button
                className="secondary-button"
                disabled={selectedIds.length < 3 || selectedIds.length > 5 || isMealPlanning}
                onClick={handleMealPlan}
                type="button"
              >
                {isMealPlanning ? 'Planning...' : 'Generate Meal Plan'}
              </button>
            </div>

            <p className="muted-copy">{historyStatus}</p>
            <div className="table-wrap">
              <table className="history-table">
                <thead>
                  <tr>
                    <th>Select</th>
                    <th>Title</th>
                    <th>Cuisine</th>
                    <th>Difficulty</th>
                    <th>Date Extracted</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {history.length ? (
                    history.map((recipe) => (
                      <tr key={recipe.id}>
                        <td>
                          <input
                            checked={selectedIds.includes(recipe.id)}
                            className="history-checkbox"
                            onChange={() => toggleRecipeSelection(recipe.id)}
                            type="checkbox"
                          />
                        </td>
                        <td>{recipe.title}</td>
                        <td>{recipe.cuisine || 'Not set'}</td>
                        <td>{sentenceCase(recipe.difficulty)}</td>
                        <td>{formatDate(recipe.date_extracted)}</td>
                        <td>
                          <button className="table-button" onClick={() => openRecipeDetails(recipe.id)} type="button">
                            Details
                          </button>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="6">No saved recipes yet. Extract one from the first tab to build history.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {mealPlan ? (
            <section className="meal-plan-layout">
              <div className="panel-card">
                <h3>Selected Recipes</h3>
                <PillList items={mealPlan.recipes.map((recipe) => `${recipe.title} • ${recipe.cuisine || 'Cuisine not set'}`)} />
              </div>
              <div className="panel-card">
                <h3>Combined Shopping List</h3>
                <div className="shopping-grid">
                  {Object.entries(mealPlan.combined_shopping_list || {}).map(([category, items]) => (
                    <section className="shopping-card" key={category}>
                      <h4>{sentenceCase(category)}</h4>
                      <div className="stack-list">
                        {items.map((item, index) => (
                          <div className="ingredient-row" key={`${item.item}-${index}`}>
                            <strong>{item.quantity || '-'}</strong>
                            <span>{item.unit || '-'}</span>
                            <span>{item.item}</span>
                          </div>
                        ))}
                      </div>
                    </section>
                  ))}
                </div>
              </div>
              <div className="panel-card">
                <h3>Meal Schedule</h3>
                <PillList items={mealPlan.meal_schedule} />
              </div>
              <div className="panel-card">
                <h3>Prep Tips</h3>
                <PillList items={mealPlan.prep_tips} />
              </div>
              <p className="muted-copy">{mealPlanStatus}</p>
            </section>
          ) : (
            <EmptyState
              title="Meal planner ready"
              body="Pick three to five saved recipes from the table to merge ingredients across meals."
            />
          )}
        </section>
      )}

      {modalRecipe ? (
        <div className="modal-shell" onClick={() => setModalRecipe(null)} role="presentation">
          <div className="modal-card" onClick={(event) => event.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="details-title">
            <button className="modal-close" onClick={() => setModalRecipe(null)} type="button">
              Close
            </button>
            <RecipePanel recipe={modalRecipe} />
          </div>
        </div>
      ) : null}
    </div>
  )
}

export default App
