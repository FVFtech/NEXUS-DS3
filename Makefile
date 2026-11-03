.PHONY: test demo serve

test:
	python -m unittest discover -s tests

demo:
	python -m nexus.cli demo

serve:
	python -m nexus.cli serve
