.PHONY: install test lint demo clean

install:
	python -m pip install -r requirements-dev.txt
	python -m pip install -e .

test:
	python -m pytest -q

lint:
	ruff check .
	ruff format --check .

demo:
	python -m netcfg backup -i inventory/devices.example.yml --source tests/fixtures/configs --store backups
	python -m netcfg audit -i inventory/devices.example.yml --source tests/fixtures/configs \
		--policy policies/cisco_ios_baseline.yml --store backups --metrics backups/netcfg.prom
	python -m netcfg render --template templates/cisco_access_switch.j2 --vars templates/vars_example.yml

clean:
	rm -rf backups .pytest_cache .ruff_cache
