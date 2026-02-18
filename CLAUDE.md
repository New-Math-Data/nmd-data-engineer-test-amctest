## Python Coding Guidelines

### Type Hints

- Always provide type hints for:
  - All function and method parameters
  - Return types (including -> None)
- Prefer standard library types for python 3.12 if a more specific type doesn't exist:
  - list, dict, str, etc.

### Data models and interfaces

- Prefer pydantic v2 models for:
  - Request/response schemas
  - Config Objects
  - Interfaces between major parts of the application
- Keep models in dedicated modules (models.py, schemas.py) instead of mixing them with business logic

### Common modules

- Use src/common/logging to facilitate logging throughout the entire project
- User src/common/config and pydantic-settings to centralize settings throughout the project

### Code Style

- Keep code concise, organized, and readable
- Use clear descriptive names where appropriate following python conventions
- Factor out repeated helpers instead of copy-pasting

## Python Docstring Guidance

- Only provide docstrings for functions and classes that are exported by a module or are very complicated
- Use one-line docstrings for simple functions
- Use Google-style sections only when needed
  - Args: only for parameters with nonobvious behavior
  - Returns: only if the meaning isn't obvious from function name and summary
  - Raises: only for exceptions that callers should realistically handle

## Tests

- Use pytest for tests
- Place tests in `tests/` mirroring the package structure
- Use `conftest.py` and fixtures where applicable
- No tests should call external services unless explicitly stated - use mocks or mocking services

## Shell command guidelines
Whenenever attempting to execute python use `uv run python ...`
Alternatively run `source venv/bin/activate && python`

## Project Guidelines

## Project Guidelines

### Tools

- This project uses `uv` for python project and package management
- This project uses a `src/` layout and will not use relative imports unless necessary
- Never manually update packages in pyproject.toml, say what package we need and I will add it

### Environment Variables

- We may use a .env file to easily configure parts of the application
- There is an env.example that should provide a template for creating a real .env file, never include secrets in this, only examples

### Documentation

- If making changes, check to see if root README or module README (if it exists) need to be updated.

### Testing

- If adding code or making changes see if tests need to be created or updated
- Aim for simplicity in tests and prefer testing core functionality that could break over verbose tests and coverage
- Always consult the existing conftest.py files and patterns in tests so we avoid introducing multiple testing patterns
