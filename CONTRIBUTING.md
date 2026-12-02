# Contributing to ScholarKit

Thank you for your interest in contributing to **ScholarKit**! Whether you are fixing a bug, adding a citation format, improving documentation, or writing tests, contributions of all experience levels are welcome.

## Development Setup

1. **Fork and clone** the repository:
   ```bash
   git clone https://github.com/<your-username>/scholarkit.git
   cd scholarkit
   ```
2. **Create a virtual environment and install in editable mode**:
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate

   pip install -e .
   ```
3. **Run the unit test suite**:
   ```bash
   python -m unittest discover -s tests -v
   ```

## Guidelines

- **Zero runtime dependencies:** ScholarKit intentionally uses only the Python standard library (`>=3.10`) so students and researchers can install it anywhere cleanly.
- **Tests:** Please add or update unit tests in `tests/test_scholarkit.py` for any new functionality or bug fixes. Make sure tests mock network calls rather than hitting live APIs during CI.
- **Type annotations:** Include standard Python type hints on public functions and dataclasses.
- **Pull requests:** Keep pull requests focused on a single concern and reference any related issue number (e.g., `Fixes #12`).

## Code of Conduct

Please note that this project follows our [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold a respectful, welcoming environment.
