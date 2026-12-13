# Standard command interface. All targets call real pytest / scripts.
PY ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest
BROWSERS ?= --browser chromium --browser firefox --browser webkit

.PHONY: allure-install allure-run install browsers test smoke regression api ui cross-browser parallel headed trace report allure coverage analyse review gate lint typecheck lockcheck quality tasks clean

install:            ## create venv and install pinned deps
	python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
browsers:           ## install Playwright browsers (+ OS deps where permitted)
	.venv/bin/playwright install --with-deps chromium firefox webkit || .venv/bin/playwright install chromium firefox webkit
test:               ## run all tests (chromium)
	$(PYTEST)
smoke:
	$(PYTEST) -m smoke
regression:
	$(PYTEST) -m regression
api:
	$(PYTEST) -m api
ui:
	$(PYTEST) -m ui
cross-browser:
	$(PYTEST) $(BROWSERS)
parallel:
	$(PYTEST) -n 2
headed:
	$(PYTEST) --headed -m smoke
trace:
	$(PYTEST) --tracing retain-on-failure
report:             ## summarise the latest real run
	$(PY) scripts/summarise_results.py
allure-install:     ## install JRE + official Allure CLI (scripts/install_allure.sh)
	bash scripts/install_allure.sh
allure:             ## HTML from existing test-results/allure-results -> reports/allure/index.html
	allure generate test-results/allure-results -o reports/allure --clean
allure-run:         ## fresh 3-browser run, then Allure HTML
	rm -rf test-results/allure-results && $(PYTEST) -n 2 $(BROWSERS); allure generate test-results/allure-results -o reports/allure --clean
coverage:
	$(PYTEST) --collect-only -q >/dev/null && $(PY) scripts/coverage_report.py
analyse:
	$(PY) scripts/analyse_failures.py
lockcheck:            ## requirements.lock must match pyproject.toml pins
	$(PY) scripts/check_lock.py
review:
	$(PY) scripts/review_tests.py
gate:               ## release quality gate recommendation
	$(PY) scripts/quality_gate.py
lint:
	.venv/bin/ruff check . && .venv/bin/ruff format --check .
typecheck:
	.venv/bin/mypy .
quality: lint typecheck review lockcheck
	$(PY) scripts/tasks.py validate
tasks:
	$(PY) scripts/tasks.py list
clean:
	rm -rf test-results/* reports/*.html reports/allure .pytest_cache .mypy_cache .ruff_cache
