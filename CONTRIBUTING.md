# Contributing to Verifiable Procurement Demo

Thank you for your interest in contributing! This document provides guidelines
and instructions for contributing to the project.

## Development Setup

### Prerequisites

- Python 3.10 or higher
- Git

### Local Development

1. **Clone the repository**
   ```bash
   git clone https://github.com/hshadab/procurement.git
   cd procurement
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements-dev.txt
   ```

4. **Install pre-commit hooks**
   ```bash
   pre-commit install
   ```

5. **Initialize the database**
   ```bash
   ./scripts/init_db.sh
   ```

6. **Set up environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your credentials
   ```

## Code Style

We use automated tools to maintain consistent code style:

- **Ruff** for linting and formatting
- **mypy** for type checking

These are enforced via pre-commit hooks. To run them manually:

```bash
# Lint and format
ruff check python/ web/ --fix
ruff format python/ web/

# Type check
mypy python/ --ignore-missing-imports
```

### Style Guidelines

- Follow PEP 8 conventions
- Use Google-style docstrings for public functions
- Add type hints to function signatures
- Keep line length under 100 characters
- Use descriptive variable and function names

## Testing

We use pytest for testing. Run the test suite with:

```bash
# Run all tests
pytest -v

# Run with coverage
pytest --cov=python --cov=web --cov-report=term-missing

# Run specific test file
pytest tests/test_encoder.py -v

# Run tests matching a pattern
pytest -k "test_encode" -v
```

### Writing Tests

- Place tests in the `tests/` directory
- Name test files `test_*.py`
- Name test functions `test_*`
- Use fixtures from `conftest.py` for common test data
- Aim for high coverage of critical paths

## Pull Request Process

1. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes**
   - Write clean, well-documented code
   - Add tests for new functionality
   - Update documentation if needed

3. **Run checks locally**
   ```bash
   # Run tests
   pytest -v

   # Run linting
   ruff check python/ web/

   # Run type checking
   mypy python/ --ignore-missing-imports
   ```

4. **Commit your changes**
   ```bash
   git add .
   git commit -m "Add feature: brief description"
   ```

5. **Push and create PR**
   ```bash
   git push origin feature/your-feature-name
   ```
   Then create a Pull Request on GitHub.

### PR Guidelines

- Keep PRs focused on a single feature or fix
- Write a clear PR description explaining the changes
- Link to relevant issues if applicable
- Ensure all CI checks pass
- Request review from maintainers

## Project Structure

```
procurement/
├── python/              # Core Python modules
│   ├── config.py        # Configuration and paths
│   ├── encoder.py       # Feature encoding (QuoteData → vector)
│   ├── pipeline.py      # Web UI pipeline generator
│   ├── quote_extractor.py  # Demo scenarios
│   ├── pdf_parser.py    # Claude API quote parsing
│   ├── db.py            # SQLite database operations
│   ├── servicenow_client.py  # ServiceNow API client
│   └── orchestrator.py  # CLI entry point
├── web/                 # Flask web application
│   ├── app.py           # Flask server
│   ├── templates/       # HTML templates
│   └── static/          # CSS and JS assets
├── model/               # ML model files
├── tests/               # Test suite
├── scripts/             # Utility scripts
└── config/              # Configuration files
```

## Reporting Issues

When reporting issues, please include:

- A clear, descriptive title
- Steps to reproduce the issue
- Expected behavior vs actual behavior
- Python version and OS
- Relevant error messages or logs

## Questions?

If you have questions about contributing, feel free to:

- Open a GitHub issue with the "question" label
- Reach out to the maintainers

Thank you for contributing!
