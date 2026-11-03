.PHONY: test verify seed demo serve migrate

test:
	python -m unittest discover -s tests -v

verify: test
	python -m compileall -q nexus tests
	python -m nexus.cli print-openapi > /tmp/nexus-openapi.json

seed demo:
	python -m nexus.cli seed

serve:
	python -m nexus.cli serve

migrate:
	python -m nexus.cli migrate
